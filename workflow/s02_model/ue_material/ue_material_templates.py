# -*- coding: utf-8 -*-
r"""PBR/NPR 材质模板体系：母材质 ×2 一次建 + 角色导入仅生成实例。

机制（UE 标准做法）：
  Master Material（母材质，节点结构，建一次）→ Material Instance
  Constant（MIC，实例——只存参数/贴图引用，零节点重建）。
  每角色导入 = 扫拆分件 → 按类型选母材质 → 生成 MIC → 指派。
  母材质放 /Game/MV/MaterialTemplates/（跨角色共用资产库）。
执行方式（UE 编辑器内）：
  exec(open(r'<MV>/workflow/s02_model/ue_material/ue_material_templates.py', encoding='utf-8').read())
"""
import os

from contract.paths import ASSETS

try:
    import unreal
except ImportError:
    unreal = None
    print("[TPL] WARN 非 UE 环境（语法检查模式）")

TPL_DIR = "/Game/MV/MaterialTemplates"
TEX_DIR = os.environ.get("MV_TEX_DIR") or os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "SourMiku", "outfit_night")


def log(m):
    unreal.log("[TPL] %s" % m) if unreal else print("[TPL] %s" % m, flush=True)


def ensure_master(at, eal, name, npr=False):
    """母材质（幂等）：PBR=BaseColor/Normal/Rough/Metallic 参数；
    NPR=BaseColor/Ramp/Emissive 卡通参数。"""
    path = "%s/M_%s" % (TPL_DIR, name)
    if eal.does_asset_exist(path):
        return eal.load_asset(path)
    mat = at.create_asset("M_" + name, TPL_DIR, unreal.Material,
                          unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    mel.recompile_material(mat)

    def tex_param(tn, x, y):
        node = mel.create_material_expression(mat, unreal.TextureSampleParameter2d, x, y)
        node.parameter_name = tn
        return node

    # Mask 通道打包升级：MMD 拆分件贴图自带 alpha（透明遮罩）——
    # BaseColor RGBA 直连 BaseColor(RGB)+Opacity(A)，混合模式 BLEND
    try:
        mel.set_material_blend_mode(mat, unreal.BlendMode.BLEND)
    except Exception:
        pass
    if npr:  # NPR 卡通三件套：BaseColor / ShadowRamp / Outline
        base = tex_param("BaseColor", -800, -200)
        ramp = mel.create_material_expression(mat, unreal.TextureSampleParameter2d, -800, 200)
        ramp.parameter_name = "ShadowRamp"
        mel.connect_material_property(base, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        mel.connect_material_property(base, "A", unreal.MaterialProperty.MP_OPACITY)
        mel.connect_material_property(ramp, "RGB", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    else:  # PBR 四件套 + Opacity
        base = tex_param("BaseColor", -800, -300)
        mel.connect_material_property(base, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        mel.connect_material_property(base, "A", unreal.MaterialProperty.MP_OPACITY)
        normal = tex_param("Normal", -800, 0)
        mel.connect_material_property(normal, "RGB", unreal.MaterialProperty.MP_NORMAL)
        rough = tex_param("Rough", -800, 200)
        mel.connect_material_property(rough, "RGB", unreal.MaterialProperty.MP_ROUGHNESS)
        metal = tex_param("Metallic", -500, 200)
        mel.connect_material_property(metal, "RGB", unreal.MaterialProperty.MP_METALLIC)
    mel.recompile_material(mat)
    log("母材质就绪 %s" % path)
    return mat


def make_instance(at, eal, mat_name, parent, tex_path):
    """角色部件实例：只改贴图引用（零节点重建）。"""
    mic_path = "%s/%s" % (TPL_DIR, mat_name)
    if eal.does_asset_exist(mic_path):
        mic = eal.load_asset(mic_path)
    else:
        mic = at.create_asset(os.path.basename(mat_name), TPL_DIR,
                              unreal.MaterialInstanceConstant,
                              unreal.MaterialInstanceConstantFactoryNew())
    unreal.MaterialEditingLibrary.set_material_instance_parent(mic, parent)
    if tex_path and os.path.isfile(tex_path):
        t = at.import_asset(tex_path, unreal.Texture2D,
                            name="T_" + mat_name[3:], package_path=TPL_DIR)
        unreal.MaterialEditingLibrary.set_texture_parameter_value(
            mic, "BaseColor", t)
    eal.save_asset(mic_path)
    return mic


def main():
    if unreal is None:
        log("SUMMARY dry_run（UE 环境外）")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary
    unreal.EditorAssetLibrary.make_directory(TPL_DIR, should_input_full_name=True)

    # ① 母材质 ×2（幂等，全项目共用一次建）
    pbr = ensure_master(at, eal, "PBR", npr=False)
    npr = ensure_master(at, eal, "NPR", npr=True)

    # ② 类型判定：NPR 目类/装饰件、PBR 主体件（按需扩展映射）
    def classify(part):
        if any(k in part for k in ("目", "瞳", "白", "涙", "HL", "outline")):
            return npr
        return pbr

    # ③ 角色拆分件 → MIC（以 _AnimProbe2 为例，可复用于任意角色目录）
    gc_dir = "/Game/MV/_AnimProbe2"
    tex_dir = TEX_DIR
    n = 0
    for ad in eal.list_asset_data(gc_dir):
        base = os.path.basename(ad.package_name)  # SourMiku-body
        part = base.replace("SourMiku-", "").lower()
        parent = classify(part)
        tex = os.path.join(tex_dir, "SourMiku-%s.png" % part)
        mic_name = "MI_%s_%s" % (part, base.replace("SourMiku-", ""))
        mic = make_instance(at, eal, mic_name, parent, tex)
        obj = unreal.load_object(None, ad.package_name)
        if obj and hasattr(obj, "set_material") and hasattr(obj, "get_num_materials"):
            for idx in range(obj.get_num_materials()):
                obj.set_material(idx, mic)
        n += 1
        log("MIC %s ← %s（%s）"
            % (mic_name, os.path.basename(tex) if os.path.isfile(tex) else "fallback",
               "NPR" if parent == npr else "PBR"))
    log("SUMMARY instances=%d masters=2（PBR/NPR 跨角色共用）" % n)


if __name__ == "__main__":
    main()
