# -*- coding: utf-8 -*-
"""音乐 MV 全流程校验器（系统 Python 直接运行，不依赖 unreal）。

按 AGENTS.md 的管线流程分 10 节（0..9）检查"代码 / 配置 / 磁盘产物 / UE 资产"：
  0 全局   : 语法、旧日志路径、脚本文档 -script= 命令路径、帧率一致性
  1 素材层 : PMX/VMD 源、FBX 导出目录、ue_import_manifest.json、导入脚本
  2 动画层 : GASP 源动画、两级重定向产物、RTG/IKRig、骨架资产
  3 时序层 : sections.json、段落连续性、整曲帧数
  4 编排层 : Master + 7 个 SEC_* 子序列资产、非空验收报告
  5 组装层 : 双管线 CONFIG 引用的全部资产（从 mv_pipeline.py 读取，不硬编码）
  6 渲染层 : render_config、CVars 文件、外部 ffmpeg、序列/地图
  7 场景层 : mv_paths.SCENES 分阶段 .umap + stages 每步场景角色
   8 阶段契约 : stages/ 注册表 12 阶段 / alias / 已归位路径
   9 标准配置契约 : contract/standards/ 配置加载 / 格式校验 / 源码比对 / 篡改拒绝

结果写 Saved/MV/Log/<YYYYMMDD>/MVPipe_Verify_result.txt，
[FAIL] 决定退出码；[WARN] 默认也阻断（无法确认一律 FAIL，只有显式
`MV_VERIFY_ALLOW_WARN=1` 才放行并在报告里标注）。

用法: python Scripts/MV/verify_mv_pipeline.py
"""
import ast
import glob
import io
import json
import os
import re
import time

import mv_paths

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
CONTENT = os.path.join(PROJECT, "Content")
ASSETS = os.path.join(PROJECT, "MV")
LOGROOT = os.path.join(HERE, "..", "..", "Saved", "MV", "Log")
OUTDIR = os.path.join(LOGROOT, time.strftime("%Y%m%d"), "qa")
OUT = os.path.join(OUTDIR, "MVPipe_Verify_result.txt")


def render_bat_path():
    """脚本已收口到 Scripts/MV/；canonical 路径优先，旧根目录路径仅作兼容。"""
    canonical = os.path.join(HERE, "render_mv.bat")
    legacy = os.path.join(HERE, "..", "render_mv.bat")
    return canonical if os.path.isfile(canonical) else legacy


L = []
FAILS = []
WARNS = []


def p(s=""):
    L.append(str(s))


def chk(ok, stage, label, detail="", warn_only=False):
    tag = "OK  " if ok else ("WARN" if warn_only else "FAIL")
    if not ok:
        (WARNS if warn_only else FAILS).append("%s/%s" % (stage, label))
    p("[%s] %-9s %-42s %s" % (tag, stage, label, detail))


def text(path):
    try:
        with io.open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def rel(path):
    return os.path.relpath(path, PROJECT).replace("\\", "/")


def uasset(game_path, ext=".uasset"):
    """把 /Game/X 映射到磁盘 Content/X.uasset（自动去掉对象名后缀）。"""
    if not game_path:
        return None
    g = game_path.split(".")[0]
    if not g.startswith("/Game/"):
        return None
    return os.path.join(CONTENT, g[len("/Game/"):].replace("/", os.sep) + ext)


def asset_exists(game_path, ext=".uasset"):
    pth = uasset(game_path, ext)
    return bool(pth) and os.path.isfile(pth)


def dir_assets(game_path):
    pth = uasset(game_path, "")
    if not pth or not os.path.isdir(pth):
        return 0
    return sum(1 for _, _, fs in os.walk(pth) for f in fs if f.endswith(".uasset"))


def section(tag, title):
    p()
    p("=" * 78)
    p("阶段 %s  %s" % (tag, title))
    p("=" * 78)


def configs_from(path, names):
    """从调度器源码里 literal_eval 出 CONFIG_* 字典，保证校验的是真实配置。"""
    out = {}
    try:
        tree = ast.parse(text(path), path)
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id in names:
                        out[t.id] = ast.literal_eval(node.value)
    except Exception as e:
        p("      读取配置失败: %r" % e)
    return out


