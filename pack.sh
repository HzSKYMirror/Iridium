#!/usr/bin/env bash
# Pack Iridium-<version>.mcdr for release. Run from repo root.
# Asset naming convention: <plugin-name>-<version>.mcdr
set -euo pipefail
cd "$(dirname "$0")"
VERSION="$(python3 -c 'import json;print(json.load(open("mcdreforged.plugin.json"))["version"])')"
OUT="Iridium-${VERSION}.mcdr"
rm -f Iridium.mcdr Iridium-*.mcdr
zip -r "$OUT" iridium lang mcdreforged.plugin.json LICENSE \
	-x '*__pycache__*' -x '*.pyc'
echo "Built $OUT"
