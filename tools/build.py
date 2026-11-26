"""Build an executable for the current operating system with PyInstaller."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--onefile',action='store_true',help='Create a single executable instead of a portable directory')
    args=parser.parse_args()
    root=Path(__file__).resolve().parent.parent
    sys.path.insert(0,str(root))
    from drawer import APP_NAME
    data=root/'examples'
    command=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--name',APP_NAME,
             '--windowed','--onefile' if args.onefile else '--onedir',
             '--add-data',str(data)+os.pathsep+'examples',
             '--add-data',str(root/'drawer'/'fonts')+os.pathsep+'fonts',
             '--add-data',str(root/'README.md')+os.pathsep+'.',
             '--add-data',str(root/'THIRD_PARTY_NOTICES.md')+os.pathsep+'.',
             '--exclude-module','PySide6.QtWebEngineCore','--exclude-module','PySide6.QtWebEngineWidgets',
             '--exclude-module','PySide6.QtQml','--exclude-module','PySide6.QtQuick',str(root/'main.py')]
    environment=dict(os.environ,PYINSTALLER_CONFIG_DIR=str(root/'build'/'.pyinstaller'))
    subprocess.run(command,cwd=root,env=environment,check=True)
    print('Build complete. Distribute the entire dist/DrawER Studio directory.' if not args.onefile else 'Build complete: executable in dist/.')


if __name__=='__main__':
    main()
