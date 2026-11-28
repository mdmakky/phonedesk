#!/usr/bin/env python3
"""Read layout values from compiled XAML (XBF 2.1) inside a Phone Link package, for matching its UI.

    tools/xbf.py <appxbundle> <module> [index ...]

Lists the module's XAML files, or prints element types, properties and literal values of the
chosen ones. Needs WinUI's StableXbf index tables (downloaded once into ~/.cache/realink/winui).
Nothing from the package is written into this project.
"""
import csv
import io
import re
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

WINUI = Path.home() / ".cache/realink/winui"
TABLES = "https://raw.githubusercontent.com/microsoft/microsoft-ui-xaml/main/dxaml/xcp/tools/XCPTypesAutoGen/XamlGen/"


def table(name):
    path = WINUI / f"{name}.csv"
    if not path.is_file():
        WINUI.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(TABLES + f"{name}.g.csv", timeout=60).read())
    return {int(r[2]): r[0] for r in csv.reader(path.open())}


def pri(bundle, module):
    with zipfile.ZipFile(bundle) as outer:
        inner = next(n for n in outer.namelist() if re.search(r"_x64\.msix$", n) and not n.startswith("AppxMetadata"))
        with zipfile.ZipFile(io.BytesIO(outer.read(inner))) as package:
            return package.read(f"{module}.pri")


def blobs(data):
    names = [m.decode() for m in re.findall(rb"([A-Za-z0-9_.]+)\.xbf\x00", data)]
    found, i = [], 0
    while (i := data.find(b"XBF\x00", i)) >= 0:
        meta, node = struct.unpack_from("<II", data, i + 4)
        found.append(data[i:i + 12 + meta + node])
        i += 4
    return names, found


def dump(blob, props, types):
    _, meta, node, _, _, *off = struct.unpack_from("<4sIIII6Q", blob, 0)

    def strings(p):
        n, = struct.unpack_from("<I", blob, p); p += 4; out = []
        for _ in range(n):
            size, = struct.unpack_from("<I", blob, p); p += 4
            out.append(blob[p:p + 2 * size].decode("utf-16le", "replace")); p += 2 * size + 2
        return out

    def records(p, k):
        n, = struct.unpack_from("<I", blob, p)
        return [struct.unpack_from("<" + "I" * k, blob, p + 4 + i * 4 * k) for i in range(n)]

    st, typ, prop = strings(12 + off[0]), records(12 + off[3], 3), records(12 + off[4], 3)
    body = blob[12 + meta:12 + meta + node]

    def name(i, known, custom):
        if i & 0x8000:
            return known.get(i & 0x7FFF, f"k{i & 0x7FFF}")
        return st[custom[i][2]] if i < len(custom) and custom[i][2] < len(st) else f"c{i}"

    def value(j):
        t = body[j]
        if t == 3: return round(struct.unpack_from("<f", body, j + 1)[0], 2), 5
        if t == 4: return struct.unpack_from("<i", body, j + 1)[0], 5
        if t == 5:
            k = struct.unpack_from("<H", body, j + 1)[0]
            return (repr(st[k]) if k < len(st) else None), 3
        if t == 6: return tuple(round(x, 1) for x in struct.unpack_from("<4f", body, j + 1)), 17
        if t == 7:
            kind, v = struct.unpack_from("<If", body, j + 1)
            return f"{v:g}" + {0: "auto", 1: "px", 2: "*"}.get(kind, "?"), 9
        if t == 8: return "#%08X" % struct.unpack_from("<I", body, j + 1)[0], 5
        return None, 0

    out, i = [], 0
    while i < len(body) - 3:
        op, idx = body[i], struct.unpack_from("<H", body, i + 1)[0]
        if op == 0x14 and ((idx & 0x8000 and (idx & 0x7FFF) in types) or idx < len(typ)):
            out.append(f"\n<{name(idx, types, typ)}>"); i += 3; continue
        if op in (0x1A, 0x15) and ((idx & 0x8000 and (idx & 0x7FFF) in props) or idx < len(prop)):
            v, n = value(i + 3)
            if n and v is not None:
                out.append(f" {name(idx, props, prop).split('_')[-1]}={v}"); i += 3 + n; continue
        i += 1
    return "".join(out)


def main():
    bundle, module, *picked = sys.argv[1:]
    names, found = blobs(pri(bundle, module))
    if not picked:
        for i, blob in enumerate(found):
            print(i, len(blob), names[i] if i < len(names) else "?")
        return
    props, types = table("StableXbfPropertyIndexes"), table("StableXbfTypeIndexes")
    for i in map(int, picked):
        print(f"## {i} {names[i] if i < len(names) else '?'}{dump(found[i], props, types)}")


if __name__ == "__main__":
    main()
