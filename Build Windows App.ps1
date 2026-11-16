$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path 'library\*.zip')) { throw 'The artwork library is missing. Run: python -I tools/fetch_library.py' }
& '.\.venv\Scripts\python.exe' tools/make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icon preparation failed.' }
# PyInstaller logs to stderr. Under PowerShell 5.1 with captured output those lines become error records,
# so do not stop on them here; the exit code below is the real verdict.
$ErrorActionPreference = 'Continue'
& '.\.venv\Scripts\python.exe' -m PyInstaller --noconfirm --windowed --name 'kuttr' --icon assets/kuttr.ico --add-data 'web;web' --add-data 'Manual_bengal_en.pdf;.' --collect-all webview --collect-submodules fontTools --collect-all pymupdf --collect-all ezdxf --hidden-import cv2 --hidden-import shapely --hidden-import segno --add-data 'library;library' --add-data 'bengal/linefonts;bengal/linefonts' app.py
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) { throw 'Windows packaging failed.' }
$shortcutShell = New-Object -ComObject WScript.Shell
$shortcut = $shortcutShell.CreateShortcut((Join-Path $PSScriptRoot 'kuttr.lnk'))
$shortcut.TargetPath = Join-Path $PSScriptRoot 'dist\kuttr\kuttr.exe'
$shortcut.WorkingDirectory = Join-Path $PSScriptRoot 'dist\kuttr'
$shortcut.IconLocation = $shortcut.TargetPath
$shortcut.Description = 'kuttr - vinyl and vector studio'
$shortcut.Save()
