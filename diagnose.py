import os
import platform
import sys
import tempfile
from pathlib import Path

print('JARVIS SETUP CHECK — no API keys or conversations are printed')
print('System:', platform.system(), platform.release())
print('Python:', platform.python_version())
print('Python version:', 'OK' if sys.version_info >= (3, 10) else 'NEEDS 3.10+')
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    root.update()
    root.destroy()
    print('Desktop interface: OK')
except Exception:
    print('Desktop interface: FAILED. Install Python with Tcl/Tk and run from the Windows desktop.')
try:
    from core import data_dir
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=folder) as f:
        f.write(b'check')
    print('Data folder writable: OK')
except OSError:
    print('Data folder writable: FAILED. Check permissions and disk space.')
if os.name == 'nt':
    try:
        import windows_voice
        print('Windows voice:', windows_voice.diagnostics())
        print('A compatible English recognizer is needed for Listen.')
    except Exception:
        print('Voice: unavailable. Typed commands remain usable; see START-HERE.txt.')
else:
    print('Windows voice: unavailable on this operating system.')
print('Network/API keys: not tested. Use AI Settings and send a short question to test your account.')
