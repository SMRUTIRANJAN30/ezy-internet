#!/usr/bin/env bash
# Builds EzyInternet-<version>-x86_64.AppImage from dist/EzyInternet (run ../../build_linux.sh first).
# Needs appimagetool: https://github.com/AppImage/appimagetool/releases
set -e
cd "$(dirname "$0")/../.."
VER=$(python3 -c "import ezy; print(ezy.APP_VERSION)")
APP=build/EzyInternet.AppDir
rm -rf "$APP"
mkdir -p "$APP/usr/bin"
cp -r dist/EzyInternet/. "$APP/usr/bin/"
cp -r browser_extension "$APP/usr/bin/"
cp packaging/linux/ezyinternet.desktop "$APP/"
cp assets/ezy.png "$APP/ezyinternet.png"
cat > "$APP/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/EzyInternet" "$@"
RUN
chmod +x "$APP/AppRun"
sed -i 's|^Exec=.*|Exec=EzyInternet %u|' "$APP/ezyinternet.desktop"
TOOL=$(command -v appimagetool || echo ./appimagetool-x86_64.AppImage)
ARCH=x86_64 "$TOOL" "$APP" "EzyInternet-${VER}-x86_64.AppImage"
echo "Done: EzyInternet-${VER}-x86_64.AppImage"
