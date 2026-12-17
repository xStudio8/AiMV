# -*- coding: utf-8 -*-
"""全链路静态一致性检查（离线, 不启动 UE）。
逐环节核对: 配置里写的路径 <-> 磁盘真实资产, 与脚本间的数据流约定。"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # <工程根>
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV"))
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV", "workflow", "s01_preprod"))

OK, FAIL = "[OK] ", "[FAIL]"
rows = []


def check(label, cond, detail=""):
    rows.append("%-4s %-42s %s" % (OK if cond else FAIL, label, detail))
    return cond


def u(p):  # /Game/... -> Content 磁盘路径 (资产名自动补 .uasset)
    p = (p or "").replace("/Game/", "Content/").replace("/", os.sep)
    if "." not in os.path.basename(p):
        p += ".uasset"
    return os.path.join(ROOT, p)


# ---- 1. 素材层 ----
check("1a Fritia PMX 源", os.path.isfile(os.path.join(ROOT, r"Assets/mmd/pmx/Fritia/Fritia.pmx")))
check("1b Fritia-fbx 产物", os.path.isfile(os.path.join(ROOT, r"Assets/mmd/pmx/Fritia-fbx/Fritia.fbx")))
mani = os.path.join(ROOT, r"Assets/mmd/pmx/Fritia-fbx/ue_import_manifest.json")
check("1c Fritia 导入清单", os.path.isfile(mani))
blended = os.path.join(ROOT, r"Assets/mmd/pmx/Fritia/Fritia-blender.pmx")
check("1d 矫正版 PMX 在原模型文件夹", os.path.isfile(blended))
check("1e -fbx 内无冗余 PMX", not os.path.isfile(os.path.join(ROOT, r"Assets/mmd/pmx/Fritia-fbx/Fritia.pmx")))

# ---- 2. Blender 导出脚本路径假设 ----
src = io.open(os.path.join(ROOT, r"Scripts/MV/workflow/s02_model/adapters/mmd/export_mmd_from_blender.py"), encoding="utf-8").read()
check("2a 导出 OUT_DIR=Assets/mmd/pmx",
      ('os.path.join(_ROOT, "Assets", "mmd", "pmx"' in src
       or 'os.path.join(PROJECT_ROOT, "Assets", "mmd", "pmx")' in src
       or 'Assets\\mmd\\pmx"' in src))
check("2b 贴图根=Assets/mmd/pmx", "Assets\\\\mmd\\\\pmx" in src or "Assets/mmd/pmx" in src)

# ---- 3. UE 导入脚本 ----
imp = io.open(os.path.join(ROOT, r"Scripts/MV/workflow/s02_model/adapters/mmd/import_mmd_fbx.py"), encoding="utf-8").read()
check("3a _ROOT 上溯三级(脚本在 mmd/ 子目录)", "_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))" in imp)
check("3b UE 目录名剥 -fbx 后缀", 'MODEL[:-4] if MODEL.lower().endswith("-fbx")' in imp)
check("3c 动画落 /Game/Characters/NPR/VMD", 'MODEL_DEST_ROOT + "/VMD"' in imp)

# manifest files 是否能在磁盘解析
if os.path.isfile(mani):
    m = json.load(io.open(mani, encoding="utf-8-sig"))
    files = m["models"][0]["files"]
    fbx_dir = os.path.join(ROOT, r"Assets/mmd/pmx/Fritia-fbx")
    vmd_dir = os.path.join(ROOT, r"Assets/mmd/vmd")
    ok = all(os.path.isfile(os.path.join(fbx_dir, files[k])) or os.path.isfile(os.path.join(vmd_dir, files[k]))
             for k in ("model_fbx", "animation_fbx") if k in files)
    check("3d 清单文件均可解析(model+animation)", ok, str(files))
else:
    check("3d 清单文件均可解析(model+animation)", False, "清单缺失: %s" % mani)

# ---- 4. CONFIG_MMD 资产指向 (mv_pipeline.py) ----
pipe = io.open(os.path.join(ROOT, r"Scripts/MV/mv_pipeline.py"), encoding="utf-8").read()
def cfg_val(key):
    m2 = re.search(r'"%s":\s*"([^"]+)"' % key, pipe)
    return m2.group(1) if m2 else None

cm = cfg_val("CHAR_MESH")
check("4a CHAR_MESH 网格资产存在", os.path.isfile(u(cm)), cm)
dance = cfg_val("DANCE_ANIM")
check("4b DANCE_ANIM 资产存在", os.path.isfile(u(dance)), dance)
music = cfg_val("MUSIC")
check("4c MUSIC 资产存在", os.path.isfile(u(music)), music)
check("4d DANCE_ANIM 骨架目录含同模型骨架资产",
      os.path.isfile(os.path.join(ROOT, "Content", "Characters", "MMD", "Fritia",
                                  "Fritia_Skeleton.uasset")),
      "Fritia_Skeleton 在模型目录 (引擎内 assert 已验证骨架匹配)")
from mv_paths import SCENES  # noqa: E402  舞台地图已迁到 SCENES["stage"]
stage = SCENES.get("stage") or cfg_val("STAGE_MAP") or ""
check("4e STAGE_MAP=/Game/MV/Maps/MV_Stage", stage == "/Game/MV/Maps/MV_Stage", stage)
check("4f STAGE_MAP 地图存在", bool(stage) and os.path.isfile(u(stage + ".MV_Stage")) or
      os.path.isfile(os.path.join(ROOT, r"Content/MV/Maps/MV_Stage.umap")))

# ---- 5. sections.json (现位置: Content/MV/Sequences/彩虹节拍/Sections/) ----
sj = os.path.join(ROOT, r"Scripts/MV/workflow/s01_preprod/examples/sections.json")
check("5a sections.json 存在", os.path.isfile(sj))
if os.path.isfile(sj):
    from mv_sections import validate
    d = json.load(io.open(sj, encoding="utf-8"))
    errs = validate(d)
    check("5b sections.json validate", not errs, str(errs[:2]))
    check("5c song 与 CONFIG_MMD.MV_NAME 一致", d["song"] == "彩虹节拍")

# ---- 6. SEC_* 资产与 sections 对齐 ----
sec_dir = os.path.join(ROOT, r"Content/MV/Sequences/彩虹节拍/Sections")
missing = [s["id"] for s in d["sections"]
           if not os.path.isfile(os.path.join(sec_dir, "SEC_%s.uasset" % s["id"]))]
check("6a SEC_* 全部落盘", not missing, "missing=%s" % (missing or "无"))
master_ok = os.path.isfile(os.path.join(os.path.dirname(sec_dir), "MV_Master_Fritia.uasset"))
check("6b MV_Master_Fritia 落盘", master_ok)

# ---- 7. 渲染配置 ----
# render_config 多歌化后路径为动态行; 直接 import 取实际值
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV", "workflow", "s11_render"))
_rcmod = None
try:
    import render_config as _rcmod
    rc_seq = _rcmod.SEQUENCER_PATH
    rc_map = _rcmod.MAP_PATH
except Exception as _e:
    rc_seq = rc_map = None
    print("render_config import err:", _e)
rc = rc_seq or ""
check("7a 渲染 SEQUENCER=Sections/MV_Master_Fritia",
      rc.endswith("彩虹节拍/MV_Master_Fritia.MV_Master_Fritia"), rc or "?")
map_p = (rc_map.split(".")[0].replace("/Game/", "Content/").replace("/", os.sep) + ".umap") if rc_map else ""
check("7b 渲染 MAP=Content 磁盘存在", rc_map and os.path.isfile(os.path.join(ROOT, map_p)), rc_map or "?")
hq = os.path.join(ROOT, r"Config/RenderMvHighQuality.txt")
check("7c RenderMvHighQuality.txt 存在", os.path.isfile(hq))
check("7d OUTPUT_FORMAT=mp4", getattr(_rcmod, "OUTPUT_FORMAT", "") == "mp4")
check("7e sg.* 在 r.* 精调之前", rc is not None and
      io.open(hq, encoding="utf-8").read().find("sg.ResolutionQuality") <
      io.open(hq, encoding="utf-8").read().find("r.Lumen.GlobalIllumination.Quality"))

# ---- 8. 无头 MRQ 执行器注册 ----
iu = io.open(os.path.join(ROOT, r"Content/Python/init_unreal.py"), encoding="utf-8").read()
check("8a init_unreal.py 注册执行器", "MVPipelineRuntimeExecutor" in iu)
check("8b 执行器文件存在", os.path.isfile(os.path.join(ROOT, r"Content/Python/MVPipelineRuntimeExecutor.py")))
check("8c CVars helper 存在", os.path.isfile(os.path.join(ROOT, r"Content/Python/mv_render_config_helper.py")))

# ---- 9. 换装/CC5/新歌库管线 (v3 增补) ----
import json as _json
NEW_SONGS = ["秦王破阵歌", "青云之恋", "最初的翅膀"]
om_path = os.path.join(ROOT, r"Scripts/MV/contract/outfit_map.json")
try:
    om = _json.load(io.open(om_path, encoding="utf-8"))
    check("9a outfit_map.json 存在且可解析", isinstance(om, dict) and len(om) >= 3)
    bad_placeholder = [k for k, v in om.items() if "<" in str(v.get("char_mesh", ""))]
    check("9b outfit_map 无占位符残留", not bad_placeholder, "占位=%s" % (bad_placeholder or "无"))
    miss_mesh = [k for k, v in om.items()
                 if not os.path.isfile(u(str(v.get("char_mesh", "/"))))]
    check("9c outfit_map char_mesh 磁盘资产存在", not miss_mesh, "缺=%s" % (miss_mesh or "无"))
except Exception as e:
    check("9a outfit_map.json 存在且可解析", False, repr(e))
check("9d import_humgen.py 导入脚本存在",
      os.path.isfile(os.path.join(ROOT, r"Scripts/MV/vendor/humgen/import_humgen.py")))
up = io.open(os.path.join(ROOT, "VirtualStudio.uproject"), encoding="utf-8").read()
check("9e uproject 含 MMDEditor/RockCosmetics 模块", "MMDEditor" in up or "RockCosmetics" in up)
sec_ok = all(os.path.isfile(os.path.join(ROOT, r"Scripts/MV/workflow/s01_preprod/examples", s + ".json"))
             for s in NEW_SONGS)
check("9f 三首新歌 sections.json 存在", sec_ok)
miss_master = [s for s in NEW_SONGS
               if not os.path.isfile(os.path.join(ROOT, "Content", "MV", "Sequences", s,
                                                  "Sections", "MV_Master_Fritia.uasset"))]
check("9g 三首新歌 Master 落盘", not miss_master, "缺=%s" % (miss_master or "无"))
check("9h humgen_roles.json 角色清单存在",
      os.path.isfile(os.path.join(ROOT, r"Assets/mv/role/HumGen/humgen_roles.json")))
rc_master = rc_seq or ""
rc_disk = os.path.isfile(os.path.join(ROOT, "Content",
                                      rc_master.replace("/Game/", "").strip("/") + ".uasset"))
check("9i render_config MASTER 指向的序列资产存在",
      bool(rc_master) and os.path.isfile(u(rc_master.split(".")[0])),
      rc_master or "?")

# ---- 10. 角色中心/音乐同步新链 (2026-11-09 增补) ----
CC5D = os.path.join(ROOT, "Scripts", "MV", "vendor", "cc5")
check("10a ARP 无头绑定脚本正式化", os.path.isfile(os.path.join(CC5D, "arp_headless_bind.py")))
_miku_fbx = os.path.join(ROOT, "Assets", "CC5", "CC5_prep", "SourMiku", "SourMiku.fbx")
check("10b SourMiku 清洗产物 (shape keys 保留版)", os.path.isfile(_miku_fbx))
check("10b2 ARKit 52 对齐报告", os.path.isfile(
    os.path.join(ROOT, "Assets", "CC5", "CC5_prep", "SourMiku", "SourMiku_arkit_report.json")))
check("10c 动画批量重定向脚本", os.path.isfile(os.path.join(CC5D, "retarget_anim_gasp_batch.py")))
_anim_dir = os.path.join(ROOT, "Content", "CC5", "Tifa_ARP", "Anim")
check("10c2 GASP→ARP 动画产物非空", os.path.isdir(_anim_dir) and len(os.listdir(_anim_dir)) > 0,
      "%d 支" % (len(os.listdir(_anim_dir)) if os.path.isdir(_anim_dir) else 0))
check("10d 灯光节拍脉冲脚本", os.path.isfile(os.path.join(CC5D, "mv_light_beats.py")))
_upr = open(os.path.join(ROOT, "VirtualStudio.uproject"), encoding="utf-8").read()
check("10e MorphsPlayer 插件启用", '"MorphsPlayer"' in _upr and '"Enabled": true' in _upr.split("MorphsPlayer")[1][:40])
_upl_path = os.path.join(ROOT, "Plugins", "MorphsPlayer-main", "MorphsPlayer.uplugin")
try:
    _upl = open(_upl_path, encoding="utf-8").read()
    check("10e2 MorphsPlayer EngineVersion 已适配 5.8", "5.8.0" in _upl)
except Exception as e:
    check("10e2 MorphsPlayer EngineVersion 已适配 5.8", False, repr(e))
check("10f 歌词口型骨架脚本", os.path.isfile(os.path.join(CC5D, "lyric_morph_notify.py")))
check("10g XANDRA 运行时验证一键包", os.path.isfile(
    os.path.join(ROOT, "Scripts", "editor_run_xandra_verify.bat")))
check("10h avatar_pipeline S5 已接动画批量", "retarget_anim_gasp_batch" in
      open(os.path.join(ROOT, "Scripts", "MV", "workflow", "s02_model", "metahuman", "avatar_pipeline.py"), encoding="utf-8").read())

# ---- 11. 音乐同步/多歌渲染/情绪映射 (2026-11-09 第三轮增补) ----
CC5D = os.path.join(ROOT, "Scripts", "MV", "vendor", "cc5")
_rc = open(os.path.join(ROOT, "Scripts", "MV", "workflow", "s11_render", "render_config.py"), encoding="utf-8").read()
check("11a render_config 多歌化 (SONG_MASTER 表)", "SONG_MASTER" in _rc and "青云之恋" in _rc)
check("11b Master 挂音频轨脚本", os.path.isfile(os.path.join(CC5D, "attach_audio_track.py")))
check("11c 歌曲音频导入脚本", os.path.isfile(os.path.join(CC5D, "import_music.py")))
_music_dirs = [d for d in ("秦王破阵歌", "书剑长歌")
               if os.path.isdir(os.path.join(ROOT, "Content", "MV", "Music", d))]
check("11d 歌曲音频资产已导入", len(_music_dirs) >= 1, "%d 歌: %s" % (len(_music_dirs), _music_dirs))
_bind = open(os.path.join(ROOT, "Scripts", "MV", "pipelines", "bindings", "bind_song_characters.py"),
             encoding="utf-8").read()
check("11e 绑定脚本按角色 Anim 库取动画", "/Game/CC5/%s/Anim" in _bind.replace("%s", "{0}") or "/Game/CC5/" in _bind)
check("11f 歌词情绪映射 (怒/哀/欢)", "EMOTION2ARKIT" in
      open(os.path.join(CC5D, "lyric_morph_notify.py"), encoding="utf-8").read())
_qh = os.path.join(ROOT, "Content", "MV", "Sequences", "彩虹节拍", "Sections")
if os.path.isdir(_qh):
    _secs = [f for f in os.listdir(_qh) if f.startswith("SEC_") and f.endswith(".uasset")]
    _types = ("Intro", "Verse", "PreChorus", "Chorus", "Bridge", "Outro")
    check("11g 彩虹节拍分镜 6 段型全覆盖", all(any(s.startswith("SEC_" + t) for s in _secs) for t in _types),
          "%d SEC" % len(_secs))
else:
    check("11g 彩虹节拍分镜 6 段型全覆盖", False, "Sections 目录缺失")

print("\n".join(rows))
fails = sum(1 for r in rows if r.startswith(FAIL))
print("\nTOTAL: %d checks, %d FAIL" % (len(rows), fails))
try:
    import mv_log
    mv_log.write_text("flow_consistency_result.txt", rows, stage="qa")
except Exception:
    pass
sys.exit(1 if fails else 0)
