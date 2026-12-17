#!/usr/bin/env python3
"""Extract Auto-Rig Pro Rig Library blend files into a flat rig library.

Pure stdlib. Creates (never deletes). Idempotent: existing blends are
skipped unless --force. Generates an _index.md manifest.
"""

import argparse
import os
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

from contract.paths import ASSETS  # noqa: E402

DEFAULT_ZIP = os.path.join(ASSETS, "mv", "addons", "AutoRigPro", "Auto-Rig Pro Rig Library.zip")
DEFAULT_OUT = os.path.join(ASSETS, "mv", "pro", "lib", "rig_library")
ZIP_PREFIX = "CGown.com/Auto-Rig Pro Rig Library/"
INDEX_NAME = "_index.md"
INDEX_NOTE = (
    "ARP 官方已绑定角色库，验证 rig 与动画的对照基准，可 Link 进 workflow 主文件"
)


def parse_args():
    p = argparse.ArgumentParser(description="Unpack ARP Rig Library blends into a flat library.")
    p.add_argument("--zip", default=DEFAULT_ZIP, help="Path to the ARP Rig Library zip")
    p.add_argument("--out", default=DEFAULT_OUT, help="Output rig_library directory")
    p.add_argument("--force", action="store_true", help="Overwrite existing blend files")
    return p.parse_args()


def main():
    args = parse_args()

    if not os.path.isfile(args.zip):
        print("[RIGLIB] ERROR zip not found: %s" % args.zip, file=sys.stderr)
        sys.exit(1)

    os.makedirs(args.out, exist_ok=True)

    entries = []  # (filename, size, source)
    extracted = 0

    with zipfile.ZipFile(args.zip) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if not name.startswith(ZIP_PREFIX):
                continue
            base = name[len(ZIP_PREFIX):]
            # flat: skip anything living in a subdirectory of the prefix
            if "/" in base or "\\" in base:
                continue
            if not base.lower().endswith(".blend"):
                continue
            if base in (INDEX_NAME,):
                continue

            dest = os.path.join(args.out, base)
            if os.path.exists(dest) and not args.force:
                print("[RIGLIB] skip (exists) %s" % base)
                entries.append((base, os.path.getsize(dest), "existing"))
                continue

            with zf.open(info) as src, open(dest, "wb") as dst:
                dst.write(src.read())

            size = os.path.getsize(dest)
            print("[RIGLIB] %s %d" % (base, size))
            entries.append((base, size, name))
            extracted += 1

    # manifest: create only, never overwrite? Spec says "解压完生成" — regenerate index each run.
    index_path = os.path.join(args.out, INDEX_NAME)
    lines = [
        "# ARP Rig Library Index",
        "",
        INDEX_NOTE,
        "",
        "| 文件名 | 大小 (bytes) | 来源 |",
        "|---|---|---|",
    ]
    for fname, size, source in sorted(entries):
        lines.append("| %s | %d | %s |" % (fname, size, source))
    lines.append("")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("[RIGLIB] SUMMARY n=%d index=%s" % (len(entries), os.path.exists(index_path)))


if __name__ == "__main__":
    main()