py_files = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", ".codebuddy", "vendor")]
    for f in files:
        if f.endswith(".py"):
            py_files.append(os.path.join(root, f))

CONFIGS = configs_from(os.path.join(HERE, "mv_pipeline.py"), ("CONFIG_MMD", "CONFIG_UE"))
CM = CONFIGS.get("CONFIG_MMD", {})
CU = CONFIGS.get("CONFIG_UE", {})

# ---------------------------------------------------------------- 0 全局
section("0", "全局一致性")
syntax_bad = []
for f in py_files:
    try:
        ast.parse(text(f), f)
    except SyntaxError as e:
        syntax_bad.append("%s:%s" % (rel(f), e.lineno))
chk(not syntax_bad, "0-global", "全部 Python 语法", "%d 个文件, 错误=%s" % (len(py_files), syntax_bad or 0))
chk(bool(CM) and bool(CU), "0-global", "双管线 CONFIG 可解析",
    "CONFIG_MMD=%d 键, CONFIG_UE=%d 键" % (len(CM), len(CU)))

# 动态拼装标记，避免校验器自身源码命中
marker_a = "Tools" + "/MV/" + "log/"
marker_b = "Tools" + "\\MV\\" + "log\\"
old_path_hits = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = [d for d in dirs if d not in ("__pycache__", "log", "vendor")]
    for f in files:
        if f.endswith((".py", ".ps1", ".bat")):
            fp = os.path.join(root, f)
            t = text(fp)
            if marker_a in t or marker_b in t:
                old_path_hits.append(rel(fp))
chk(not old_path_hits, "0-global", "无旧日志路径硬编码", str(old_path_hits or 0))

# 脚本文档里的 -script= 路径必须真实存在（复制命令即可跑）
script_docs = {}
for f in py_files:
    for m in re.finditer(r'-script="([^"]+\.py)"', text(f)):
        script_docs.setdefault(rel(f), []).append(m.group(1))
bad_doc_scripts = []
for owner, paths in script_docs.items():
    for sp in paths:
        # 文档已去绝对路径化，只保留 <PROJECT>/<工程> 占位与相对路径
        sp_abs = sp
        sp_abs = sp_abs.replace("<PROJECT>", PROJECT).replace("<工程>", PROJECT)
        if not os.path.isabs(sp_abs):
            sp_abs = os.path.join(PROJECT, sp_abs)
        if not os.path.isfile(os.path.normpath(sp_abs)):
            bad_doc_scripts.append("%s -> %s" % (owner, sp))
chk(not bad_doc_scripts, "0-global", "文档 -script= 路径可解析", str(bad_doc_scripts or 0))

# 帧率：全局 30fps
sj_path = os.path.join(HERE, "workflow", "s01_preprod", "examples", "sections.json")
fps_sources = {}
try:
    fps_sources["sections.json"] = json.load(io.open(sj_path, encoding="utf-8")).get("fps")
except Exception as e:
    fps_sources["sections.json"] = "ERR:%s" % e
rc = text(os.path.join(HERE, "workflow", "s11_render", "render_config.py"))
m = re.search(r"^FRAME_RATE_NUM\s*=\s*(\d+)", rc, re.M)
fps_sources["render_config"] = int(m.group(1)) if m else None
fps_sources["CONFIG_MMD"] = CM.get("FPS")
fps_sources["CONFIG_UE"] = CU.get("FPS")
m = re.search(r"set\s+FPS=(\d+)", text(render_bat_path()), re.I)
fps_sources["render_mv.bat"] = int(m.group(1)) if m else None
# 素材清单也在帧率链里：FBX 按 24fps 导出却按 30fps 编排会让成片变速。
# 旧版帧率字典只查 sections.json / render_config / CONFIG / bat，漏掉 manifest；
# 扫描范围对齐 blender_workflow 的 find_manifests，覆盖 BlenderMV 路线。
manifest_globs = [
    os.path.join(ASSETS, "pro", "lib", "char", "mmd", "pmx", "*-fbx", "ue_import_manifest.json"),
    os.path.join(ASSETS, "pro", "**", "ue_import_manifest.json"),
]
for pattern in manifest_globs:
    for mf in sorted(glob.glob(pattern, recursive=True)):
        label = "manifest/%s" % os.path.basename(os.path.dirname(mf))
        try:
            fps_sources[label] = json.load(io.open(mf, encoding="utf-8")).get("fps")
        except Exception as e:
            fps_sources[label] = "ERR:%s" % e
