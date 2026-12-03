"""DartGlow on Windows, as the installer puts it: the setup wizard, the Start menu shortcut and the
uninstaller run this file with the bundled Python (python/pythonw.exe next to this folder)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dartglow.windows import main  # noqa: E402

main()
