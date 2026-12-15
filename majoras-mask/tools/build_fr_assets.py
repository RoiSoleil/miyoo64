#!/usr/bin/env python3
import re
import struct
import sys
from pathlib import Path

from fr_textures import TEXTURES

FMT_BPP = {'i4': 4, 'ia4': 4, 'i8': 8, 'ia8': 8, 'rgba16': 16, 'rgba32': 32, 'ia16': 16}
PAL_DMADATA = 0x1A8D0
PAL_FILES = {
    'item_name_static_fra': 21,
    'map_name_static_fra': 25,
    'message_data_static_fra': 42,
    'title_static': 1140,
    'icon_item_jpn_static_fra': 14,
    'do_action_static_fra': 35,
    'fra_daytelop_static': 1151,
    'schedule_static': 31,
    'week_static': 1148,
    'parameter_static2_fra': 1146,
    'object_boss01': 861,
    'object_boss02': 862,
    'object_boss03': 863,
    'object_boss07': 866,
    'object_boss_hakugin': 948,
    'object_mag': 817,
    'locerrmsg': 1142,
    'nes_font_static': 39,
}
MISSING_IDS = [
    0x000B, 0x0010, 0x0012, 0x0013, 0x002B, 0x002C, 0x002D, 0x002F, 0x0030, 0x0031, 0x0037, 0x0040, 0x004D,
    0x004E, 0x0051, 0x0053, 0x0054, 0x0061, 0x0064, 0x006E, 0x0070, 0x0071, 0x0072, 0x0073, 0x0074, 0x0075,
    0x0076, 0x0077, 0x0094, 0x009F, 0x00A2, 0x00A3, 0x00A4, 0x00AC, 0x00AD, 0x00AE, 0x00AF, 0x00B0, 0x00B1,
    0x00B2, 0x00BA, 0x00BB, 0x00BC, 0x00BD, 0x00BE, 0x00BF, 0x00C0, 0x020B, 0x020E, 0x023E, 0x0306, 0x0727,
    0x0807, 0x0851, 0x085D, 0x0931, 0x0938, 0x0972, 0x09C7, 0x1134, 0x1135, 0x170B, 0x1711, 0x171C, 0x1726,
    0x1727, 0x1731, 0x1787, 0x181B, 0x1824, 0x193A, 0x1B67, 0x1B77, 0x1B7D, 0x1B81, 0x1B96, 0x2023, 0x2024,
    0x2070, 0x215E, 0x2162, 0x2776, 0x2778,
]


def yaz0(data):
    assert data[:4] == b'Yaz0'
    size = struct.unpack('>I', data[4:8])[0]
    out = bytearray()
    i = 16
    while len(out) < size:
        code = data[i]
        i += 1
        for b in range(8):
            if len(out) >= size:
                break
            if code & (0x80 >> b):
                out.append(data[i])
                i += 1
            else:
                b1, b2 = data[i], data[i + 1]
                i += 2
                dist = ((b1 & 0xF) << 8 | b2) + 1
                n = b1 >> 4
                if n == 0:
                    n = data[i] + 0x12
                    i += 1
                else:
                    n += 2
                for _ in range(n):
                    out.append(out[-dist])
    return bytes(out)


def extract_pal_files(rom_path):
    rom = Path(rom_path).read_bytes()
    max_idx = max(PAL_FILES.values())
    out = {}
    off = PAL_DMADATA
    idx_to_name = {v: k for k, v in PAL_FILES.items()}
    for idx in range(max_idx + 1):
        vs, ve, ps, pe = struct.unpack('>4I', rom[off:off + 16])
        off += 16
        if idx not in idx_to_name:
            continue
        if ps == 0xFFFFFFFF and pe == 0xFFFFFFFF:
            continue
        vsize = ve - vs
        if pe == 0:
            data = rom[ps:ps + vsize]
        else:
            data = yaz0(rom[ps:pe])
        out[idx_to_name[idx]] = data
    return out


def unarchive(ab):
    first_off = struct.unpack_from('>I', ab, 0)[0]
    first_size = struct.unpack_from('>I', ab, 4)[0]
    metas = [(first_off, first_off + first_size)]
    off = 4
    while off < first_off - 4:
        e = struct.unpack_from('>I', ab, off)[0]
        nxt = struct.unpack_from('>I', ab, off + 4)[0]
        metas.append((e + first_off, nxt + first_off))
        off += 4
    out = bytearray()
    for a, b in metas:
        out += yaz0(ab[a:b])
    return bytes(out)


def sym_to_inc(build):
    m = {}
    root = build / 'extracted/n64-us/assets'
    for p in sorted(root.rglob('*.c')):
        try:
            txt = p.read_text(errors='ignore')
        except Exception:
            continue
        for mm in re.finditer(r'\b(?:u64|u32|u16|u8)\s+(\w+)\s*\[\s*\]\s*=\s*\{\s*#include\s+"([^"]+)"', txt):
            m[mm.group(1)] = (str(p.relative_to(build / 'extracted/n64-us')), mm.group(2))
    return m


def inc_text(data):
    if len(data) % 8:
        data = data + b'\0' * (8 - len(data) % 8)
    words = [int.from_bytes(data[i:i + 8], 'big') for i in range(0, len(data), 8)]
    lines = []
    for i in range(0, len(words), 4):
        lines.append('    ' + ', '.join(f'0x{w:016X}' for w in words[i:i + 4]) + ',')
    return '\n'.join(lines) + '\n'


