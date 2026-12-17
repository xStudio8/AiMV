# -*- coding: utf-8 -*-
"""UDE 批量 MV 跨文件接口契约自检器（纯 stdlib，宿主 Python 直接跑）。

为什么要这个工具：批量器 / 单曲生成器 / 验收器 / 启动器由并行子代理分别产出，
最容易出现的不是语法错，而是「各自都能 py_compile、拼起来却接不上」。
早期版本只有 6 类 AST 静态符号检查、完全不读 JSON，因此既发现不了
「manny_mv.json 的资产路径 != CONTRACT.derive_paths 派生路径」这类最严重的
错配，也发现不了「门禁自己根本没被 run_batch_mv.ps1 接线」——打印 PASS 只会
制造虚假信心。本版补齐 3 类真值检查：

  第 1~6 类（原有，保留）：CONTRACT.* / SINGLE.* 引用、main 签名、@step 集合、
      报告名过滤、跨模块 @step 登记、__main__ 保护。
  第 7 类（本轮核心）：用 json.load 现场读 manny_mv.json / generic_mv.json /
      batch_mv.json，逐键比对契约层 LEGACY_MANNY_PATHS / LEGACY_GENERIC_PATHS，
      核对 derive_paths(song)['SECTIONS_JSON'] 对应段落表真实存在、music 路径
      合法，并调用 CONTRACT.check_layout_registry；契约常量缺失一律 FAIL，
      绝不因为旧版契约层就静默跳过。
  第 8 类：路径模板唯一性——/Game/UDE/MV_ 与 /Game/UDE/Data/ 字面量只允许在
      登记常量 / legacy 配置 / legacy 入口出现，防止再冒出第三套模板。
  第 9 类：门禁自身被接线——run_batch_mv.ps1 必须明文调用
      verify_ude_interfaces.py 与 verify_ude_assets.py。

state 注入（--selftest 负例自证用，不触碰磁盘）：
    state[文件名]        = 伪 py 源码 / 伪配置 JSON 文本 / 伪 ps1 文本；
    state["contract_missing"]   = [名字...]  模拟契约层导出被删；
    state["contract_overrides"] = {名字: 值} 模拟登记值漂移；
    state["contract"]           = 伪契约对象（整体替换）。

CLI:
    python verify_ude_interfaces.py
    python verify_ude_interfaces.py --selftest
输出 VERDICT=PASS / VERDICT=FAIL，退出码 0 / 1。
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
# 契约层与本文件同目录；先插 sys.path 再 import（契约层自身只依赖 stdlib）。
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    import ude_batch_contract as CONTRACT
except Exception as _exc:      # 契约层缺失 / 自身 import 失败也必须判 FAIL
    CONTRACT = None
    IMPORT_ERROR = repr(_exc)
else:
    IMPORT_ERROR = None

CONTRACT_PY = "ude_batch_contract.py"
SINGLE_PY = "build_manny_mv.py"
BATCH_PY = "build_batch_mv.py"
VERIFIER_PY = "verify_ude_batch.py"
PS1 = "run_batch_mv.ps1"
GENERIC_ENTRY_PY = "generate_generic_mv.py"

# 本轮新增：三个配置正式纳入检查对象（此前只读 py 源码）
MANNY_CFG = "manny_mv.json"
GENERIC_CFG = "generic_mv.json"
BATCH_CFG = "batch_mv.json"

IFACE_PY = "verify_ude_interfaces.py"      # 本文件（扫描器自身）
ASSETS_PY = "verify_ude_assets.py"         # 内容级资产门禁（另一子代理新增）

MANNY_KEYS = ("MASTER_SEQ", "DATA_DIR", "RETARGETED_PATH", "SECTIONS_JSON")
GENERIC_KEYS = ("MASTER_SEQ", "DATA_DIR")

# 契约层必须导出的名字（新 5 个 + 原有 8 个）。用 hasattr 检测，缺一个即 FAIL。
REQUIRED_CONTRACT_EXPORTS = (
    "LEGACY_MANNY_PATHS", "LEGACY_GENERIC_PATHS", "BATCH_PATH_TEMPLATE",
    "SHARED_ANIM_ASSETS", "check_layout_registry",
    "derive_paths", "CONTENT_ROOT", "PROJECT_ROOT", "MV_SETUP",
    "game_to_disk", "levels_verdict", "AUDIT_REPORT_STEM", "BATCH_REPORT_STEM",
)

# 模式串动态拼接：扫描器自身不持有这两个连续字面量，避免自我误报。
_PATH_PREFIX = "/Game/UDE/"
_PATH_HEADS = (_PATH_PREFIX + "MV_", _PATH_PREFIX + "Data/")
_HEAD_DESC = "、".join(_PATH_HEADS)
_PLACEHOLDERS = ("<song>", "%s", "{song}", "{}")
# 路径片段终止符（不含 '/'，否则会把路径本身截断）
_PATH_TERMINATORS = frozenset(" \t\r\n\"'`,;:()[]{}*\\#")


def _tree(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as f:
        return ast.parse(f.read(), filename=name)


def _src(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as f:
        return f.read()


def _is_str_const(node):
    # Python 3.12 起 ast.Str 已从 ast 模块移除，只在 Constant.s 上还留有别名；
    # 直接用 getattr 拿类，避免对新版 Python 抛 AttributeError。
    legacy = getattr(ast, "Str", None)
    if legacy is not None and isinstance(node, legacy):
        return True
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _defined(tree):
    """模块顶层可被引用的名字：函数/类/赋值/导入。"""
    out = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out.add(t.id)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            out.add(n.target.id)
    return out


def _attr_refs(tree, prefix):
    """收集 <prefix>.<attr> 形式的引用名。"""
    out = set()
    for n in ast.walk(tree):
        if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id == prefix):
            out.add(n.attr)
    return out


def _tuple_const(tree, name):
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in n.targets):
            try:
                return ast.literal_eval(n.value)
            except Exception:
                return None
    return None


def _step_names(tree):
    """本模块所有 @step("...") 的字面量名。"""
    out = []
    for n in tree.body:
        if not isinstance(n, ast.FunctionDef):
            continue
        for dec in n.decorator_list:
            if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                    and dec.func.id == "step" and dec.args):
                try:
                    out.append(ast.literal_eval(dec.args[0]))
                except Exception:
                    pass
    return tuple(out)


def _func_args(tree, name):
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            a = n.args
            return ([x.arg for x in a.args] +
                    [x.arg for x in a.kwonlyargs] +
                    ([a.vararg.arg] if a.vararg else []) +
                    ([a.kwarg.arg] if a.kwarg else []))
    return None


def _docstring_lines(text, filename):
    """返回模块/函数/类 docstring 所占行号（文档不是路径字面量，不参与第 8 类扫描）。"""
    out = set()
    try:
        tree = ast.parse(text, filename=filename)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.FunctionDef,
                                 ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        body = getattr(node, "body", ())
        if not body or not isinstance(body[0], ast.Expr):
            continue
        expr = body[0]
        if not _is_str_const(expr.value):
            continue
        end = getattr(expr, "end_lineno", None) or expr.lineno
        out.update(range(expr.lineno, end + 1))
    return out


def _path_fragments(text, skip_lines=()):
    """逐行抽取 /Game/UDE/MV_ 与 /Game/UDE/Data/ 路径片段，返回 (行号, 片段)。"""
    skip = set(skip_lines)
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if lineno in skip:
            continue
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        for head in _PATH_HEADS:
            pos = 0
            while True:
                k = line.find(head, pos)
                if k < 0:
                    break
                j = k
                while j < len(line) and line[j] not in _PATH_TERMINATORS:
                    j += 1
                frag = line[k:j]
                if frag:
                    out.append((lineno, frag))
                pos = j if j > k else k + len(head)
    return out


class _ContractView(object):
    """让 state 能模拟「契约层导出被删 / 登记值被改」，而不触碰真实模块。"""

    def __init__(self, base, overrides=None, missing=()):
        object.__setattr__(self, "_base", base)
        object.__setattr__(self, "_overrides", dict(overrides or {}))
        object.__setattr__(self, "_missing", set(missing or ()))

    def __getattr__(self, name):
        if name in object.__getattribute__(self, "_missing"):
            raise AttributeError(name)
        ov = object.__getattribute__(self, "_overrides")
        if name in ov:
            return ov[name]
        base = object.__getattribute__(self, "_base")
        if base is None:
            raise AttributeError(name)
        return getattr(base, name)


def _contract(state):
    fake = state.get("contract")
    base = fake if fake is not None else CONTRACT
    return _ContractView(base,
                         overrides=state.get("contract_overrides"),
                         missing=state.get("contract_missing"))


def _cfg(rd, name):
    """用 json.load 读配置（state 注入的是伪 JSON 文本，走 StringIO）。"""
    try:
        with io.StringIO(rd(name)) as f:
            data = json.load(f)
    except Exception as exc:
        return None, ["配置 %s 不能 json.load；期望合法 UTF-8 JSON 对象；实测 %r"
                      % (name, exc)]
    if not isinstance(data, dict):
        return None, ["配置 %s 顶层不是对象；期望 dict；实测 %r"
                      % (name, type(data).__name__)]
    return data, []


def _sections_abs(c, rel):
    """workflow/s01_preprod/examples/<song>.json 相对 MV 解析；优先复用契约层同一函数。"""
    fn = getattr(c, "sections_abs_path", None)
    if callable(fn):
        try:
            return fn(rel)
        except Exception:
            pass
    return rel if os.path.isabs(rel) else os.path.join(MV_SETUP, rel)


def _compare_paths(c, cfg, cfgname, keys, regname, rd, problems,
                   strict_registry=True, legacy_data_dir=False):
    """配置逐键比对契约登记；problem 一律写清文件/键、期望值、实测值。

    c 是 _contract(state) 返回的契约视图（支持 selftest 注入缺失/漂移），
    不能用模块级 CONTRACT，否则负例自证失效。
    """
    reg = getattr(c, regname, None)
    if not isinstance(reg, dict):
        # 导出整体缺失由第 7 类前置的 hasattr 判 FAIL，这里不重复刷屏。
        return
    for key in keys:
        if key not in reg:
            if strict_registry:
                problems.append(
                    "契约层 %s 未登记键 %r；期望 %s 的 %s 有基准路径可比对；实测登记键=%s"
                    % (regname, key, cfgname, key, sorted(reg)))
            continue
        expected = reg[key]
        if key in cfg:
            actual = cfg[key]
            source = "%s.%s" % (cfgname, key)
        elif legacy_data_dir and key == "DATA_DIR":
            # generic_mv.json 历史上不含 DATA_DIR；该路径由 legacy 入口
            # generate_generic_mv.py 的 DATA_DIR 常量承担，仍须与契约登记一致。
            m = re.search(r'^\s*DATA_DIR\s*=\s*"([^"]+)"',
                          rd(GENERIC_ENTRY_PY), re.M)
            actual = m.group(1) if m else None
            source = "%s.DATA_DIR" % GENERIC_ENTRY_PY
            if actual is None:
                problems.append(
                    "%s 缺 DATA_DIR 且 %s 找不到 DATA_DIR 常量；期望 %r；实测 None"
                    % (cfgname, GENERIC_ENTRY_PY, expected))
                continue
        else:
            problems.append("%s 缺键 %s；期望 %r；实测键不存在（cfg.get=%r）"
                            % (cfgname, key, expected, cfg.get(key)))
            continue
        # 只在尾斜杠上归一，避免 '.../Data' 与 '.../Data/' 的伪漂移。
        if str(actual).rstrip("/") != str(expected).rstrip("/"):
            problems.append(
                "%s 路径漂移（来源 %s）；期望 CONTRACT.%s[%r]=%r；实测 %r"
                % (cfgname, source, regname, key, expected, actual))


def _check_config_contract(c, rd):
    """第 7 类：配置路径 <-> 契约登记一致性（真正读 JSON 真值）。"""
    problems = []

    for name in REQUIRED_CONTRACT_EXPORTS:
        if not hasattr(c, name):
            problems.append(
                "契约层 ude_batch_contract.py 缺导出 %s；"
                "期望 hasattr(CONTRACT, %r)=True（旧版契约层不得静默跳过）；实测 False"
                % (name, name))

    manny, errs = _cfg(rd, MANNY_CFG)
    problems += errs
    generic, errs = _cfg(rd, GENERIC_CFG)
    problems += errs
    batch, errs = _cfg(rd, BATCH_CFG)
    problems += errs
    if manny is None or generic is None or batch is None:
        return problems, []

    _compare_paths(c, manny, MANNY_CFG, MANNY_KEYS, "LEGACY_MANNY_PATHS",
                   rd, problems, strict_registry=True)
    _compare_paths(c, generic, GENERIC_CFG, GENERIC_KEYS, "LEGACY_GENERIC_PATHS",
                   rd, problems, strict_registry=False, legacy_data_dir=True)

    songs = batch.get("songs")
    if not isinstance(songs, list) or not songs:
        problems.append("batch_mv.json 键 songs 非法；期望非空 list[dict]；实测 %r"
                        % (songs,))
        songs = []
    batch_songs = []
    derive = getattr(c, "derive_paths", None)
    for idx, entry in enumerate(songs):
        if not isinstance(entry, dict):
            problems.append(
                "batch_mv.json songs[%d] 不是对象；期望 dict(song/music/sections/bpm)；实测 %r"
                % (idx, entry))
            continue
        song = entry.get("song")
        if not isinstance(song, str) or not song.strip():
            problems.append(
                "batch_mv.json songs[%d].song 非法；期望非空歌名字符串；实测 %r"
                % (idx, song))
            continue
        batch_songs.append(song)

        if not callable(derive):
            problems.append(
                "契约层 derive_paths 不可调用，无法核对 %r 的 SECTIONS_JSON；"
                "期望 callable(song)->dict；实测 %r" % (song, derive))
            sec_rel = None
        else:
            try:
                sec_rel = derive(song)["SECTIONS_JSON"]
            except Exception as exc:
                problems.append(
                    "CONTRACT.derive_paths(%r)['SECTIONS_JSON'] 取值失败；"
                    "期望可用 dict 键；实测 %r" % (song, exc))
                sec_rel = None
        if sec_rel:
            sec_abs = _sections_abs(c, sec_rel)
            if not os.path.isfile(sec_abs):
                problems.append(
                    "batch_mv.json songs[%d].song=%r 的 "
                    "CONTRACT.derive_paths(song)['SECTIONS_JSON']=%r 对应段落表不存在；"
                    "期望文件真实存在 %s；实测 os.path.isfile=False"
                    % (idx, song, sec_rel, sec_abs))
            declared = entry.get("sections")
            if declared is not None and declared != sec_rel:
                problems.append(
                    "batch_mv.json songs[%d].song=%r 键 sections 与 derive_paths 派生值不一致；"
                    "期望 %r；实测 %r" % (idx, song, sec_rel, declared))
        declared = entry.get("sections")
        if isinstance(declared, str) and declared and \
                not os.path.isfile(_sections_abs(c, declared)):
            problems.append(
                "batch_mv.json songs[%d].song=%r 键 sections=%r 指向的文件不存在；"
                "期望 %s 真实存在；实测 os.path.isfile=False"
                % (idx, song, declared, _sections_abs(c, declared)))
        music = entry.get("music")
        if not isinstance(music, str) or not music.startswith("/Game/") \
                or "<song>" in music:
            problems.append(
                "batch_mv.json songs[%d].song=%r 键 music 非法；"
                "期望 /Game/ 前缀且不含 <song> 残留占位；实测 %r"
                % (idx, song, music))

    fn = getattr(c, "check_layout_registry", None)
    if not callable(fn):
        problems.append(
            "契约层 check_layout_registry 不可调用；"
            "期望 callable(base_cfg, batch_songs)->list[str]；实测 %r" % (fn,))
    else:
        try:
            reg_problems = fn(manny, list(batch_songs))
        except TypeError:
            # 兼容契约层把 batch_songs 定义为「条目 list」的写法。
            try:
                reg_problems = fn(manny, list(songs))
            except Exception as exc:
                reg_problems = ["调用异常: %r" % (exc,)]
        except Exception as exc:
            reg_problems = ["调用异常: %r" % (exc,)]
        if not isinstance(reg_problems, (list, tuple)):
            problems.append(
                "CONTRACT.check_layout_registry 返回值不是 list[str]；"
                "期望 list[str]（空=通过）；实测 %r" % (reg_problems,))
        else:
            for p in reg_problems:
                problems.append(
                    "CONTRACT.check_layout_registry(%s, batch_mv.json songs): %s"
                    % (MANNY_CFG, p))
    return problems, batch_songs


def _check_path_templates(c, rd, state, batch_songs):
    """第 8 类：路径模板唯一性，防止再冒出第三套 /Game/UDE 模板。

    允许清单：ude_batch_contract.py（登记常量）、manny_mv.json、
    generic_mv.json、generate_generic_mv.py（legacy 入口）。
    其它文件里只有「契约已登记值的回显」被放行：build_manny_mv.py 的
    CONFIG 默认值正是 LEGACY_MANNY_PATHS['DATA_DIR'] 的回显，而
    cfg['DATA_DIR'] / DATA_DIR 只是 cfg 键名（不是路径字面量），
    docstring 与注释同样不是字面量，三者都不应误报。
    """
    problems = []
    whitelist = {CONTRACT_PY, MANNY_CFG, GENERIC_CFG, GENERIC_ENTRY_PY}
    registered = []
    for name in ("LEGACY_MANNY_PATHS", "LEGACY_GENERIC_PATHS",
                 "BATCH_PATH_TEMPLATE"):
        d = getattr(c, name, None)
        if isinstance(d, dict):
            registered += [v for v in d.values() if isinstance(v, str) and v]
    derive = getattr(c, "derive_paths", None)
    if callable(derive):
        for s in batch_songs:
            try:
                registered += [v for v in derive(s).values()
                               if isinstance(v, str) and v]
            except Exception:
                pass
    concrete = sorted({v for v in registered
                       if not any(ph in v for ph in _PLACEHOLDERS)},
                      key=len, reverse=True)

    names = set()
    try:
        for fn in os.listdir(HERE):
            if fn.endswith(".py") or fn.endswith(".json"):
                names.add(fn)
    except OSError as exc:
        problems.append("第8类检查无法列出 %s；期望可列目录；实测 %r"
                        % (HERE, exc))
    for fn in (MANNY_CFG, GENERIC_CFG, BATCH_CFG, CONTRACT_PY, SINGLE_PY,
               BATCH_PY, VERIFIER_PY, GENERIC_ENTRY_PY):
        names.add(fn)
    for fn in state:
        if fn.endswith(".py") or fn.endswith(".json"):
            names.add(fn)
    names.discard(IFACE_PY)   # 扫描器自身持有模式串，跳过自身

    for fn in sorted(names):
        if fn in whitelist:
            continue
        if fn not in state and not os.path.isfile(os.path.join(HERE, fn)):
            continue
        try:
            text = rd(fn)
        except Exception as exc:
            problems.append("第8类检查无法读取 %s；期望可读文本；实测 %r"
                            % (fn, exc))
            continue
        skip = _docstring_lines(text, fn) if fn.endswith(".py") else frozenset()
        for lineno, frag in _path_fragments(text, skip):
            # 合法形态有三种：
            #  1) 完整登记值；2) 以登记值开头的资产子路径；
            #  3) 登记值的「目录级前缀」——验收器用它做两代分类标记
            #     （如 /Game/UDE/MV_Generic 是 /Game/UDE/MV_Generic/MV_UDE_Generic
            #     的前缀）。要求至少 4 段，避免 /Game/UDE 这种过短前缀放行
            #     任何第三套模板。
            is_prefix = (frag.count("/") >= 3
                         and any(v.startswith(frag + "/") for v in concrete))
            registered_form = (frag in concrete
                               or any(frag.startswith(v) for v in concrete)
                               or is_prefix)
            why = None
            if any(ph in frag for ph in _PLACEHOLDERS):
                why = "含占位符的第三套路径模板"
            elif not registered_form:
                why = "未登记的 /Game/UDE 路径字面量"
            if why:
                problems.append(
                    "%s:%d 出现%s %r；期望 %s 字面量只出现在 %s 或为契约登记值的回显；实测 %r"
                    % (fn, lineno, why, frag, _HEAD_DESC,
                       "/".join(sorted(whitelist)), frag))
    return problems


def _check_gate_wiring(rd):
    """第 9 类：门禁自身被 run_batch_mv.ps1 接线（-SimpleMatch 风格子串判断）。"""
    problems = []
    ps1 = rd(PS1)
    for gate in (IFACE_PY, ASSETS_PY):
        if gate not in ps1:
            problems.append(
                "run_batch_mv.ps1 缺门禁调用 %s；期望启动 UE 前明文调用该脚本"
                "（-SimpleMatch 子串）；实测文本中找不到该子串"
                "（门禁没启用会制造虚假信心）" % gate)
    ue = ps1.find("Start-Process")
    if ue >= 0:
        for gate in (IFACE_PY, ASSETS_PY):
            pos = ps1.find(gate)
            if pos >= 0 and pos > ue:
                problems.append(
                    "run_batch_mv.ps1 的 %s 首次出现位置在 Start-Process 之后；"
                    "期望在启动 UE 之前调用；实测首次偏移 %d > Start-Process 偏移 %d"
                    % (gate, pos, ue))
    return problems


def collect_problems(state=None):
    """返回 problems（空 = 通过）。state 可注入伪造源码/JSON/PS1 文本与伪契约。"""
    state = state or {}

    def rd(name):
        # 不写成 state.get(name, _src(name))：dict.get 的默认参数会先求值，
        # 注入伪文本时仍去读磁盘，且对不存在的文件会抛异常。
        if name in state:
            return state[name]
        return _src(name)

    def tr(name):
        return ast.parse(rd(name), filename=name)

    problems = []
    try:
        tc, ts, tb, tv = (tr(CONTRACT_PY), tr(SINGLE_PY),
                          tr(BATCH_PY), tr(VERIFIER_PY))
        ps1 = rd(PS1)
    except Exception as exc:
        return ["源码不可解析: %r" % exc]

    c = _contract(state)
    if IMPORT_ERROR and "contract" not in state:
        problems.append(
            "契约层 ude_batch_contract.py 导入失败；期望可 import 的单一事实源；实测 %r"
            % (IMPORT_ERROR,))

    # 1. CONTRACT.* 引用必须全部存在于契约层
    cdef = _defined(tc)
    for name, tree in ((SINGLE_PY, ts), (BATCH_PY, tb), (VERIFIER_PY, tv)):
        missing = sorted(_attr_refs(tree, "CONTRACT") - cdef)
        if missing:
            problems.append("%s 引用了契约层不存在的 CONTRACT.*: %s" %
                            (name, ", ".join(missing)))

    # 2. SINGLE.* 引用必须全部存在于单曲模块
    sdef = _defined(ts)
    missing = sorted(_attr_refs(tb, "SINGLE") - sdef)
    if missing:
        problems.append("批量器引用了单曲模块不存在的 SINGLE.*: %s" %
                        ", ".join(missing))

    # 3. 批量器对 SINGLE.main 的调用参数必须都在签名里
    args = _func_args(ts, "main")
    if not args or not set(("cfg", "cfg_file", "tag", "run_id", "run_start")) <= set(args):
        problems.append("SINGLE.main 签名缺批量器必需参数: %r" % args)
    for n in ast.walk(tb):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and isinstance(n.func.value, ast.Name)
                and n.func.value.id == "SINGLE" and n.func.attr == "main"):
            kw = {k.arg for k in n.keywords}
            if kw - set(args or []):
                problems.append("SINGLE.main 调用传入签名外参数: %s" %
                                sorted(kw - set(args or [])))

    # 4. @step 步骤集合（含跨模块 setup_lighting）必须与 STEP_NAMES 一致
    declared = set(_tuple_const(ts, "STEP_NAMES") or ())
    actual = set(_step_names(ts))
    # build_master 内部调用 mv_pipeline_ue.setup_lighting，它也是 @step
    if "setup_lighting" in rd(SINGLE_PY):
        actual.add("setup lighting & post process")
    if not declared:
        problems.append("单曲模块缺 STEP_NAMES 常量")
    elif declared != actual:
        problems.append("STEP_NAMES 与 @step 集合不一致: 多=%s 少=%s" %
                        (sorted(declared - actual), sorted(actual - declared)))

    # 5. 报告名：启动器过滤名必须等于契约常量 / derive_paths 的 TAG 模板
    c = (_tuple_const(tc, "AUDIT_REPORT_STEM"),
         _tuple_const(tc, "BATCH_REPORT_STEM"))
    for stem in c:
        # 契约常量本身已含 _result 后缀，直接拼 .json（不要再拼一次 _result）
        if not stem or ("%s.json" % stem) not in ps1:
            problems.append("启动器未按契约报告名过滤: %r" % (stem,))
    if "UDE_MV_" not in ps1 or "_result.json" not in ps1:
        problems.append("启动器缺按歌名派生的单曲报告名过滤")
    if "setup lighting & post process" not in rd(CONTRACT_PY) and \
            "setup lighting & post process" not in rd(SINGLE_PY):
        problems.append("跨模块 @step 未登记")

    # 6. 三个 Python 模块都必须有 __main__ 保护（可 import 复用）
    for name, tree in ((SINGLE_PY, ts), (BATCH_PY, tb), (VERIFIER_PY, tv)):
        guarded = any(isinstance(n, ast.If) and
                      isinstance(n.test, ast.Compare) and
                      isinstance(n.test.left, ast.Name) and
                      n.test.left.id == "__name__" for n in tree.body)
        if not guarded:
            problems.append("%s 缺 if __name__ == '__main__' 保护" % name)

    # 7. 配置路径 <-> 契约登记一致性（json.load 真值）
    p7, batch_songs = _check_config_contract(_contract(state), rd)
    problems += p7
    # 8. 路径模板唯一性
    problems += _check_path_templates(_contract(state), rd, state, batch_songs)
    # 9. 门禁自身被接线
    problems += _check_gate_wiring(rd)
    return problems


def selftest():
    """把内存中的契约/配置/启动器改坏，断言自检器必须拒绝。"""
    neg = []

    def neg_src(name, mutate, label):
        src = _src(name)
        changed = mutate(src)
        neg.append(({name: changed}, label, changed != src))

    def neg_state(state, label):
        neg.append((dict(state), label, True))

    # ---- 原有 5 个负例（连同 POS 基线共 6 项，全部保留） ----
    neg_src(CONTRACT_PY,
            lambda s: s.replace("def derive_paths(song):",
                                "def _renamed_paths(song):"),
            "契约层删掉 derive_paths")
    neg_src(SINGLE_PY,
            lambda s: s.replace("def main(cfg=None, cfg_file=None,",
                                "def main(cfg=None,"),
            "单曲 main 去掉 cfg_file 参数")
    neg_src(SINGLE_PY,
            lambda s: s.replace('"setup lighting & post process",\n', ""),
            "STEP_NAMES 漏登记跨模块 @step")
    neg_src(BATCH_PY,
            lambda s: s.replace("SINGLE.main(\n", "SINGLE.no_such_api(\n"),
            "批量器调用不存在的 SINGLE API")
    neg_src(PS1,
            lambda s: s.replace("ContentAudit_result.json", "WrongName.json"),
            "启动器报告名漂移")

    # ---- 新增负例 1~5（本轮 5 类 P0） ----
    neg_src(MANNY_CFG,
            lambda s: s.replace(
                '"MASTER_SEQ": "/Game/UDE/MV_Manny/MV_UDE_Manny"',
                '"MASTER_SEQ": "/Game/UDE/MV_Manny/MV_UDE_Manny_Drift"'),
            "manny_mv.json 的 MASTER_SEQ 漂移")
    neg_src(GENERIC_CFG,
            lambda s: s.replace(
                '"MASTER_SEQ": "/Game/UDE/MV_Generic/MV_UDE_Generic"',
                '"MASTER_SEQ": "/Game/UDE/MV_Generic/MV_UDE_Generic_Drift"'),
            "generic_mv.json 路径漂移")
    neg_src(BATCH_CFG,
            lambda s: s.replace(
                '"songs": [',
                '"songs": [\n    {"song": "__缺段落表__", '
                '"music": "/Game/MV/Music/__缺段落表__音频", '
                '"sections": "workflow/s01_preprod/examples/__缺段落表__.json", "bpm": null},'),
            "batch_mv.json 新增一首缺 sections 文件的歌")
    neg_state({"contract_missing": ["LEGACY_MANNY_PATHS"]},
              "契约常量 LEGACY_MANNY_PATHS 被删（注入 state）")
    neg_src(PS1,
            lambda s: s.replace("verify_ude_assets.py", "no_asset_gate.py"),
            "run_batch_mv.ps1 去掉门禁调用")

    # ---- 新增负例 6~8（加厚：music 占位 / 第三套模板 / 接口门禁被摘） ----
    neg_src(BATCH_CFG,
            lambda s: s.replace(
                '"music": "/Game/MV/Music/最初的翅膀音频"',
                '"music": "<song>/MV/Music/最初的翅膀音频"'),
            "batch_mv.json 的 music 残留 <song> 占位")
    neg_src(BATCH_PY,
            lambda s: s + '\n\nTHIRD_PATH_TEMPLATE = "/Game/UDE/MV_<song>/MV_UDE_<song>"\n',
            "冒出第三套 /Game/UDE/MV_ 路径模板")
    neg_src(PS1,
            lambda s: s.replace("verify_ude_interfaces.py", "no_iface_gate.py"),
            "run_batch_mv.ps1 去掉接口门禁调用")

    total = len(neg) + 1
    ok = 0
    base = collect_problems()
    if not base:
        ok += 1
        print("  POS 01 完整基线 -> PASS")
    else:
        print("  POS 01 完整基线 -> FAILED: %s" % base[:2])
    for i, (state, label, injected) in enumerate(neg, 2):
        if not injected:
            print("  NEG %02d %s -> INJECT FAILED (替换未命中)" % (i, label))
            continue
        probs = collect_problems(state)
        if probs:
            ok += 1
            print("  NEG %02d %-46s -> REJECTED" % (i, label))
        else:
            print("  NEG %02d %-46s -> NOT REJECTED" % (i, label))
    print("SELFTEST=%d/%d" % (ok, total))
    print("VERDICT=%s" % ("PASS" if ok == total else "FAIL"))
    return 0 if ok == total else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="UDE 跨文件接口契约自检（9 类）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    problems = collect_problems()
    for p in problems:
        print("  - %s" % p)
    print("INTERFACES=%d problems" % len(problems))
    print("VERDICT=%s" % ("FAIL" if problems else "PASS"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
