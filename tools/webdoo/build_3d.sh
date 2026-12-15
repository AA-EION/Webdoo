#!/usr/bin/env bash
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
# Bundle three.js (MIT) and the 3D scenes of webdoo_3d into one ES module:
#   tools/webdoo/build_3d.sh [three version]
# Writes addons/webdoo_3d/static/lib/webdoo_3d.min.js and THREE_LICENSE. Needs node/npm.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
VERSION=${1:-0.187.0}
MOD=$ROOT/addons/webdoo_3d
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"
npm init -y >/dev/null
npm install --silent "three@$VERSION" esbuild@0.25 >/dev/null
cp "$MOD/static/lib_src/webdoo_3d.mjs" entry.mjs
npx esbuild entry.mjs --bundle --format=esm --minify --target=es2020 --legal-comments=none \
    --banner:js="/* webdoo_3d: 3D backgrounds of Webdoo (LGPL-3). Includes three.js $VERSION, (c) three.js authors, MIT License: see THREE_LICENSE. */" \
    --outfile="$MOD/static/lib/webdoo_3d.min.js"
cp node_modules/three/LICENSE "$MOD/static/lib/THREE_LICENSE"
ls -l "$MOD/static/lib/webdoo_3d.min.js"
