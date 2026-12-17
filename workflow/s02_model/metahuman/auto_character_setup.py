# -*- coding: utf-8 -*-
r"""新角色导入自动化一键工具：导入后模型按官方方式全自动处理。

流程（对应官方 Paragon 结构借鉴）：
  ① 扫角色目录贴图（<前缀>-<部件名>.png 分组）
  ② 选母材质（NPR 目类/装饰件 → M_NPR；主体件 → M_PBR）
  ③ 生成 MIC 实例（BaseColor 贴图引用 + alpha→Opacity 透明通道）
  ④ 指派 GeometryCache/StaticMesh
  ⑤ 输出报告
执行方式（UE 编辑器内）：
  exec(open(r'<MV>/workflow/s02_model/metahuman/auto_character_setup.py', encoding='utf-8').read())
  或顶部改 AUTO_CONFIG 的三个路径后执行。
"""
import os

from contract.paths import ASSETS

try:
    import unreal
except ImportError:
    unreal = None
    print("[AUTO] WARN 非 UE 环境（语法检查模式）")

# 默认贴图目录（可用 MV_TEX_SRC 覆盖）
_DEFAULT_TEX_SRC = os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "SourMiku", "outfit_night")

AUTO_CONFIG = {
    # 角色网格所在目录（GeometryCache/StaticMesh 均支持）
    "mesh_dir": "/Game/MV/_AnimProbe2",
    "mesh_prefix": "SourMiku-",
    # 贴图源目录（<前缀>-<部件名>.png）
    "tex_src": os.environ.get("MV_TEX_SRC") or _DEFAULT_TEX_SRC,
    # 母材质库（跨角色共用，已建则复用）
    "tpl_dir": "/Game/MV/MaterialTemplates",
}


def log(m):
    unreal.log("[AUTO] %s" % m) if unreal else print("[AUTO] %s" % m, flush=True)


# 部件类型判定：NPR 目类/装饰件 → M_NPR；主体件 → M_PBR
NPR_KEYS = ("目", "瞳", "白", "涙", "hl", "绿光")


def is_npr(part):
    return any(k in part for k in NPR_KEYS)


def scan_parts(tex_src, prefix):
    if not os.path.isdir(tex_src):
        raise FileNotFoundError(
            "贴图目录不存在: %s（用 MV_TEX_SRC 覆盖）" % tex_src)
    parts = {}
    for f in os.listdir(tex_src):
        if not f.lower().endswith((".png", ".jpg")):
            continue
        stem = os.path.splitext(f)[0]
        if stem.startswith(prefix):
            parts[stem[len(prefix):].lower()] = os.path.join(tex_src, f)
    return parts


def main():
    if unreal is None:
        log("SUMMARY dry_run（UE 环境外）")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary
    cfg = AUTO_CONFIG
    mesh_dir, prefix = cfg["mesh_dir"], cfg["mesh_prefix"]
    tex_src, tpl_dir = cfg["tex_src"], cfg["tpl_dir"]

    # ① 扫贴图分组
    parts = scan_parts(tex_src, prefix)
    log("扫贴图 %d 件" % len(parts))

    # ② 逐件：导入贴图 → 按类型建 MIC → 指派网格
    ok = white = 0
    for ad in eal.list_asset_data(mesh_dir):
        base = os.path.basename(ad.package_name)
        part = base[len(prefix):].lower()
        mic_name = "MI_%s_%s" % (prefix.rstrip("-"), part)
        npr = is_npr(part)
        master_name = "M_NPR" if npr else "M_PBR"
        master_path = "%s/%s" % (tpl_dir, master_name)
        # 母材质就绪（模板体系幂等）
        if not eal.does_asset_exist(master_path):
            log("WARN 母材质缺失 %s——先跑 ue_material_templates.py" % master_name)
            white += 1
            continue
        master = eal.load_asset(master_path)
        # 贴图导入（幂等）
        png = parts.get(part)
        tex = None
        if png and os.path.isfile(png):
            tdst = "%s/Textures/T_%s" % (tpl_dir, part)
            if not eal.does_asset_exist(tdst):
                at.import_asset(png, unreal.Texture2D,
                                name="T_" + part, package_path=tpl_dir + "/Textures")
            tex = eal.load_asset(tdst)
        # MIC 生成（已有则复用更新）
        mic_path = "%s/MI_%s_%s" % (tpl_dir, prefix.rstrip("-"), part)
        if eal.does_asset_exist(mic_path):
            mic = eal.load_asset(mic_path)
        else:
            mic = at.create_asset(os.path.basename(mic_path), tpl_dir,
                                  unreal.MaterialInstanceConstant,
                                  unreal.MaterialInstanceConstantFactoryNew())
        unreal.MaterialEditingLibrary.set_material_instance_parent(mic, master)
        if tex:
            unreal.MaterialEditingLibrary.set_texture_parameter_value(
                mic, "BaseColor", tex)
        eal.save_asset(mic_path, only_dirty=False)
        # ③ 指派网格
        obj = unreal.load_object(None, ad.package_name)
        if obj is None:
            log("FAIL 网格加载 %s" % ad.package_name)
            continue
        if hasattr(obj, "get_num_materials"):
            for idx in range(obj.get_num_materials()):
                obj.set_material(idx, mic)
        elif hasattr(obj, "set_material"):
            obj.set_material(0, mic)
        ok += 1
        log("MIC %s ← %s（%s）指派 %s"
            % (mic_name, os.path.basename(png) if png else "fallback",
               "NPR" if npr else "PBR", base))
    # ④ 报告
    white_mode = "white_pending" if ok < len(parts) else "complete"
    log("SUMMARY parts=%d assigned=%d mode=%s"
        % (len(parts), ok, white_mode))


if __name__ == "__main__":
    main()
