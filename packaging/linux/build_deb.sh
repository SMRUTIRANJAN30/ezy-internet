#!/usr/bin/env bash
# Builds ezyinternet_<version>_amd64.deb from dist/EzyInternet (run ../../build_linux.sh first).
# Install:  sudo apt install ./ezyinternet_*.deb
set -e
cd "$(dirname "$0")/../.."
VER=$(python3 -c "import ezy; print(ezy.APP_VERSION)")
ROOT=build/deb/ezyinternet_${VER}_amd64
rm -rf "$ROOT"
mkdir -p "$ROOT/DEBIAN" "$ROOT/opt/ezyinternet" "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/icons/hicolor/256x256/apps"
cp -r dist/EzyInternet/. "$ROOT/opt/ezyinternet/"
cp -r browser_extension "$ROOT/opt/ezyinternet/"
ln -s /opt/ezyinternet/EzyInternet "$ROOT/usr/bin/ezyinternet"
cp packaging/linux/ezyinternet.desktop "$ROOT/usr/share/applications/"
cp assets/ezy.png "$ROOT/usr/share/icons/hicolor/256x256/apps/ezyinternet.png"
cat > "$ROOT/DEBIAN/control" <<CTL
Package: ezyinternet
Version: $VER
Section: net
Priority: optional
Architecture: amd64
Maintainer: Ezy Internet
Description: Multi-connection download manager
 Downloads files and torrents over Wi-Fi, Ethernet and phone tethering at the same time.
CTL
cat > "$ROOT/DEBIAN/postinst" <<'POST'
#!/bin/sh
update-desktop-database -q /usr/share/applications 2>/dev/null || true
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
POST
chmod 755 "$ROOT/DEBIAN/postinst"
dpkg-deb --build --root-owner-group "$ROOT"
mv "build/deb/ezyinternet_${VER}_amd64.deb" .
echo "Done: ezyinternet_${VER}_amd64.deb"
