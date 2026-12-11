#!/bin/zsh
# Paquet de distribution macOS (ADR 2026-12-11-Feat-macos-beta-distribution-ci) :
# build release universel (arm64 + x86_64), signature Developer ID en hardened
# runtime, .pkg signé, notarisation et agrafage. Sert à la CI (macos-ime.yml)
# comme en local.
#
#   VERSION=0.1.0 ./dist.sh
#
# Variables (toutes facultatives ; sans identité, le .pkg sort NON signé) :
#   VERSION              version affichée (défaut : celle d'Info.plist)
#   BUILD_NUMBER         numéro de build (défaut : horodatage)
#   DEVID_APP            identité « Developer ID Application: … (TEAMID) »
#   DEVID_INSTALLER      identité « Developer ID Installer: … (TEAMID) »
#   KEYCHAIN             trousseau où chercher ces identités (CI : trousseau temporaire)
#   NOTARY_KEY_PATH + NOTARY_KEY_ID + NOTARY_ISSUER_ID   clé API App Store Connect
#   NOTARY_PROFILE       ou profil `notarytool store-credentials` (local)
set -e
cd "$(dirname "$0")"
ROOT=$(cd .. && pwd)
export PATH=/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:$PATH
OUT=dist
APP=$OUT/root/Library/Input\ Methods/MathCursor.app
VERSION=${VERSION:-$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" src/Info.plist)}
BUILD_NUMBER=${BUILD_NUMBER:-$(date +%Y%m%d%H%M)}
MIN_OS=13.0
KC=(); [[ -n "$KEYCHAIN" ]] && KC=(--keychain "$KEYCHAIN")

echo "== Rust (arm64 + x86_64)"
rustup target add aarch64-apple-darwin x86_64-apple-darwin >/dev/null
for t in aarch64-apple-darwin x86_64-apple-darwin; do
  (cd $ROOT/rust && MACOSX_DEPLOYMENT_TARGET=$MIN_OS cargo build --release -q --target $t -p mc-ffi -p mc-ner)
done
T=$ROOT/rust/target
rm -rf $OUT && mkdir -p $OUT/lib "$APP/Contents/MacOS" "$APP/Contents/Resources/web" \
  "$APP/Contents/Resources/bin" "$APP/Contents/Resources/models/latest"
lipo -create $T/aarch64-apple-darwin/release/libmc_ffi.a $T/x86_64-apple-darwin/release/libmc_ffi.a -output $OUT/lib/libmc_ffi.a
lipo -create $T/aarch64-apple-darwin/release/mc-ner $T/x86_64-apple-darwin/release/mc-ner \
  -output "$APP/Contents/Resources/bin/mc-ner"

echo "== Swift (release, arm64 + x86_64)"
for a in arm64 x86_64; do
  swiftc -O -target $a-apple-macos$MIN_OS -o $OUT/MathCursor-$a src/*.swift \
    -import-objc-header $ROOT/rust/mc-ffi/include/mc_ffi.h \
    -L $OUT/lib -lmc_ffi \
    -framework InputMethodKit -framework Cocoa -framework WebKit -framework Carbon
done
lipo -create $OUT/MathCursor-arm64 $OUT/MathCursor-x86_64 -output "$APP/Contents/MacOS/MathCursor"

echo "== Bundle $VERSION ($BUILD_NUMBER)"
cp src/Info.plist "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set CFBundleShortVersionString $VERSION" -c "Set CFBundleVersion $BUILD_NUMBER" "$APP/Contents/Info.plist"
cp -R res/fr.lproj res/en.lproj "$APP/Contents/Resources/"
cp -R $ROOT/rust/mc-popup/web/index.html $ROOT/rust/mc-popup/web/katex web/mc_mathml.js web/mac-word.css "$APP/Contents/Resources/web/"
[[ -f $ROOT/models/latest/model_quantized.onnx ]] || { echo "✗ models/latest absent (modèle NER requis)"; exit 1; }
cp $ROOT/models/latest/model_quantized.onnx $ROOT/models/latest/tokenizer.json "$APP/Contents/Resources/models/latest/"
sips -s format tiff -z 32 32 /System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericApplicationIcon.icns \
  --out "$APP/Contents/Resources/icon.tiff" >/dev/null

PKG=$OUT/MathCursor-$VERSION.pkg
if [[ -n "$DEVID_APP" ]]; then
  echo "== Signature Developer ID (hardened runtime)"
  codesign --force --timestamp --options runtime $KC -s "$DEVID_APP" "$APP/Contents/Resources/bin/mc-ner"
  codesign --force --timestamp --options runtime $KC -s "$DEVID_APP" --entitlements res/entitlements.plist "$APP"
  codesign --verify --strict --deep "$APP"
else
  echo "⚠ DEVID_APP absent : app signée ad hoc (vérification locale seulement)"
  codesign --force -s - "$APP/Contents/Resources/bin/mc-ner"
  codesign --force -s - --entitlements res/entitlements.plist "$APP"
fi

echo "== Paquet"
# Bundle non relogeable : l'installateur ne doit pas le « suivre » vers une
# autre copie de MathCursor.app trouvée sur le disque.
pkgbuild --analyze --root $OUT/root $OUT/components.plist >/dev/null
/usr/libexec/PlistBuddy -c "Set :0:BundleIsRelocatable false" $OUT/components.plist
SIGN=(); [[ -n "$DEVID_INSTALLER" ]] && SIGN=(--sign "$DEVID_INSTALLER" $KC --timestamp)
pkgbuild --root $OUT/root --component-plist $OUT/components.plist --scripts pkg/scripts \
  --identifier com.mathcursor.inputmethod.pkg --version "$VERSION" --install-location / $SIGN "$PKG"

if [[ -n "$DEVID_INSTALLER" && ( -n "$NOTARY_KEY_ID" || -n "$NOTARY_PROFILE" ) ]]; then
  echo "== Notarisation"
  if [[ -n "$NOTARY_PROFILE" ]]; then AUTH=(--keychain-profile "$NOTARY_PROFILE")
  else AUTH=(--key "$NOTARY_KEY_PATH" --key-id "$NOTARY_KEY_ID" --issuer "$NOTARY_ISSUER_ID"); fi
  xcrun notarytool submit "$PKG" $AUTH --wait --timeout 30m | tee $OUT/notary.log
  grep -q "status: Accepted" $OUT/notary.log || { echo "✗ notarisation refusée (xcrun notarytool log <id> pour le détail)"; exit 1; }
  xcrun stapler staple "$PKG"
  spctl --assess --type install -vv "$PKG"
else
  echo "⚠ pas de notarisation (identité Installer ou clé API absente)"
fi
echo "paquet : $PKG"
