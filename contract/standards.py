# -*- coding: utf-8 -*-
"""标准契约加载与比对：把 Blender / UE / Rig / 阶段官方标准从 JSON 读出并逐项对照源码。

模块功能：只读加载 contract/standards/*.json，用 AST 取源码字面量与 JSON 标准值比对，
任何配置缺失、格式错误或值不符都作为问题返回，不 import unreal / bpy。
"""
import ast
import json
import os

SCHEMA = "mv-standards/v1"
VERSION = 1
STD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "standards")
NAMES = ("blender_standard", "ue_standard", "rig_standard", "stages_standard")


class StandardsError(Exception):
    pass


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_standard(name, std_dir=STD_DIR):
    if name not in NAMES:
        raise StandardsError("未知标准配置: %s" % name)
    path = os.path.join(std_dir, name + ".json")
    if not os.path.isfile(path):
        raise StandardsError("标准配置缺失: %s" % path)
    d = _read_json(path)
    problems = validate_standard(d, name)
    if problems:
        raise StandardsError("%s: %s" % (name, "; ".join(problems)))
    return d


def validate_standard(d, name=""):
    problems = []
    if d.get("schema") != SCHEMA:
        problems.append("schema=%s（期望 %s）" % (d.get("schema"), SCHEMA))
    if int(d.get("version", 0)) != VERSION:
        problems.append("version=%s" % d.get("version"))
    if d.get("id") != name and name:
        problems.append("id=%s（期望 %s）" % (d.get("id"), name))
    checks = d.get("checks")
    if not isinstance(checks, list) or not checks:
        problems.append("checks 必须是非空数组")
        return problems
    for i, c in enumerate(checks):
        if not isinstance(c, dict):
            problems.append("checks[%d] 非对象" % i)
            continue
        if not c.get("id") or not c.get("label") or not c.get("file"):
            problems.append("checks[%d] 缺 id/label/file" % i)
        has_expr, has_contains = "expr" in c, "contains" in c
        if has_expr == has_contains:
            problems.append("checks[%s] 必须且只能有 expr/contains 之一" % c.get("id"))
        if has_expr and "equals" not in c:
            problems.append("checks[%s] 缺 equals" % c.get("id"))
        if ".." in str(c.get("file", "")) or os.path.isabs(str(c.get("file", ""))):
            problems.append("checks[%s] file 必须是相对路径" % c.get("id"))
    return problems


def _normalize(value):
    if isinstance(value, set):
        return sorted(_normalize(v) for v in value)
    if isinstance(value, (tuple, list)):
        return [_normalize(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _normalize(v) for k, v in value.items()}
    return value


def _literal(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError) as e:
        raise StandardsError("无法取字面量: %s" % e)


def _expr(tree, dotted):
    parts = dotted.split(".")
    node = None
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name) and t.id == parts[0]:
                    node = stmt.value
                    break
        if node is not None:
            break
    if node is None:
        raise StandardsError("未找到源码符号 %s" % parts[0])
    for part in parts[1:]:
        if not isinstance(node, ast.Dict):
            raise StandardsError("%s 不是字典，无法取 %s" % (parts[0], part))
        found = None
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and str(k.value) == part:
                found = v
                break
        if found is None:
            raise StandardsError("字典缺键 %s" % part)
        node = found
    return _normalize(_literal(node))


def _check_one(mv_root, c):
    path = os.path.join(mv_root, c["file"])
    if not os.path.isfile(path):
        return False, "源文件缺失: %s" % c["file"]
    if "contains" in c:
        with open(path, encoding="utf-8", errors="replace") as f:
            ok = str(c["contains"]) in f.read()
        return ok, "contains=%r" % c["contains"]
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
        got = _expr(tree, c["expr"])
    except (StandardsError, OSError, SyntaxError) as e:
        return False, "读取失败: %s: %s" % (type(e).__name__, e)
    want = _normalize(c["equals"])
    return got == want, "expected=%r got=%r" % (want, got)


def check_standard(name, mv_root=None, std_dir=STD_DIR):
    if mv_root is None:
        mv_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d = load_standard(name, std_dir)
    results = []
    for c in d["checks"]:
        ok, detail = _check_one(mv_root, c)
        results.append({"id": c["id"], "label": c["label"], "ok": ok,
                        "detail": detail, "file": c["file"]})
    return results


def check_all(mv_root=None, std_dir=STD_DIR):
    all_results, problems = [], []
    for name in NAMES:
        try:
            all_results.extend(check_standard(name, mv_root, std_dir))
        except (StandardsError, OSError, ValueError) as e:
            problems.append("%s: %s" % (name, e))
    return all_results, problems