fps_bad = {k: v for k, v in fps_sources.items() if v != 30 and v != 30.0}
chk(not fps_bad, "0-global", "帧率全链路 = 30", "%s 不一致=%s" % (fps_sources, fps_bad or 0))

# ---------------------------------------------------------------- 1 素材层
section("1", "素材层 PMX/VMD -> FBX -> UE")
# Blender 制作工程存在性: 2026-11 起统一加 mv_ 前缀(mv_*.blend)，
# 旧 Assets/mmd.blend / BlenderMV/mmd.blend 作回退候选，任一存在即 PASS。
import glob as _glob
blend_candidates = [os.path.join(ASSETS, "pro", "mv_最初的声音_SourMiku.blend"),
                    os.path.join(ASSETS, "pro", "lib", "char", "mmd.blend"),
                    os.path.join(ASSETS, "mmd.blend")]
for pth in [os.path.join(HERE, "workflow", "s02_model", "adapters", "mmd", "import_mmd_fbx.py"),
            os.path.join(HERE, "workflow", "s02_model", "adapters", "mmd", "export_mmd_from_blender.py")]:
    chk(os.path.exists(pth), "1-assets", os.path.basename(pth), rel(pth))
chk(any(os.path.exists(p) for p in blend_candidates)
    or bool(_glob.glob(os.path.join(ASSETS, "pro", "**", "mv_*.blend"), recursive=True)),
    "1-assets", "Blender 制作工程 blend",
    next((rel(p) for p in blend_candidates if os.path.exists(p)),
         "mv_*.blend glob"))

vmd_root = os.path.join(ASSETS, "pro", "lib", "char", "mmd", "vmd")
vmd_count = sum(1 for _, _, fs in os.walk(vmd_root) for f in fs if f.lower().endswith(".vmd"))
chk(vmd_count > 0, "1-assets", "VMD 源文件", "%d 个" % vmd_count)

manifests = []
for mf in sorted(glob.glob(os.path.join(
        ASSETS, "pro", "lib", "char", "mmd", "**", "ue_import_manifest.json"),
        recursive=True)):
    manifests.append(rel(mf))
chk(bool(manifests), "1-assets", "存在可用 ue_import_manifest.json", str(manifests))

imp = text(os.path.join(HERE, "workflow", "s02_model", "adapters", "mmd", "import_mmd_fbx.py"))
m = re.search(r'get\("MMD_FBX_MODEL",\s*"([^"]+)"\)', imp)
default_model = m.group(1) if m else None
if default_model:
    ok = any((default_model + "/ue_import_manifest.json") in x for x in manifests)
    chk(ok, "1-assets", "导入脚本默认模型可解析", "default=%s" % default_model)
else:
    chk("_resolve_model" in imp or "_detect_model" in imp or "glob" in imp,
        "1-assets", "导入脚本自动探测模型", "未硬编码失效默认目录")

# ---------------------------------------------------------------- 2 动画层
section("2", "动画层 GASP -> 标准骨架 -> 模型骨架")
for script in ("workflow/s04_anim/retarget/retarget_gasp_to_standard.py", "workflow/s04_anim/retarget/retarget_to_fbx_model.py",
               "workflow/s04_anim/verify_gasp_retarget.py"):
    chk(os.path.isfile(os.path.join(HERE, script)), "2-anim", script)
for label, game, minimum in [
    ("GASP 源动画", "/Game/Animations/GASP/Animations", 1),
    ("一级重定向产物", "/Game/Characters/Motions/Retargeted_GASP", 1),
    ("FBX 模型层产物", "/Game/Characters/Motions/Retargeted_GASP_To_FBX", 1),
    ("Fritia 模型层产物", "/Game/Characters/Motions/Retargeted_GASP_To_Fritia", 1),
]:
    n = dir_assets(game)
    chk(n >= minimum, "2-anim", label, "%d 个" % n)
chk(asset_exists("/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"),
    "2-anim", "RTG_Manny_To_MMD_Standard")
