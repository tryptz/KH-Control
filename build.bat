@echo off
rem Rebuilds "KH80 Control.exe". Needs: pip install -r requirements.txt pyinstaller
cd /d "%~dp0"
if exist ui\build.py python ui\build.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "KH80 Control" --icon "%~dp0icon.ico" --add-data "%~dp0index.html;." --add-data "%~dp0fonts;fonts" --collect-all sounddevice --collect-all _sounddevice_data --exclude-module tkinter --exclude-module PIL --distpath dist --workpath build --specpath build app.py
