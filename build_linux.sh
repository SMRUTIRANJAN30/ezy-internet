#!/usr/bin/env bash
# Builds dist/EzyInternet/EzyInternet and installs a desktop menu entry.
set -e
cd "$(dirname "$0")"
python3 -m pip install --user -q -r requirements.txt pyinstaller
python3 make_icon.py
python3 -m PyInstaller --noconfirm --windowed --name EzyInternet --collect-all libtorrent \
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets main.py
mkdir -p ~/.local/share/applications ~/.local/share/icons
cp assets/ezy.png ~/.local/share/icons/ezyinternet.png
cat > ~/.local/share/applications/ezyinternet.desktop <<DESK
[Desktop Entry]
Name=Ezy Internet
Comment=Multi-connection download manager
Exec=$PWD/dist/EzyInternet/EzyInternet %u
Icon=ezyinternet
Type=Application
Categories=Network;FileTransfer;
MimeType=x-scheme-handler/magnet;application/x-bittorrent;
DESK
echo "Done: dist/EzyInternet/EzyInternet (also added to your app menu)"