chk(asset_exists(CM.get("CHAR_MESH")), "2-anim", "CONFIG_MMD 模型资产", str(CM.get("CHAR_MESH")))
chk(asset_exists(CM.get("DANCE_ANIM")), "2-anim", "CONFIG_MMD 舞蹈动画", str(CM.get("DANCE_ANIM")))

# ---------------------------------------------------------------- 3 时序层
section("3", "时序层 Suno -> sections.json -> 帧表")
chk(os.path.isfile(sj_path), "3-timing", "sections.json", rel(sj_path))
try:
    from contract.sections import load as _cs_load, validate as _cs_validate, KNOWN_CAMS
    sj = _cs_load(sj_path)
    errs = _cs_validate(sj)
    chk(not errs, "3-timing", "contract.sections.validate", "; ".join(errs[:3]) or "%d 条全过" % 0)
    secs = sj["sections"]
    fps = int(sj["fps"])
    total = int(round(float(secs[-1]["end"]) * fps))
    chk(fps == 30, "3-timing", "fps == 30 (工程统一)", "%d" % fps)
    chk(all(s.get("cam") in KNOWN_CAMS for s in secs),
        "3-timing", "每段机位 ∈ KNOWN_CAMS")
except Exception as e:
    chk(False, "3-timing", "sections.json 可解析", repr(e))

# ---------------------------------------------------------------- 4 编排层
section("4", "编排层 Master + SEC_* 子序列")
sec_dir = os.path.join(CONTENT, "MV", "Sequences", "彩虹节拍", "Sections")
chk(os.path.isdir(sec_dir), "4-layout", "Sections 目录", rel(sec_dir))
sec_uassets = sorted(f for f in os.listdir(sec_dir) if f.endswith(".uasset")) if os.path.isdir(sec_dir) else []
# SEC 资产按 sections.json 段落逐个核对（数量随段落表变化, 不写死）
try:
    sj_secs = sj.get("sections", [])
except Exception:
    sj_secs = []
sec_on_disk = {f[:-len(".uasset")] for f in sec_uassets if f.startswith("SEC_")}
missing_secs = [s["id"] for s in sj_secs if ("SEC_%s" % s["id"]) not in sec_on_disk]
chk(not missing_secs, "4-layout", "SEC_* 资产与 sections.json 对齐",
    "缺少 %s" % missing_secs if missing_secs else "%d/%d 个齐备" % (len(sj_secs), len(sj_secs)))
extras = sorted(sec_on_disk - {"SEC_%s" % s["id"] for s in sj_secs})
p("      [INFO] Sections 目录额外 SEC 资产 %d 个（历史遗留, 需人工清理）: %s"
  % (len(extras), ", ".join(extras[:8]) + ("..." if len(extras) > 8 else "")))
chk(any(f.startswith("MV_Master_") for f in sec_uassets),
    "4-layout", "Sections 下 Master 资产", str([f for f in sec_uassets if f.startswith("MV_Master_")]))
# 验收报告由 UE 真实跑 verify_sections_not_empty.py 落盘；只认内容 TOTAL=PASS。
# 不再只查"当天"目录：跨天跑门禁时昨天那份报告仍然是对磁盘资产的真实验收，
# 否则每天零点必然误报 WARN。取全历史里 mtime 最新的一份，并在报告里标出日期。
vf = (glob.glob(os.path.join(LOGROOT, "*", "qa", "_verify_sections_not_empty_*.txt"))
      + glob.glob(os.path.join(LOGROOT, "*", "_verify_sections_not_empty_*.txt")))
if vf:
    latest = max(vf, key=os.path.getmtime)
    day = os.path.basename(os.path.dirname(latest))
    chk("TOTAL=PASS" in text(latest), "4-layout", "子序列非空验收",
        "%s/%s" % (day, os.path.basename(latest)))
else:
    chk(False, "4-layout", "子序列非空验收", "未找到验收报告", warn_only=True)

