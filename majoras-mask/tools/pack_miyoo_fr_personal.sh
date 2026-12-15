#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
TREE=$(cd "${1:?build tree}" && pwd); OUT=$(readlink -f "${2:?out zip}")
TC="${MIYOO_TOOLCHAIN:-/opt/miyoomini-toolchain}/usr/bin/arm-linux-gnueabihf-"
STAGE=$(mktemp -d)
"${TC}strip" -o "$STAGE/mm" "$TREE/build/hh-miyoo/mm"
python3 "$HERE/miyoo/tools/miyoo_pack.py" "$HERE/miyoo/game.json" --build "$STAGE" -o "$OUT"
python3 - "$OUT" "$TREE/build/hh-pack.bin" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1], 'a', zipfile.ZIP_DEFLATED)
zi = zipfile.ZipInfo('App/MajorasMask/data/mm_pack.bin', (2020, 1, 1, 0, 0, 0))
zi.compress_type = zipfile.ZIP_DEFLATED
zi.external_attr = 0o644 << 16
z.writestr(zi, open(sys.argv[2], 'rb').read())
z.close()
PY
rm -rf "$STAGE"
ls -l "$OUT"
