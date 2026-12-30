#!/bin/bash
# Makes "KH-Control-Setup-<version>.exe" on Linux. Needs: nsis gcc-mingw-w64-x86-64 python3 curl unzip
set -euo pipefail
cd "$(dirname "$0")"; VERSION=${1:-1.0}; PY=3.13.17; ROOT=$(cd .. && pwd); B=$ROOT/build/installer; DL=$ROOT/build/downloads
rm -rf "$B"; mkdir -p "$B/files/app/fonts" "$B/files/python/site-packages" "$DL"
python3 "$ROOT/ui/build.py"
[ -f "$DL/python-$PY.zip" ] || curl -sSfL -o "$DL/python-$PY.zip" "https://www.python.org/ftp/python/$PY/python-$PY-embed-amd64.zip"
python3 -m pip download -q --no-deps --platform win_amd64 --python-version 3.13 --only-binary=:all: -d "$DL/wheels" -r requirements.txt
[ -f "$DL/proxy_tools-0.1.0.tar.gz" ] || curl -sSfL -o "$DL/proxy_tools-0.1.0.tar.gz" https://files.pythonhosted.org/packages/f2/cf/77d3e19b7fabd03895caca7857ef51e4c409e0ca6b37ee6e9f7daa50b642/proxy_tools-0.1.0.tar.gz
P=$B/files/python; S=$P/site-packages
unzip -q "$DL/python-$PY.zip" -d "$P"; for w in "$DL"/wheels/*.whl; do unzip -q -o "$w" -d "$S"; done
tar xzf "$DL/proxy_tools-0.1.0.tar.gz" -C "$S" --strip-components=1 proxy_tools-0.1.0/proxy_tools
printf 'python313.zip\n.\nsite-packages\n..\\app\n' > "$P/python313._pth"; rm "$P/python.exe" "$P/pythonw.exe"
find "$S" -type d \( -name tests -o -name __pycache__ \) -prune -exec rm -rf {} +
rm -rf "$S"/_sounddevice_data/portaudio-binaries/*{32bit,arm64}* "$S"/webview/lib/runtimes/win-{x86,arm64} "$S"/webview/lib/*.jar
cp "$ROOT"/{app,server,link,ssc,measure,rew,rewparse,simulator,themes}.py "$ROOT/index.html" "$B/files/app"; cp "$ROOT"/fonts/*.ttf "$B/files/app/fonts"; cp "$ROOT/README.txt" "$B/files"
x86_64-w64-mingw32-windres -DVER="${VERSION/./,}" -DVERTEXT="\\\"$VERSION\\\"" launcher.rc -O coff -o "$B/launcher.res"
x86_64-w64-mingw32-gcc -O2 -s -municode -mwindows -static launcher.c "$B/launcher.res" -lshell32 -o "$B/files/KH Control.exe"
mkdir -p "$ROOT/dist"; makensis -V2 -DVERSION="$VERSION" -DFROM="$B/files" -DOUT="$ROOT/dist/KH-Control-Setup-$VERSION.exe" installer.nsi
ls -la "$ROOT/dist"
