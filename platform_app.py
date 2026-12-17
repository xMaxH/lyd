from pathlib import Path
import os
import shutil
import sys


def browser_path():
    if sys.platform=='win32':
        for root in ['ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA']:
            if root in os.environ:
                for rel in ['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe']:
                    app=Path(os.environ[root],rel)
                    if app.is_file():
                        return str(app)
    for name in ['chromium','chromium-browser','google-chrome','google-chrome-stable','microsoft-edge','brave-browser']:
        if path:=shutil.which(name):
            return path
    raise RuntimeError('Install Chromium, Chrome or Microsoft Edge and reopen Lyd.')


def profile():
    if sys.platform=='win32':
        return Path(os.environ['LOCALAPPDATA'])/'Lyd'/'browser'
    return Path.home()/'.local/share/lyd-reader/browser'