# ---------------------------------------------------------------- 5 组装层
section("5", "组装层 双管线 CONFIG 引用资产")
for label, game, ext in [
    ("MMD/UE 共用舞台地图", mv_paths.scene("stage"), ".umap"),
    ("MMD 音乐", CM.get("MUSIC"), ".uasset"),
    ("VMD 相机子序列", CM.get("CAM_SEQ"), ".uasset"),
    ("MMD 管线 Master", "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia", ".uasset"),
    ("Sections 管线 Master", "/Game/MV/Sequences/彩虹节拍/Sections/MV_Master_lanruo", ".uasset"),
    ("UE 模型", CU.get("CHAR_MESH"), ".uasset"),
    ("UE Master", CU.get("MASTER_SEQ"), ".uasset"),
    ("LanRuo 模型", "/Game/Characters/NPR/LanRuo/lanruo_Apose", ".uasset"),
    ("VMD 舞蹈动画", "/Game/Characters/NPR/VMD/侠客行-all_bone_anim", ".uasset"),
]:
    chk(asset_exists(game, ext), "5-assemble", label, str(game))
for a in (CU.get("DANCE_ANIMS") or []):
    chk(asset_exists(a), "5-assemble", "UE 内置动作 " + a.rsplit("/", 1)[-1], a)

# ---------------------------------------------------------------- 6 渲染层
section("6", "渲染层 MRQ / CVars / ffmpeg")
for label, path in [
    ("render_mv.py", os.path.join(HERE, "render_mv.py")),
    ("render_config.py", os.path.join(HERE, "workflow", "s11_render", "render_config.py")),
    ("render_mv.bat", render_bat_path()),
    ("最高画质 CVars", os.path.join(PROJECT, "Config", "RenderMvHighQuality.txt")),
    ("外部 ffmpeg", os.path.join(PROJECT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")),
]:
    chk(os.path.isfile(path), "6-render", label, rel(path))
# SEQUENCER_PATH 是运行时表达式（SONG_MASTER.get(...)), 用 import 真实解析而非正则
_rc_mod = None
try:
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("render_config_chk", os.path.join(HERE, "workflow", "s11_render", "render_config.py"))
    _rc_mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_rc_mod)
    render_seq = _rc_mod.SEQUENCER_PATH
except Exception as e:
    render_seq = None
    p("      [INFO] render_config 解析失败: %r" % (e,))
chk(bool(render_seq) and asset_exists(render_seq), "6-render", "渲染序列资产存在", str(render_seq))
render_presets = os.path.join(CONTENT, "MV", "RenderPresets")
p("      [INFO] RenderPresets: %s" % ("已创建" if os.path.isdir(render_presets)
                                     else "AGENTS.md 约定目录，当前流程未使用（MRQ 配置在代码中构建）"))
render_map = getattr(_rc_mod, "MAP_PATH", None)
chk(bool(render_map) and os.path.isfile(uasset(render_map, ".umap")),
    "6-render", "渲染地图资产存在", str(render_map))
_stage_map_choices = {mv_paths.scene_object(role) for role in mv_paths.SCENES}
_stage_map_choices.add(mv_paths.stage_object_for(os.environ.get("MV_SONG_ID") or None))
chk(render_map in _stage_map_choices,
    "6-render", "渲染地图取自场景注册表或歌曲配置", str(render_map))
chk("FRAME_RATE = unreal.FrameRate(FRAME_RATE_NUM, FRAME_RATE_DEN)" in text(os.path.join(HERE, "ue", "render_mv.py")),
    "6-render", "渲染帧率取自单一配置")
chk(str(CM.get("MV_NAME")) in str(render_seq or ""), "6-render", "渲染序列指向当前 MV",
    str(render_seq), warn_only=True)

# ---------------------------------------------------------------- 7 场景契约
section("7", "场景契约 分阶段 .umap + stages 每步场景")
for role in sorted(mv_paths.SCENES):
    disk = mv_paths.scene_disk(role)
    chk(os.path.isfile(disk), "7-scenes", "场景 %s" % role, rel(disk))
_common = text(os.path.join(HERE, "workflow", "_runner", "core.py"))
m = re.search(r'^DEFAULT_SCENE\s*=\s*"([^"]+)"', _common, re.M)
default_scene = m.group(1) if m else None
step_files = sorted(glob.glob(os.path.join(HERE, "workflow", "*", "steps.py")))
step_files.append(os.path.join(HERE, "pipelines", "steps.py"))
decls = []
try:
    for steps_file in step_files:
        tree = ast.parse(text(steps_file), steps_file)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name)
                        and dec.func.id == "step"):
                    continue
                sid = ast.literal_eval(dec.args[0]) if dec.args else "?"
                kw = {k.arg: k.value for k in dec.keywords if k.arg}
                role = ast.literal_eval(kw["scene"]) if "scene" in kw else default_scene
                decls.append((sid, role))
