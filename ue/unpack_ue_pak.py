"""解包未加密的 Unreal Engine .pak，并按索引里的 SHA1 校验每个文件。

用法:
  python unpack_ue_pak.py --pak <file.pak> --list
  python unpack_ue_pak.py --pak <file.pak> --out <dir>

说明: 只处理索引未加密的 pak；压缩块按 UE 的 zlib 分块逐块解压。
输出目录里额外写一份 _pak_manifest.json，记录挂载点、条目与校验结果。
"""
import argparse
import hashlib
import json
import os
import struct
import zlib

MAGIC = 0x5A6F12E1
KNOWN_METHOD = {0: "none", 1: "zlib"}


def fstring(buf, pos):
    (n,) = struct.unpack_from("<i", buf, pos)
    pos += 4
    if n < 0:
        n = -n
        return buf[pos:pos + n * 2].decode("utf-16-le", "replace").rstrip("\x00"), pos + n * 2
    return buf[pos:pos + n].rstrip(b"\x00").decode("utf-8", "replace"), pos + n


def pak_info(path):
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        fh.seek(max(0, size - 1024))
        tail = fh.read()
    i = tail.rfind(struct.pack("<I", MAGIC))
    if i < 0:
        raise RuntimeError("找不到 FPakInfo 魔数，不是 Unreal .pak")
    version = struct.unpack_from("<i", tail, i + 4)[0]
    index_offset = struct.unpack_from("<q", tail, i + 8)[0]
    index_size = struct.unpack_from("<q", tail, i + 16)[0]
    index_hash = tail[i + 24:i + 44].hex()
    return version, index_offset, index_size, index_hash


def looks_like_name(buf, pos):
    if pos + 8 > len(buf):
        return False
    (n,) = struct.unpack_from("<i", buf, pos)
    if not (5 <= n <= 512) or pos + 4 + n > len(buf):
        return False
    raw = buf[pos + 4:pos + 4 + n]
    return (raw.endswith(b"\x00") and b"/" in raw
            and all(32 <= c < 127 for c in raw[:-1])
            and raw[:1] in (b"M", b"T"))


def parse_index(index):
    mount, pos = fstring(index, 0)
    (count,) = struct.unpack_from("<i", index, pos)
    pos += 4
    starts = []
    while pos < len(index) - 8:
        if not looks_like_name(index, pos):
            break
        name, after = fstring(index, pos)
        starts.append((pos, name, after))
        q = after + 48
        while q < len(index) - 8 and not looks_like_name(index, q):
            q += 1
        pos = q if q < len(index) - 8 else len(index)
    entries = []
    for k, (start, name, after) in enumerate(starts):
        off, size, usize, method = struct.unpack_from("<qqqi", index, after)
        sha1 = index[after + 28:after + 48].hex()
        end = starts[k + 1][0] if k + 1 < len(starts) else len(index)
        extra = index[after + 48:end]
        blocks = []
        if len(extra) >= 4:
            (nblocks,) = struct.unpack_from("<i", extra, 0)
            if 0 <= nblocks <= 4096 and len(extra) >= 4 + 16 * nblocks:
                for b in range(nblocks):
                    cs, ce = struct.unpack_from("<qq", extra, 4 + 16 * b)
                    blocks.append((cs, ce))
        entries.append(dict(name=name, offset=off, size=size, usize=usize,
                            method=method, sha1=sha1, extra_len=len(extra),
                            blocks=blocks))
    return mount, count, entries


def inflate(blob):
    for wbits in (15, -15, 31):
        try:
            return zlib.decompress(blob, wbits)
        except zlib.error:
            continue
    raise RuntimeError("zlib 解压失败")


