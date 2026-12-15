#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DIR=${1:?dir}; US_ROM=$(readlink -f "${2:?usa rom}"); PAL_ROM=$(readlink -f "${3:?pal 1.1 rom}")
MM_COMMIT=bf6bd9d0d3a90fe2f8960e034fbfd328e8bdef22
git clone https://github.com/zeldaret/mm.git "$DIR"
cd "$DIR" && git checkout -q $MM_COMMIT
cp "$US_ROM" baseroms/n64-us/baserom.z64
python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
make -C tools -j4
P=.venv/bin/python3; E=extracted/n64-us
$P tools/decompress_baserom.py -v n64-us
$P tools/extract_baserom.py baseroms/n64-us/baserom-decompressed.z64 $E/baserom -v n64-us
$P tools/extract_incbins.py $E/baserom $E/incbin -v n64-us
$P tools/extract_yars.py $E/baserom -v n64-us
make assets
make -j"$(nproc)" rom
git apply "$HERE/decomp.patch"
git apply "$HERE/fr.patch"
cp -r "$HERE/hh" .
$P "$HERE/tools/build_fr_assets.py" "$DIR" "$PAL_ROM"
make COMPARE=0 -j"$(nproc)" rom
make -f hh/Makefile.handheld pack
make -f hh/Makefile.handheld PLAT=miyoo -j"$(nproc)"
