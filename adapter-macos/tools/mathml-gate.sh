#!/bin/zsh
# Porte du module LaTeX → MathML : web/mc_mathml.js exécuté dans WebKit doit
# redonner le MathML validé dans Word Mac (tests/mathml-reference.json, 753
# formules de fixtures.json, cf. spikes/mac-equation-paste/README.md).
set -e
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf $TMP' EXIT
mkdir -p $TMP/web && cp -R ../rust/mc-popup/web/katex web/mc_mathml.js $TMP/web/
swiftc -O -o $TMP/mathml-gate tools/mathml-gate.swift -framework WebKit -framework Cocoa
$TMP/mathml-gate $TMP/web tests/mathml-reference.json
