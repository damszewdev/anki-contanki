let polling, connected_index, indices, ready, mock_index;

initialise();

function send_message(message) {
   bridgeCommand(`contanki::message::${message}`);
}

function get_gamepads() {
   try {
      return window.navigator.getGamepads();
   } catch (err) {
      send_message(`Controller API error: ${err}`);
      return [];
   }
}

function initialise() {
   if (ready) {
      return;
   }
   try {
      bridgeCommand("contanki::initialise::arg");
      // Causes a lot of console spam if we try to call bridgeCommand too early
   } catch (err) {
      setTimeout(initialise, 1000);
      return;
   }
   window.addEventListener("gamepadconnected", on_controller_connect);
   window.addEventListener("gamepaddisconnected", on_controller_disconnect);
   ready = true;
   setTimeout(scan_controllers, 500);
}

function scan_controllers(event) {
   if (connected_index != null) {
      return;
   }
   const controllers = get_gamepads();
   for (let i = 0; i < controllers.length; i++) {
      const con = controllers[i];
      if (con != null && con.connected) {
         on_controller_connect(event || { gamepad: con });
         return;
      }
   }
}

function on_controller_connect(event) {
   if (connected_index != null) {
      return;
   }
   const controllers = get_gamepads();
   let register = "contanki::register";
   indices = [];
   for (let i = 0; i < controllers.length; i++) {
      const con = controllers[i];
      if (con != null && con.connected) {
         indices.push(i);
         register += `::${con.id}%%%${con.buttons.length}%%%${con.axes.length}%%%${con.mapping || ""}`;
      }
   }
   if (indices.length === 0) {
      if (event && event.type === "gamepadconnected") {
         send_message(
            "No controllers detected. Please reconnect your controller and try again."
         );
      }
   } else if (indices.length > 1) {
      bridgeCommand(register);
   } else {
      connect_controller(indices[0], event && event.gamepad);
   }
}

function connect_controller(i, event_gamepad) {
   window.clearInterval(polling);
   polling = null;
   const con = event_gamepad || get_gamepads()[i];
   if (con == null) {
      send_message(
         "Could not find controller. Please reconnect your controller and try again."
      );
      return;
   }
   connected_index = i;
   bridgeCommand(
      `contanki::on_connect::${con.buttons.length}::${con.axes.length}::${con.id}::${con.mapping || ""}`
   );
   setTimeout(() => {
      if (connected_index === i) {
         polling = setInterval(poll, 50);
      }
   }, 500);
}

function on_controller_disconnect(event) {
   window.clearInterval(polling);
   polling = null;
   connected_index = null;
   const controllers = get_gamepads();
   for (let i = 0; i < controllers.length; i++) {
      const con = controllers[i];
      if (con != null && con.connected) {
         connect_controller(i, con);
         return;
      }
   }
   if (event && event.type === "gamepaddisconnected") {
      bridgeCommand("contanki::on_disconnect::disconnected");
   }
}

function poll() {
   if (connected_index == null) {
      return;
   }
   const con = get_gamepads()[connected_index];
   if (con == null || !con.connected) {
      on_controller_disconnect({ type: "gamepaddisconnected" });
      return;
   }
   const buttons = Array.from(con.buttons, (button) =>
      Boolean(button && (button.pressed || button.value > 0.5))
   );
   bridgeCommand(`contanki::poll::${buttons}::${con.axes}`);
}

function mock_controller() {
   if (polling != null) {
      return;
   }
   bridgeCommand(`contanki::on_connect::10::4::mock_controller::raw`);
   polling = setInterval(mock_poll, 50);
}

function mock_poll() {
   if (mock_index > 80) {
      mock_index = 0;
   }
   if (mock_index < 20) {
      bridgeCommand(
         `contanki::poll::true,false,false,false,false,false,false,false,false,false::0.5,0,0,0`
      );
   } else {
      bridgeCommand(
         `contanki::poll::false,false,false,false,false,false,false,false,false,false::0,0,0,0`
      );
   }
   mock_index += 1;
}

function get_controller_info() {
   const controllers = get_gamepads();
   let ids = "";
   for (let i = 0; i < controllers.length; i++) {
      const con = controllers[i];
      if (con != null && con.connected) {
         ids += `%%%${con.id}%${con.buttons.length}%${con.axes.length}`;
      }
   }
   return ids;
}
