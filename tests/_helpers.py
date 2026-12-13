"""Shared test helpers for `tests/`."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from um import scan  # noqa: E402


def make(root: Path, files: dict):
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())


def engine_of(tmp_path, files):
    make(tmp_path, files)
    hits, _ = scan.detect(scan.Index(tmp_path))
    return hits[0][0], hits[0][3]


def _pe(managed=True, arch=0x14C, pad=0, dirs=16):
    # minimal PE (x86 PE32 by default, PE32+ for arch=0x8664), optionally with a CLR header
    # directory entry, padded by `pad` bytes so tests can control file sizes. `dirs` is the
    # declared NumberOfRvaAndSizes; the section table begins right after the declared directories.
    pe = bytearray(1024 + pad)
    pe[0:2] = b"MZ"
    struct.pack_into("<I", pe, 0x3C, 0x80)
    pe[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", pe, 0x84, arch)
    opt = 0x80 + 24
    struct.pack_into("<H", pe, opt, 0x20B if arch == 0x8664 else 0x10B)
    struct.pack_into("<I", pe, opt + (108 if arch == 0x8664 else 92), dirs)
    if managed:
        struct.pack_into("<I", pe, opt + (112 if arch == 0x8664 else 96) + 14 * 8, 0x2000)
    return bytes(pe)


def _named_game(tmp_path, name, files):
    d = tmp_path / name
    make(d, dict({f"f{i}.txt": "x" for i in range(6)}, **files))
    return scan.scan(str(d))