def extract(pak, out, version, index_offset, mount, entries):
    os.makedirs(out, exist_ok=True)
    results = []
    with open(pak, "rb") as fh:
        for k, e in enumerate(entries):
            next_off = entries[k + 1]["offset"] if k + 1 < len(entries) else index_offset
            header_size = next_off - e["offset"] - e["size"]
            # 乱序索引 pak 上 next_off 推出的 header_size 可能为负（负偏移读取）：
            # 该条判 FAIL 计入 results，不产出负偏移，继续处理其余条目。
            if header_size < 0:
                results.append(dict(name=e["name"], ok=False,
                                    error="header_size=%d 为负（索引乱序，无法定位数据）" % header_size,
                                    header_size=header_size))
                continue
            data_offset = e["offset"] + header_size
            try:
                stored = b""
                data = b""
                if e["blocks"] and e["method"] != 0:
                    for cs, ce in e["blocks"]:
                        fh.seek(cs)
                        chunk = fh.read(ce - cs)
                        stored += chunk
                        data += inflate(chunk)
                else:
                    fh.seek(data_offset)
                    stored = fh.read(e["size"])
                    data = inflate(stored) if e["method"] != 0 else stored
                # FPakEntry.Hash 是 pak 内实际存放字节（压缩后）的 SHA1
                ok = (len(data) == e["usize"] and len(stored) == e["size"]
                      and hashlib.sha1(stored).hexdigest() == e["sha1"])
                if ok:
                    rel = os.path.normpath(e["name"]).replace("\\", "/")
                    if rel.startswith(".."):
                        raise RuntimeError("路径越界: " + e["name"])
                    dst = os.path.join(out, *rel.split("/"))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(dst, "wb") as o:
                        o.write(data)
                results.append(dict(name=e["name"], ok=ok, bytes=len(data),
                                    header_size=header_size,
                                    method=KNOWN_METHOD.get(e["method"], e["method"])))
            except Exception as exc:
                results.append(dict(name=e["name"], ok=False, error=str(exc),
                                    header_size=header_size))
    manifest = dict(pak=os.path.abspath(pak), version=version, mount_point=mount,
                    out=os.path.abspath(out), total=len(entries),
                    verified=sum(1 for r in results if r["ok"]), results=results)
    with open(os.path.join(out, "_pak_manifest.json"), "w", encoding="utf-8") as o:
        json.dump(manifest, o, ensure_ascii=False, indent=2)
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pak", required=True)
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    version, index_offset, index_size, index_hash = pak_info(args.pak)
    with open(args.pak, "rb") as fh:
        fh.seek(index_offset)
        index = fh.read(index_size)
    if hashlib.sha1(index).hexdigest() != index_hash:
        print("WARN: 索引 SHA1 不匹配（可能被加密或改过），仍尝试解析")
    mount, count, entries = parse_index(index)
    print("PAK_VERSION=%d INDEX_OFFSET=%d INDEX_SIZE=%d INDEX_SHA1=%s"
          % (version, index_offset, index_size, index_hash))
    print("MOUNT=%s" % mount)
    print("ENTRIES=%d PARSED=%d" % (count, len(entries)))
    # 数量不一致说明索引有条目没解析出来（解包会静默丢文件）：
    # 用 looks_like_name 启发式尽力从索引里回收缺失条目名列出来，并计入退出码。
    missing_names = []
    if len(entries) != count:
        known = {e["name"] for e in entries}
        pos = 0
        while pos < len(index) - 8:
            if looks_like_name(index, pos):
                name, after = fstring(index, pos)
                if name not in known:
                    missing_names.append(name)
                pos = after + 48
            else:
                pos += 1
        missing_names = [n for n in missing_names if n not in known]
        print("WARN: 索引声明 %d 条, 实际解析 %d 条, 缺失 %d 条（尽力回收的条目名）:"
              % (count, len(entries), count - len(entries)))
        for n in missing_names or ["<无法从索引回收条目名>"]:
            print("  MISSING", n)
    if args.list:
        for e in entries:
            print("  %-58s off=%-10d size=%-9d usize=%-9d method=%d blocks=%d extra=%d"
                  % (e["name"], e["offset"], e["size"], e["usize"], e["method"],
                     len(e["blocks"]), e["extra_len"]))
        return 0 if len(entries) == count else 1
    if not args.out:
        raise SystemExit("需要 --out <目录> 或 --list")
    m = extract(args.pak, args.out, version, index_offset, mount, entries)
    print("EXTRACTED=%d/%d OUT=%s" % (m["verified"], m["total"], m["out"]))
    for r in m["results"]:
        if not r["ok"]:
            print("  FAIL", r["name"], r.get("error", "SHA1/size 不符"))
    # verified==total 与索引数量一致两者取「或」，任一不满足即 exit 1
    ok = (m["verified"] == m["total"]) and (len(m["results"]) == m["total"]) \
        and len(entries) == count
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
