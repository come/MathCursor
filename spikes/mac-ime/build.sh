#!/bin/zsh
# Construit le bundle spike, l'installe dans ~/Library/Input Methods et l'enregistre.
set -e
cd "$(dirname "$0")"
APP=build/MathCursorSpike.app
rm -rf build && mkdir -p $APP/Contents/MacOS $APP/Contents/Resources
swiftc -O -o $APP/Contents/MacOS/MathCursorSpike src/main.swift -framework InputMethodKit -framework Cocoa
cp src/Info.plist $APP/Contents/Info.plist
sips -s format tiff -z 32 32 /System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericApplicationIcon.icns --out $APP/Contents/Resources/icon.tiff >/dev/null
codesign --force -s - $APP
DEST="$HOME/Library/Input Methods/MathCursorSpike.app"
pkill -x MathCursorSpike || true
rm -rf "$DEST" && mkdir -p "$HOME/Library/Input Methods" && cp -R $APP "$DEST"
swift register.swift "$DEST"
