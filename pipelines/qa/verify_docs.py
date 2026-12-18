# -*- coding: utf-8 -*-
"""文档审计：扫描项目 .md 文档中引用的文件路径，报告断链 / 同名重复。

契约：.specify/specs/002-optimize-mv-pipeline/contracts/doc-audit.md（mv-doc-audit/v1）
只读工具：不修改任何文件；纯 Python，不 import unreal/bpy（宪章原则 II）。

用法（仓库根运行）：
    python Scripts/MV/pipelines/qa/verify_docs.py [--root <repo>] [--report <path.json>]

扫描范围：根 AGENTS.md + Scripts/**/*.md（.specify/ 等治理/历史区不做断链判定）。
exit：0=PASS（无断链）  1=FAIL（存在断链）  2=用法错误
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

SCHEMA = "mv-doc-audit/v1"
KNOWN_EXT = (".py", ".ps1", ".bat", ".cmd", ".json", ".md", ".fbx", ".blend", ".uproject")
SCOPE_ROOTS = ["AGENTS.md", "Scripts"]
EXCLUDED = ["Assets", "Content", "Saved", "Tools", "Plugins", "vendor", ".specify", "__pycache__", ".tmp", "cutscene"]
# 历史/备份/冻结归档区：不做断链判定（引用为历史事实；宪章原则 IV 保留内容，不删除）
ARCHIVE_ZONES = ["Scripts/Docs", "Saved/MV/_Bak", "Scripts/MV/legacy"]
# 每目录惯例名（不同目录下的 README/AGENTS 不是"重复文档"）
CONVENTIONAL_NAMES = {"readme.md", "agents.md"}
RE_COPY_SUFFIX = re.compile(r"\s*\(\d+\)$")

# 反引号 span / 命令行
RE_BACKTICK = re.compile(r"`([^`\n]+)`")
RE_PY_CMD = re.compile(r"(?<![\w/\\])pythonw?\s+((?:[A-Za-z]:[\\/]|[./]?)[\w./\\-]*\.(?:py|ps1|bat|cmd))(?=$|[\s`])", re.I)
RE_PS_CMD = re.compile(r"(?<![\w/\\])(?:powershell|pwsh)\s+(?:(?:-NoProfile|-NonInteractive|-ExecutionPolicy\s+\S+|-File\s+[\w./\\-]+)\s+)*-File\s+([\w./\\-]+\.(?:ps1|bat|cmd))(?=$|[\s`])", re.I)


def _exempt_reason(candidate):
    c = candidate.strip()
    if "<" in c or ">" in c:
        return "template_placeholder"
    if "*" in c:
        return "wildcard"
    if "..." in c or "…" in c:
        return "ellipsis"
    if "{" in c or "}" in c:
        return "brace_expansion"
    if "=" in c:
        return "command_fragment"
    norm = c.replace("\\", "/")
    if norm == "Saved" or norm.startswith("Saved/"):
        return "runtime_artifact"
    low = c.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return "url"
    if c.startswith("/Game/"):
        return "ue_virtual_path"
    return None


def _is_path_candidate(span):
    """反引号 span 是否像一个文件路径（无空格、带已知扩展名、非裸词）。"""
    c = span.strip()
    if " " in c or "\t" in c:
        return False
    low = c.lower()
    if not low.endswith(KNOWN_EXT):
        return False
    has_sep = "/" in c or "\\" in c
    has_drive = bool(re.match(r"^[A-Za-z]:", c))
    if not (has_sep or has_drive):
        return False  # 裸词（如 README.md / sections.json）不判
    return True


def _resolve_bases(rel_doc):
    """解析基准（按序）：仓库根 → 文档所在目录 → Scripts/MV 项目根（Scripts/MV 下的文档）。"""
    bases = [""]
    doc_dir = os.path.dirname(rel_doc)
    if doc_dir:
        bases.append(doc_dir)
    if rel_doc == "Scripts/MV" or rel_doc.startswith("Scripts/MV/"):
        bases.append("Scripts/MV")
    return bases


def _resolve(root, bases, candidate):
    """候选路径 → 是否存在的磁盘文件/目录。

    解析顺序：Windows 绝对路径 → 各基准目录依次（仓库根 / 文档目录 / Scripts/MV）。
    """
    c = candidate.strip().strip("`'\"")
    c = c.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", c):  # Windows 绝对路径
        return os.path.exists(c)
    for base in bases:
        if os.path.exists(os.path.join(root, base, c)):
            return True
    return False


def extract_candidates(root, rel_doc, lines):
    """逐行提取 (line_no, candidate)；豁免项另行返回。"""
    bases = _resolve_bases(rel_doc)
    candidates, exempted = [], []
    for i, line in enumerate(lines, 1):
        for m in RE_BACKTICK.finditer(line):
            span = m.group(1).strip()
            if " " in span or "\t" in span:
                continue
            reason = _exempt_reason(span)
            if reason:
                exempted.append({"file": rel_doc, "line": i, "path": span, "reason": reason})
                continue
            if not _is_path_candidate(span):
                continue
            if not _resolve(root, bases, span):
                candidates.append({"file": rel_doc, "line": i, "path": span})
        for rx in (RE_PY_CMD, RE_PS_CMD):
            for m in rx.finditer(line):
                cand = m.group(1)
                if not _resolve(root, bases, cand):
                    candidates.append({"file": rel_doc, "line": i, "path": cand})
    return candidates, exempted


def _in_archive_zone(rel):
    for z in ARCHIVE_ZONES:
        if rel == z or rel.startswith(z + "/"):
            return True
    return False


def collect_md_files(root):
    files = []
    agents = os.path.join(root, "AGENTS.md")
    if os.path.isfile(agents):
        files.append("AGENTS.md")
    scripts_dir = os.path.join(root, "Scripts")
    if os.path.isdir(scripts_dir):
        for dirpath, dirnames, filenames in os.walk(scripts_dir):
            rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
            dirnames[:] = [d for d in dirnames
                           if d not in EXCLUDED and not _in_archive_zone("%s/%s" % (rel_dir, d))]
            for fn in sorted(filenames):
                if fn.lower().endswith(".md"):
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, root).replace(os.sep, "/")
                    if not _in_archive_zone(rel):
                        files.append(rel)
    return sorted(set(files))


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _dup_key(rel):
    base = os.path.basename(rel).lower()
    if base in CONVENTIONAL_NAMES:
        return None
    stem, ext = os.path.splitext(base)
    return RE_COPY_SUFFIX.sub("", stem) + ext


def find_duplicates(root, md_files):
    groups = {}
    for rel in md_files:
        key = _dup_key(rel)
        if key is not None:
            groups.setdefault(key, []).append(rel)
    divergent, identical = [], []
    for key, rels in sorted(groups.items()):
        if len(rels) < 2:
            continue
        rels = sorted(rels)
        stem, ext = os.path.splitext(os.path.basename(rels[0]))
        name = RE_COPY_SUFFIX.sub("", stem) + ext
        hashes = {r: sha256_of(os.path.join(root, *r.split("/"))) for r in rels}
        if len(set(hashes.values())) == 1:
            identical.append({"name": name, "files": rels, "sha256": next(iter(hashes.values()))})
        else:
            base, base_hash = rels[0], hashes[rels[0]]
            for other in rels[1:]:
                if hashes[other] != base_hash:
                    divergent.append({"name": name, "a": base, "b": other,
                                      "sha256_a": base_hash, "sha256_b": hashes[other]})
    return divergent, identical


def audit(root):
    md_files = collect_md_files(root)
    broken, exempted, skipped = [], [], []
    for rel in md_files:
        with open(os.path.join(root, *rel.split("/")), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        if lines and "doc-audit:skip" in lines[0]:  # 文件级豁免：历史台账/设计记录
            skipped.append(rel)
            continue
        c, e = extract_candidates(root, rel, lines)
        broken.extend(c)
        exempted.extend(e)
    divergent, identical = find_duplicates(root, md_files)
    broken.sort(key=lambda b: (b["file"], b["line"]))
    exempted.sort(key=lambda b: (b["file"], b["line"]))
    for b in broken:
        b["expected"] = "路径存在（或文档更新为实际路径）"
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "scope": list(SCOPE_ROOTS),
        "excluded": list(EXCLUDED),
        "scanned_files": md_files,
        "skipped_files": skipped,
        "broken": broken,
        "divergent": divergent,
        "identical": identical,
        "exempted": exempted,
        "verdict": "FAIL" if broken else "PASS",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    ap.add_argument("--root", default=default_root, help="仓库根（默认：工具自身位置推导）")
    ap.add_argument("--report", default=None, help="JSON 报告落盘路径（可选）")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("[DOC_AUDIT] ERROR: root 不存在: %s" % root, file=sys.stderr)
        return 2

    rep = audit(root)
    n = len(rep["scanned_files"])
    print("[DOC_AUDIT] %s scanned=%d broken=%d divergent=%d identical=%d exempted=%d skipped=%d"
          % (rep["verdict"], n, len(rep["broken"]), len(rep["divergent"]), len(rep["identical"]),
             len(rep["exempted"]), len(rep["skipped_files"])))
    for b in rep["broken"]:
        print("[DOC_AUDIT] FAIL %s:%d %s" % (b["file"], b["line"], b["path"]))
    for d in rep["divergent"]:
        print("[DOC_AUDIT] WARN divergent %s: %s vs %s" % (d["name"], d["a"], d["b"]))
    for d in rep["identical"]:
        print("[DOC_AUDIT] WARN identical %s: %s" % (d["name"], " / ".join(d["files"])))

    if args.report:
        report = os.path.abspath(args.report)
        parent = os.path.dirname(report)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with open(report, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print("[DOC_AUDIT] report: %s" % report)
    return 1 if rep["broken"] else 0


if __name__ == "__main__":
    sys.exit(main())