except Exception as e:
    chk(False, "7-scenes", "ue_stage 场景声明可解析", repr(e))
bad = [sid for sid, role in decls
       if role is not None and role not in mv_paths.SCENES]
chk(bool(decls) and not bad, "7-scenes", "ue_stage 每步场景角色可解析",
    "%d 步, 未解析=%s" % (len(decls), bad or 0))
p("      [INFO] 不加载关卡的序列步骤: %s"
  % (sorted(sid for sid, role in decls if role is None) or "-"))

# 最近一天的报告状态（历史状态只提示）
# 当天目录没有 *_result.txt（排除 MVPipe_Verify*）时，按目录名 YYYYMMDD 逐日回退
# （最多 7 天），取最近一个有报告的日期目录；找不到则按 0 份处理。
hist_dir = OUTDIR
hist_reports = None
if os.path.isdir(OUTDIR):
    _day_files = [f for f in os.listdir(OUTDIR)
                  if f.endswith("_result.txt") and not f.startswith("MVPipe_Verify")]
else:
    _day_files = []
if _day_files:
    hist_reports = _day_files
else:
    try:
        _today = time.strptime(os.path.basename(OUTDIR), "%Y%m%d")
    except ValueError:
        _today = None
    if _today is not None:
        _t = time.mktime((_today.tm_year, _today.tm_mon, _today.tm_mday, 0, 0, 0, 0, 0, -1))
        for _i in range(1, 8):
            _d = time.strftime("%Y%m%d", time.localtime(_t - _i * 86400))
            _dir = os.path.join(LOGROOT, _d)
            if os.path.isdir(_dir) and [f for f in os.listdir(_dir)
                                        if f.endswith("_result.txt") and not f.startswith("MVPipe_Verify")]:
                hist_dir = _dir
                hist_reports = [f for f in os.listdir(_dir)
                                if f.endswith("_result.txt") and not f.startswith("MVPipe_Verify")]
                break
if hist_dir != OUTDIR:
    p("      历史报告状态取自 %s" % rel(hist_dir))
reports = []
if hist_reports:
    for f in sorted(hist_reports):
        # 只看最后一行会漏掉 TOTAL=FAIL / FAIL=N（结论常在倒数几行），
        # 也无法识别「TOTAL=PASS 但 FAIL>0」的旧口径报告。
        tail = "\n".join((text(os.path.join(hist_dir, f)).splitlines() or [])[-8:])
        reports.append((f, tail))
partial = [(f, t) for f, t in reports
           if ("PARTIAL" in t or "ERR" in t or "NO_STEPS" in t
               or "TOTAL=FAIL" in t or re.search(r"FAIL=([1-9]\d*)", t))]
p("      最近报告 %d 份, 含 PARTIAL/ERR/FAIL %d 份" % (len(reports), len(partial)))
for f, t in partial:
    WARNS.append("0-global/历史报告 %s 含失败结论" % f)
    p("      [WARN] %s | %s" % (f, t.replace("\n", " | ")[:160]))

section("8", "阶段契约 workflow/ 注册表")
try:
    import ue.stages.registry as stages
    for _lv, _lb, _dt in stages.check(mv_root=HERE):
        if _lv == "INFO":
            p("[INFO] 8-stage   %-42s %s" % (_lb, _dt))
        else:
            chk(_lv == "OK", "8-stage", _lb, _dt, warn_only=True)
except Exception as e:
    chk(False, "8-stage", "注册表可导入", repr(e), warn_only=True)

section("9", "官方标准配置契约 contract/standards/")
try:
    from contract.standards import check_all
    _std, _std_problems = check_all(HERE)
    for _sp in _std_problems:
        chk(False, "9-standard", "配置可加载", _sp)
    for _r in _std:
        chk(_r["ok"], "9-standard", _r["id"], _r["detail"])
    p("      标准项 %d 个, 失败 %d" % (len(_std), sum(1 for _r in _std if not _r["ok"])))
