@echo off
rem Builds TokyoGhoulBot.exe in this folder. Needs: pip install --require-hashes -r requirements.lock
rem The rules, button images and ward pictures are packed inside the exe, so it
rem works on its own. Your settings and progress are not packed: they stay in
rem data\ next to the exe.
rem The exe unpacks itself into %LOCALAPPDATA%\TokyoGhoulBot, not the Temp
rem folder, so clearing Temp while it runs cannot take its files away
rem (%% keeps the variable for the exe to expand on the player's PC).
cd /d "%~dp0"
set WORK=%TEMP%\TokyoGhoulBot-build
python -m PyInstaller --noconfirm --onefile --windowed --name TokyoGhoulBot ^
  --runtime-tmpdir "%%LOCALAPPDATA%%\TokyoGhoulBot" ^
  --icon "%~dp0data\icon.ico" --version-file "%~dp0packaging\version_info.txt" ^
  --add-data "%~dp0data\rules.json;data" ^
  --add-data "%~dp0data\icon.ico;data" ^
  --add-data "%~dp0CHANGELOG.md;." ^
  --add-data "%~dp0data\modes;data\modes" ^
  --add-data "%~dp0data\templates;data\templates" ^
  --add-data "%~dp0data\wards\wards.json;data\wards" ^
  --add-data "%~dp0data\wards\labels;data\wards\labels" ^
  --add-data "%~dp0data\wards\headers;data\wards\headers" ^
  --add-data "%~dp0data\wards\digits;data\wards\digits" ^
  --add-data "%~dp0data\wards\banners;data\wards\banners" ^
  --add-data "%~dp0data\wards\titles;data\wards\titles" ^
  --add-data "%~dp0data\wards\events;data\wards\events" ^
  --hidden-import tgbot.bot --hidden-import tgbot.selftest --hidden-import keyboard ^
  --distpath . --workpath "%WORK%" --specpath "%WORK%" app.py
