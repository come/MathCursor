#!/bin/zsh
# Construit MathCursor.app (méthode de saisie), l'installe dans
# ~/Library/Input Methods et l'enregistre. Usage : ./build.sh [--debug] [--check]
# --check : compile seulement (ni signature, ni installation : pas de trousseau).
set -e
cd "$(dirname "$0")"
ROOT=$(cd .. && pwd)
export PATH=/opt/homebrew/opt/rustup/bin:$PATH
FLAGS=(-O)
CHECK=0
for a in "$@"; do
  [[ "$a" == "--debug" ]] && FLAGS=(-Onone -D DEBUG)
  [[ "$a" == "--check" ]] && CHECK=1
done

(cd $ROOT/rust && cargo build --release -q -p mc-ffi -p mc-ner)

APP=build/MathCursor.app
rm -rf build && mkdir -p $APP/Contents/MacOS $APP/Contents/Resources/web
swiftc $FLAGS -o $APP/Contents/MacOS/MathCursor src/*.swift \
  -import-objc-header $ROOT/rust/mc-ffi/include/mc_ffi.h \
  -L $ROOT/rust/target/release -lmc_ffi \
  -framework InputMethodKit -framework Cocoa -framework WebKit -framework Carbon
cp src/Info.plist $APP/Contents/Info.plist
cp -R res/fr.lproj res/en.lproj $APP/Contents/Resources/
cp -R $ROOT/rust/mc-popup/web/index.html $ROOT/rust/mc-popup/web/katex web/mc_mathml.js web/mac-word.css $APP/Contents/Resources/web/
# Détecteur NER (autodétection) : binaire + modèle (models/latest, non versionné).
mkdir -p $APP/Contents/Resources/bin $APP/Contents/Resources/models/latest
cp $ROOT/rust/target/release/mc-ner $APP/Contents/Resources/bin/
if [[ -f $ROOT/models/latest/model_quantized.onnx ]]; then
  cp $ROOT/models/latest/model_quantized.onnx $ROOT/models/latest/tokenizer.json $APP/Contents/Resources/models/latest/
else
  echo "⚠ models/latest absent : autodétection indisponible"
fi
if (( CHECK )); then echo "compilé (--check : non signé, non installé)"; exit 0; fi
sips -s format tiff -z 32 32 /System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericApplicationIcon.icns \
  --out $APP/Contents/Resources/icon.tiff >/dev/null
# Certificat local « MathCursor Dev » s'il existe : signature stable d'une
# reconstruction à l'autre, donc l'autorisation Accessibilité est conservée.
# Sinon signature ad hoc (l'autorisation est à redonner après chaque build).
if security find-identity -p codesigning | grep -q '"MathCursor Dev"'; then
  codesign --force -s "MathCursor Dev" $APP
else
  echo "⚠ certificat MathCursor Dev absent : signature ad hoc"
  codesign --force -s - $APP
fi

DEST="$HOME/Library/Input Methods/MathCursor.app"
pkill -x MathCursor || true
rm -rf "$DEST" && cp -R $APP "$DEST"
swift tools/register.swift "$DEST" com.mathcursor.inputmethod.MathCursor 2>/dev/null || true
open "$DEST"
echo "installé : $DEST"