def split_pal_messages(data):
    msgs = []
    pos = 0
    while pos < len(data):
        idx = data.find(b'\xbf', pos)
        if idx < 0:
            break
        msgs.append(data[pos:idx])
        pos = (idx + 4) & ~3
    return msgs


def merge_messages(build, pal_files):
    us_path = build / 'extracted/n64-us/text/message_data.h'
    us = us_path.read_text()
    parts = re.split(r'(?=DEFINE_MESSAGE\()', us)
    blocks = []
    for p in parts:
        m = re.match(r'DEFINE_MESSAGE\((0x[0-9A-Fa-f]+)\s*,\s*(0x[0-9A-Fa-f]+)\s*,\s*(0x[0-9A-Fa-f]+)\s*,', p)
        if not m:
            continue
        blocks.append((int(m.group(1), 16), m.group(2), m.group(3), p.rstrip() + '\n'))
    missing = set(MISSING_IDS)
    us_filtered = [b[0] for b in blocks if b[0] not in missing]
    pal_ids = us_filtered[:2828] + [0x1920] + us_filtered[2828:]
    pal_msgs = split_pal_messages(pal_files['message_data_static_fra'])
    if len(pal_msgs) < len(pal_ids):
        raise SystemExit('PAL message bank too short')
    fr = {}
    for id_, data in zip(pal_ids, pal_msgs):
        if id_ != 0x1920:
            fr[id_] = data
    out = []
    for id_, typ, ypos, block in blocks:
        if id_ not in fr:
            out.append(block)
            continue
        data = fr[id_]
        body = ','.join(f'0x{b:02X}' for b in data) + ','
        out.append(f'DEFINE_MESSAGE(0x{id_:04X}, {typ}, {ypos},\nMSG(\n{body}\n)\n)\n')
    us_path.write_text('\n'.join(out) + '\n')


def main():
    if len(sys.argv) != 3:
        raise SystemExit('usage: build_fr_assets.py <build tree> <PAL 1.1 ROM .z64>')
    build = Path(sys.argv[1])
    pal = extract_pal_files(sys.argv[2])
    for fn in ('item_name_static_fra', 'map_name_static_fra'):
        pal[fn + '.unarchive'] = unarchive(pal[fn])
    symmap = sym_to_inc(build)
    changed_c = set()
    wrote = 0
    for sym, fn, off, fmt, w, h in TEXTURES:
        if sym not in symmap:
            raise SystemExit('missing symbol ' + sym)
        bpp = FMT_BPP[fmt]
        size = (bpp * w * h + 7) // 8
        key = fn + '.unarchive' if (fn + '.unarchive') in pal else fn
        raw = pal[key]
        data = raw[off:off + size]
        if len(data) != size:
            raise SystemExit(f'range error {sym}')
        cpath, inc_rel = symmap[sym]
        inc_path = build / 'build/n64-us' / inc_rel
        inc_path.write_text(inc_text(data))
        changed_c.add(cpath)
        wrote += 1
    font = pal['nes_font_static']
    for sym in list(symmap):
        m = re.match(r'^gMsgChar([0-9A-F]{2})', sym)
        if not m:
            continue
        off = (int(m.group(1), 16) - 0x20) * 0x80
        data = font[off:off + 0x80]
        if len(data) != 0x80:
            raise SystemExit('font range error ' + sym)
        cpath, inc_rel = symmap[sym]
        (build / 'build/n64-us' / inc_rel).write_text(inc_text(data))
        changed_c.add(cpath)
        wrote += 1
    merge_messages(build, pal)
    vtxp = build / 'extracted/n64-us/assets/overlays/ovl_file_choose/D_80813DF0.vtx.inc'
    vt = vtxp.read_text()
    old = ("\tVTX(-100, -36, 0, 0, 0, 255, 255, 255, 255),\n"
           "\tVTX(-4, -36, 0, 3072, 0, 255, 255, 255, 255),\n"
           "\tVTX(-100, -52, 0, 0, 512, 255, 255, 255, 255),\n"
           "\tVTX(-4, -52, 0, 3072, 512, 255, 255, 255, 255),\n")
    new = ("\tVTX(-100, -36, 0, 0, 0, 255, 255, 255, 255),\n"
           "\tVTX(28, -36, 0, 4096, 0, 255, 255, 255, 255),\n"
           "\tVTX(-100, -52, 0, 0, 512, 255, 255, 255, 255),\n"
           "\tVTX(28, -52, 0, 4096, 512, 255, 255, 255, 255),\n")
    if old in vt:
        vtxp.write_text(vt.replace(old, new, 1))
    for cpath in changed_c:
        obj = build / 'build/n64-us' / (cpath[:-2] + '.o')
        for p in (obj, Path(str(obj)[:-2] + '.yar.o')):
            if p.exists():
                p.unlink()
    for rel in ('build/n64-us/src/overlays/gamestates/ovl_file_choose/z_file_nameset_data.o',
                'build/n64-us/assets/text/message_data.enc.h',
                'build/n64-us/assets/text/message_data_static.o',
                'build/n64-us/src/code/z_message.o'):
        p = build / rel
        if p.exists():
            p.unlink()
    import shutil
    tb = build / 'build/hh-texbe'
    if tb.exists():
        shutil.rmtree(tb)
    print(f'patched {wrote} textures, {len(changed_c)} asset C files')


if __name__ == '__main__':
    main()
