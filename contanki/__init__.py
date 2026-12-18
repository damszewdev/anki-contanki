"""An add-on for Anki, adding support for controllers and gamepads"""

import os

from aqt import mw
from .utils import user_profile_path, user_controllers_path, DEBUG

from .contanki import Contanki

assert mw is not None

if not os.path.exists(user_profile_path):
    os.mkdir(user_profile_path)

if not os.path.exists(user_controllers_path):
    os.mkdir(user_controllers_path)

mw.contanki = Contanki(mw) # type: ignore

if DEBUG and (test_script := os.environ.get("CONTANKI_TEST_SCRIPT")):
    from aqt.qt import QTimer  # pylint: disable=import-outside-toplevel
    import runpy  # pylint: disable=import-outside-toplevel

    def _run_test_script() -> None:
        runpy.run_path(test_script, init_globals={"mw": mw})

    QTimer.singleShot(2000, _run_test_script)