except Exception as e:
    chk(False, "9-standard", "标准校验器可导入", repr(e))

# 官方案例反哺：灯光模板库的 source_preset 必须能在 Content/Maps 落地。
# source_preset = "MHC_LightingPresets_nonRT/Portrait" -> MHC_LightingPreset_Portrait.umap
try:
    from contract.light_presets import load as lp_load
    _lp = lp_load()
    _lp_missing = []
    for _pr in _lp.get("presets", []):
        _src = _pr.get("source_preset", "")
        if "/" not in _src:
            continue
        _folder, _name = _src.split("/", 1)
        _umap = os.path.join(CONTENT, "Maps", _folder, "MHC_LightingPreset_" + _name + ".umap")
        if not os.path.isfile(_umap):
            _lp_missing.append(_name)
    chk(not _lp_missing, "9-standard", "灯光模板 source_preset 地图存在",
        "缺 %s" % _lp_missing if _lp_missing else "%d 个预设" % len(_lp.get("presets", [])))
    # schema/energy 区间/light_tone 枚举门禁 (mv-light-presets/v1)
    from contract.light_presets import validate as lp_validate
    _lp_errs = lp_validate(_lp)
    chk(not _lp_errs, "9-standard", "灯光模板 schema 校验", "; ".join(_lp_errs[:3]) or "全过")
except Exception as e:
    chk(False, "9-standard", "灯光模板契约可加载", repr(e))
try:
    import importlib
    _beats = importlib.import_module("contract.beats")
    chk(_beats.selftest().startswith("OK"), "9-standard", "beats 拍点模块自检", _beats.selftest())
except Exception as e:
    chk(False, "9-standard", "beats 拍点模块自检", repr(e))

# ---------------------------------------------------------------- 10 契约
# 015 特性：episode.json 契约门禁（规则唯一出处 contract/episode_checks.py）
section("10", "Episode 契约校验")
try:
    from workflow.s01_preprod.episode_contract import check_episode
    _ep_json = os.path.join(HERE, "contract", "episode.json")
    _ep_verdict, _ep_errors, _ep_warns, _ep_checks = check_episode(_ep_json)
    chk(_ep_verdict == "PASS", "10-episode", "episode.json 契约校验",
        ("errors=%s" % _ep_errors[:3]) if _ep_errors else
        "%d 项检查全过%s" % (len(_ep_checks),
                             ", warn=%d" % len(_ep_warns) if _ep_warns else ""),
        warn_only=False)
    # 五步闭环样例也须合法（examples 只增不改，违例即 FAIL）
    _ex_dir = os.path.join(HERE, "contract", "examples")
    _ex_bad = []
    if os.path.isdir(_ex_dir):
        for _ex in sorted(os.listdir(_ex_dir)):
            if _ex.endswith(".json"):
                _v, _e, _, _ = check_episode(os.path.join(_ex_dir, _ex))
                if _v != "PASS":
                    _ex_bad.append("%s: %s" % (_ex, (_e[:1] or ["?"])[0]))
    chk(not _ex_bad, "10-episode", "闭环样例契约合法", str(_ex_bad or 0))
except Exception as e:
    chk(False, "10-episode", "契约校验器可运行", repr(e))

# ---------------------------------------------------------------- 汇总
p()
p("=" * 78)
p("GENERATED=%s" % time.strftime("%Y-%m-%d %H:%M:%S"))
allow_warn = os.environ.get("MV_VERIFY_ALLOW_WARN") == "1"
blocking = bool(FAILS) or (bool(WARNS) and not allow_warn)
p("FAIL=%d  WARN=%d%s" % (len(FAILS), len(WARNS),
                          " (WARN 显式放行)" if allow_warn and WARNS else ""))
p("TOTAL=%s" % ("PASS" if not blocking else "FAIL"))
if FAILS:
    p("失败项: " + ", ".join(FAILS))
if WARNS:
    p("警告项: " + ", ".join(WARNS))
p("报告: %s" % rel(OUT))

os.makedirs(OUTDIR, exist_ok=True)
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("\n".join(L[-8:]))
print("REPORT=" + OUT)
raise SystemExit(0 if not blocking else 1)
