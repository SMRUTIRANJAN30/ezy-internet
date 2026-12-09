# Linux compatibility
- Code paths: `SO_BINDTODEVICE` when allowed (root or CAP_NET_RAW), otherwise source-IP binding plus the optional `linux_multilink_routing.sh` (policy routing per adapter — run by the user, never automatically).
- Magnet links: `.desktop` file + `xdg-mime`.
- Power: `systemctl suspend / hibernate / poweroff`.
- Packages: `packaging/linux/build_deb.sh`, `build_appimage.sh`.
- Status: PLATFORM-SPECIFIC — written for Linux, **not run on Linux in this session**. Test on Ubuntu 22.04/24.04 before release.
