#!/bin/bash
# 仅为后台战斗构建按进程过滤的声音库，无需管理员权限。
set -euo pipefail
cd "$(dirname "$0")/../.."
src=tools/macos/sck_window_audio.mm
out=.install/libod_window_audio.dylib
if [[ -f "$out" && "$out" -nt "$src" ]] && /usr/bin/codesign --verify --strict "$out"; then
    exit 0
fi
mkdir -p .install
tmp=$(/usr/bin/mktemp .install/od-window-audio.XXXXXX)
trap '/bin/rm -f "$tmp"' EXIT
/usr/bin/xcrun clang++ -O2 -std=c++17 -fobjc-arc -arch arm64 -dynamiclib \
    -mmacosx-version-min=15.2 -install_name @rpath/libod_window_audio.dylib \
    -framework Foundation -framework CoreAudio -framework CoreMedia \
    -framework CoreGraphics -framework ScreenCaptureKit "$src" -o "$tmp"
/usr/bin/codesign -f -s - "$tmp"
/usr/bin/codesign --verify --strict "$tmp"
/bin/mv -f "$tmp" "$out"
