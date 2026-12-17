# -*- coding: utf-8 -*-
r"""角色 PBR 母材质系统：一次性建库（6 MF + MPC + 5 母材质 + Preset + SSP）。

对应 Docs/00-角色-PBR/PBR-角色母材质系统-开发方案.md 的 T1~T3/T4/T6。
只读 Paragon；所有新资产写 /Game/Materials/。重复执行默认跳过已存在资产，
设环境变量 PBR_FORCE=1 可就地重建母材质/函数（会丢弃手工改动的图）。

运行（编辑器内或无头均可）：
    py exec(open(r'<MV>/workflow/s02_model/ue_material/ue_char_pbr_build.py', encoding='utf-8').read())
或
    UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript -script=<本文件> -NullRHI -unattended
"""
import os

import unreal

ROOT = "/Game/Materials"
FUNC = ROOT + "/Functions"
MASTER = ROOT + "/Master"
PRESET = ROOT + "/Presets"
PROFILE = ROOT + "/Profiles"
COLLECTION = ROOT + "/Collections"
DIRS = (FUNC, MASTER, PRESET, PROFILE, COLLECTION)

FORCE = os.environ.get("PBR_FORCE", "") == "1"
MPC_PATH = COLLECTION + "/MPC_Character_Global"

MPC_NAMES = ("Char_Brightness", "Char_Saturation", "Char_Wetness", "Char_RimIntensity")
MPC_DEFAULTS = {"Char_Brightness": 1.0, "Char_Saturation": 1.0,
                "Char_Wetness": 0.0, "Char_RimIntensity": 0.0}

_MP = unreal.MaterialProperty
_SAMP = unreal.MaterialSamplerType

# 采样器类型必须与默认贴图匹配，否则材质编译报 Sampler type mismatch。
_DEFAULT_TEX = {
    "SAMPLERTYPE_NORMAL": "/Engine/EngineMaterials/DefaultNormal.DefaultNormal",
    "SAMPLERTYPE_LINEAR_COLOR": "/Engine/MaterialTemplates/LayerBlends/T_DefaultMaskTexture.T_DefaultMaskTexture",
    "SAMPLERTYPE_MASKS": "/Engine/MaterialTemplates/LayerBlends/T_DefaultMaskTexture.T_DefaultMaskTexture",
}
_DEFAULT_COLOR_TEX = "/Engine/EngineResources/DefaultTexture.DefaultTexture"


def _enum(enum_cls, *names, default=None):
    for n in names:
        v = getattr(enum_cls, n, None)
        if v is not None:
            return v
    return default




class MB(object):
    """极简图构建器：节点编号即坐标，连线全部断言，失败立即暴露。"""

    def __init__(self, asset, function=False):
        self.asset = asset
        self.function = function
        self.n = 0
        self.mel = unreal.MaterialEditingLibrary

    def node(self, cls, **props):
        self.n += 1
        x = -1700 + ((self.n - 1) % 7) * 300
        y = -800 + ((self.n - 1) // 7) * 220
        if self.function:
            e = self.mel.create_material_expression_in_function(self.asset, cls, x, y)
        else:
            e = self.mel.create_material_expression(self.asset, cls, x, y)
        if e is None:
            raise RuntimeError("create node failed: %s in %s" % (cls.__name__, self.asset.get_name()))
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def S(self, name, default=0.0, group="00_Params", sort=0):
        e = self.node(unreal.MaterialExpressionScalarParameter, parameter_name=name,
                      group=unreal.Name(group), sort_priority=sort, default_value=default)
        return e

    def V(self, name, rgba=(1, 1, 1, 1), group="00_Params", sort=0):
        c = unreal.LinearColor(r=rgba[0], g=rgba[1], b=rgba[2], a=rgba[3])
        return self.node(unreal.MaterialExpressionVectorParameter, parameter_name=name,
                         group=unreal.Name(group), sort_priority=sort, default_value=c)

    def T(self, name, group="00_Params", sort=0, sampler="SAMPLERTYPE_COLOR", default=None):
        props = dict(parameter_name=name, group=unreal.Name(group), sort_priority=sort,
                     sampler_type=_enum(_SAMP, sampler, default=_SAMP.SAMPLERTYPE_COLOR),
                     texture=default or unreal.load_asset(_DEFAULT_TEX.get(sampler, _DEFAULT_COLOR_TEX)))
        return self.node(unreal.MaterialExpressionTextureSampleParameter2D, **props)

    def SW(self, name, default=False, group="00_Params", sort=0):
        return self.node(unreal.MaterialExpressionStaticSwitchParameter,
                         parameter_name=name, group=unreal.Name(group),
                         sort_priority=sort, default_value=default)

    def IN(self, name, itype, sort=0):
        return self.node(unreal.MaterialExpressionFunctionInput, input_name=name,
                         input_type=itype, sort_priority=sort)

    def OUT(self, name, sort=0):
        return self.node(unreal.MaterialExpressionFunctionOutput, output_name=name,
                         sort_priority=sort)

    def L(self, src, out_name, dst, in_name):
        ok = self.mel.connect_material_expressions(src, out_name, dst, in_name)
        if not ok:
            raise RuntimeError("LINK FAIL %s[%s] -> %s[%s] (%s)" %
                               (src.get_class().get_name(), out_name,
                                dst.get_class().get_name(), in_name, self.asset.get_name()))
        return dst

    def P(self, src, out_name, prop):
        ok = self.mel.connect_material_property(src, out_name, prop)
        if not ok:
            raise RuntimeError("PROP FAIL %s -> %s (%s)" %
                               (src.get_class().get_name(), prop, self.asset.get_name()))
        return src

    def C(self, func_path, x_name=None):
        f = unreal.load_asset(func_path)
        if f is None:
            raise RuntimeError("missing function asset " + func_path)
        n = self.node(unreal.MaterialExpressionMaterialFunctionCall)
        n.set_material_function(f)
        return n

    def const(self, value):
        return self.node(unreal.MaterialExpressionConstant, r=value)

    def v3(self, x, y, z):
        return self.node(unreal.MaterialExpressionConstant3Vector,
                         constant=unreal.LinearColor(r=x, g=y, b=z, a=1.0))

    def finish(self):
        if self.function:
            self.mel.update_material_function(self.asset, None)
        else:
            self.mel.recompile_material(self.asset)
        unreal.EditorAssetLibrary.save_loaded_asset(self.asset)


def link(b, src, dst, in_name=""):
    return b.L(src, "", dst, in_name)


def dot_channel(b, tex, vec):
    n = b.node(unreal.MaterialExpressionDotProduct)
    link(b, tex, n, "A")
    link(b, vec, n, "B")
    return n


def mul(b, a, bnode, a_out=""):
    return mulx(b, a, a_out, bnode, "")


def mulx(b, a, a_out, bnode, b_out):
    n = b.node(unreal.MaterialExpressionMultiply)
    b.L(a, a_out, n, "A")
    b.L(bnode, b_out, n, "B")
    return n


def lerp(b, a, bb, alpha, a_out="", b_out=""):
    n = b.node(unreal.MaterialExpressionLinearInterpolate)
    b.L(a, a_out, n, "A")
    b.L(bb, b_out, n, "B")
    link(b, alpha, n, "Alpha")
    return n


def one_minus(b, src, src_out=""):
    n = b.node(unreal.MaterialExpressionOneMinus)
    b.L(src, src_out, n, "")
    return n


def normalize(b, src):
    n = b.node(unreal.MaterialExpressionNormalize)
    link(b, src, n, "VectorInput")
    return n


def sw(b, param, true_expr, false_expr, t_out="", f_out=""):
    # StaticSwitchParameter 自身就是开关：A/B 接两个分支，输出即为选中值。
    # 另建 StaticSwitch 再喂参数输出会把 float3 当成静态 bool，编译失败。
    b.L(true_expr, t_out, param, "True")
    b.L(false_expr, f_out, param, "False")
    return param


def uv_of(b):
    """UV0 -> MF_Character_UV。平铺/偏移参数由调用方提供。"""
    uv = b.node(unreal.MaterialExpressionTextureCoordinate)
    call = b.C(FUNC + "/MF_Character_UV")
    link(b, uv, call, "UV")
    return call


def global_block(b, base):
    call = b.C(FUNC + "/MF_Character_Global")
    link(b, base, call, "BaseColor")
    return call


def masks_block(b):
    return b.C(FUNC + "/MF_Character_UnpackMasks")


def normal_block(b, uvs, normal_tex, detail_switch_name, detail_tex_name,
                 detail_tiling_name, detail_strength_name, detail_fade_name,
                 strength_param, group_detail="04_Detail", strength_group="03_Normal"):
    base = b.T(normal_tex, "03_Normal", 30, "SAMPLERTYPE_NORMAL")
    link(b, uvs, base, "UVs")
    detail = b.T(detail_tex_name, group_detail, 41, "SAMPLERTYPE_NORMAL")
    tiled = b.node(unreal.MaterialExpressionMultiply)
    link(b, uvs, tiled, "A")
    link(b, b.S(detail_tiling_name, 1.0, group_detail, 42), tiled, "B")
    link(b, tiled, detail, "UVs")
    blend = b.C(FUNC + "/MF_Character_DetailNormal")
    link(b, base, blend, "BaseNormal")
    link(b, detail, blend, "DetailNormal")
    link(b, b.S(detail_strength_name, 1.0, group_detail, 43), blend, "Strength")
    link(b, b.S(detail_fade_name, 500.0, group_detail, 44), blend, "FadeDistance")
    use = b.SW(detail_switch_name, False, group_detail, 40)
    picked = sw(b, use, blend, base, "", "RGB")
    strength = lerp(b, b.v3(0, 0, 1), picked, b.S(strength_param, 1.0, strength_group, 31), "", "")
    return normalize(b, strength)


# ---------------------------------------------------------------- T1 公共函数
def build_functions():
    ft = unreal.FunctionInputType
    built = []

    def mk(path):
        if not _ensure_asset(path, unreal.MaterialFunction, unreal.MaterialFunctionFactoryNew(), built):
            return None
        return unreal.EditorAssetLibrary.load_asset(path)

    # MF_Character_UV
    a = mk(FUNC + "/MF_Character_UV")
    if a is not None:
        b = MB(a, True)
        uv = b.IN("UV", ft.FUNCTION_INPUT_VECTOR2, 0)
        tiling = b.IN("Tiling", ft.FUNCTION_INPUT_SCALAR, 1)
        offset = b.IN("Offset", ft.FUNCTION_INPUT_VECTOR2, 2)
        t = mul(b, uv, tiling)
        a = b.node(unreal.MaterialExpressionAdd)
        link(b, t, a, "A")
        link(b, offset, a, "B")
        out = b.OUT("UV")
        link(b, a, out)
        b.finish()

    # MF_Character_UnpackMasks：Dot + 通道向量代替 Static Switch（零 shader 排列）
    a = mk(FUNC + "/MF_Character_UnpackMasks")
    if a is not None:
        b = MB(a, True)
        masks = b.T("Masks", "02_Masks", 10, "SAMPLERTYPE_LINEAR_COLOR")
        chans = [("AO_Channel", (1, 0, 0, 0)), ("Roughness_Channel", (0, 1, 0, 0)),
                 ("Metallic_Channel", (0, 0, 1, 0))]
        for i, (cn, col) in enumerate(chans):
            v = b.V(cn, col, "02_Channels", i)
            d = dot_channel(b, masks, v)
            o = b.OUT(cn.split("_")[0], i)
            link(b, d, o)
        o = b.OUT("Alpha", 3)
        b.L(masks, "A", o, "")
        b.finish()

    # MF_Character_RoughnessRemap
    a = mk(FUNC + "/MF_Character_RoughnessRemap")
    if a is not None:
        b = MB(a, True)
        rough = b.IN("Roughness", ft.FUNCTION_INPUT_SCALAR, 0)
        lo = b.S("Roughness_Min", 0.25, "02_Masks", 21)
        hi = b.S("Roughness_Max", 0.85, "02_Masks", 22)
        contrast = b.S("Roughness_Contrast", 1.0, "02_Masks", 23)
        r = lerp(b, lo, hi, rough)
        p = b.node(unreal.MaterialExpressionPower)
        link(b, r, p, "Base")
        link(b, contrast, p, "Exp")
        o = b.OUT("Roughness")
        link(b, p, o)
        b.finish()

    # MF_Character_DetailNormal：引擎官方角度校正混合 + 距离淡出
    a = mk(FUNC + "/MF_Character_DetailNormal")
    if a is not None:
        b = MB(a, True)
        base = b.IN("BaseNormal", ft.FUNCTION_INPUT_VECTOR3, 0)
        detail = b.IN("DetailNormal", ft.FUNCTION_INPUT_VECTOR3, 1)
        strength = b.IN("Strength", ft.FUNCTION_INPUT_SCALAR, 2)
        fade = b.IN("FadeDistance", ft.FUNCTION_INPUT_SCALAR, 3)
        ds = mul(b, detail, strength)
        blend = b.C("/Engine/Functions/Engine_MaterialFunctions02/Utility/BlendAngleCorrectedNormals")
        link(b, base, blend, "BaseNormal")
        link(b, ds, blend, "AdditionalNormal")
        depth = b.node(unreal.MaterialExpressionPixelDepth)
        div = b.node(unreal.MaterialExpressionDivide)
        b.L(depth, "R", div, "A")
        link(b, fade, div, "B")
        f = b.node(unreal.MaterialExpressionClamp)
        link(b, one_minus(b, div), f, "")
        f.set_editor_property("min_default", 0.0)
        f.set_editor_property("max_default", 1.0)
        n = lerp(b, base, blend, f, "", "Result")
        o = b.OUT("Normal")
        link(b, n, o)
        b.finish()

    # MF_Character_TintByMask：三色遮罩换色，零新增贴图
    a = mk(FUNC + "/MF_Character_TintByMask")
    if a is not None:
        b = MB(a, True)
        base = b.IN("BaseColor", ft.FUNCTION_INPUT_VECTOR3, 0)
        mask = b.IN("TintMask", ft.FUNCTION_INPUT_VECTOR3, 1)
        white = b.v3(1, 1, 1)
        cur = base
        for i, cname in enumerate(("Tint_Color_R", "Tint_Color_G", "Tint_Color_B")):
            col = b.V(cname, (1, 1, 1, 1), "05_Tint", i)
            t = lerp(b, col, white, mask, "", ("R", "G", "B")[i])
            cur = mul(b, cur, t)
        o = b.OUT("Color")
        link(b, cur, o)
        b.finish()

    # MF_Character_Global：MPC 全局亮度/饱和度/湿润度
    a = mk(FUNC + "/MF_Character_Global")
    if a is not None:
        b = MB(a, True)
        base = b.IN("BaseColor", ft.FUNCTION_INPUT_VECTOR3, 0)

        def mpc_node(pname):
            # 只设 collection + parameter_name；引擎在 PostEditChange 里自动解析 GUID。
            return b.node(unreal.MaterialExpressionCollectionParameter,
                          collection=unreal.EditorAssetLibrary.load_asset(MPC_PATH),
                          parameter_name=pname)

        bright = mpc_node("Char_Brightness")
        sat = mpc_node("Char_Saturation")
        wet = mpc_node("Char_Wetness")
        c = mul(b, base, bright)
        d = b.node(unreal.MaterialExpressionDesaturation)
        link(b, c, d, "")
        link(b, sat, d, "Fraction")
        wet_scale = one_minus(b, mul(b, wet, b.const(0.5)))
        o1 = b.OUT("Color", 0)
        link(b, mul(b, d, wet_scale), o1)
        o2 = b.OUT("Roughness_Scale", 1)
        link(b, wet_scale, o2)
        # Char_RimIntensity 已进 MPC，风格化边缘光留给后续 NPR 线，不进 PBR 母材质。
        b.finish()
    return built


def _ensure_asset(path, cls, factory, built, new_group=None):
    """返回 True=新建成功 / False=已存在需跳过；FORCE 时删除旧资产重建。"""
    eal = unreal.EditorAssetLibrary
    if eal.does_asset_exist(path):
        if not FORCE:
            unreal.log("[PBR] SKIP %s" % path)
            return False
        # 无头编辑器里 delete+create 会被 in-memory 包卡住（already exists），改为就地清图重建。
        a = eal.load_asset(path)
        mel = unreal.MaterialEditingLibrary
        if isinstance(a, unreal.Material):
            mel.delete_all_material_expressions(a)
        elif isinstance(a, unreal.MaterialFunction):
            mel.delete_all_material_expressions_in_function(a)
        built.append(path)
        unreal.log("[PBR] REBUILD %s" % path)
        return True
    a = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        path.rsplit("/", 1)[1], path.rsplit("/", 1)[0], cls, factory)
    if a is None:
        raise RuntimeError("create asset failed: " + path)
    built.append(path)
    unreal.log("[PBR] CREATE %s" % path)
    return True


def build_mpc():
    eal = unreal.EditorAssetLibrary
    if eal.does_asset_exist(MPC_PATH):
        if not FORCE:
            unreal.log("[PBR] SKIP " + MPC_PATH)
            return
        mpc = eal.load_asset(MPC_PATH)
    else:
        mpc = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "MPC_Character_Global", COLLECTION, unreal.MaterialParameterCollection,
            unreal.MaterialParameterCollectionFactoryNew())
    if mpc is None:
        raise RuntimeError("MPC create failed")
    params = []
    for k in MPC_NAMES:
        p = unreal.CollectionScalarParameter()
        p.set_editor_property("parameter_name", k)
        p.set_editor_property("default_value", MPC_DEFAULTS[k])
        params.append(p)
    mpc.set_editor_property("scalar_parameters", params)
    eal.save_loaded_asset(mpc)
    unreal.log("[PBR] CREATE " + MPC_PATH)


def build_profiles():
    """两支 SSP：肤色差异只在 MI 里 Override，不触发重编译。"""
    out = {}
    presets = {
        "SSP_Skin_Warm": {"albedo": (1.0, 0.72, 0.55), "mfp": (1.0, 0.42, 0.22),
                          "falloff": (1.0, 0.62, 0.45), "mfp_dist": 1.2, "radius": 1.2},
        "SSP_Skin_Cool": {"albedo": (0.86, 0.72, 0.70), "mfp": (0.9, 0.45, 0.35),
                          "falloff": (0.9, 0.65, 0.62), "mfp_dist": 1.0, "radius": 1.0},
    }

    def color(c):
        return unreal.LinearColor(r=c[0], g=c[1], b=c[2], a=1)

    for name, cfg in presets.items():
        path = PROFILE + "/" + name
        if _ensure_asset(path, unreal.SubsurfaceProfile, unreal.SubsurfaceProfileFactory(), []):
            p = unreal.EditorAssetLibrary.load_asset(path)
            st = p.get_editor_property("settings")
            # 5.8 默认 Burley：surface_albedo / mean_free_path_* 生效；旧字段一并写便于回退。
            for field, val in (
                ("surface_albedo", color(cfg["albedo"])),
                ("mean_free_path_color", color(cfg["mfp"])),
                ("mean_free_path_distance", cfg["mfp_dist"]),
                ("subsurface_color", color(cfg["albedo"])),
                ("falloff_color", color(cfg["falloff"])),
                ("scatter_radius", cfg["radius"]),
            ):
                try:
                    st.set_editor_property(field, val)
                except Exception as e:
                    unreal.log_warning("[PBR] SSP field %s skipped: %s" % (field, e))
            p.set_editor_property("settings", st)
            unreal.EditorAssetLibrary.save_loaded_asset(p)
        out[name] = unreal.EditorAssetLibrary.load_asset(path)
    return out


def _new_master(name, shading, blend, two_sided=False, lighting=None, profile=None):
    path = MASTER + "/" + name
    created = _ensure_asset(path, unreal.Material, unreal.MaterialFactoryNew(), [])
    if not created:
        return None, path
    m = unreal.EditorAssetLibrary.load_asset(path)
    m.set_editor_property("shading_model", shading)
    m.set_editor_property("blend_mode", blend)
    m.set_editor_property("two_sided", two_sided)
    m.set_editor_property("used_with_skeletal_mesh", True)
    if lighting is not None:
        m.set_editor_property("translucency_lighting_mode", lighting)
    if profile is not None:
        m.set_editor_property("subsurface_profile", profile)
    return MB(m), path


def build_surface():
    b, path = _new_master("M_Character_Surface", unreal.MaterialShadingModel.MSM_DEFAULT_LIT,
                          unreal.BlendMode.BLEND_OPAQUE)
    if b is None:
        return
    uvp = b.S("UV_Tiling", 1.0, "01_Base", 0)
    uvo = b.V("UV_Offset", (0, 0, 0, 0), "01_Base", 1)
    uvs = uv_of(b)
    link(b, uvp, uvs, "Tiling")
    link(b, uvo, uvs, "Offset")

    base = b.T("BaseColor", "01_Base", 2)
    b.L(uvs, "UV", base, "UVs")
    tint = b.V("BaseColor_Tint", group="01_Base", sort=3)
    c = mul(b, base, tint, "RGB")
    g = global_block(b, c)

    masks = masks_block(b)
    rough = b.C(FUNC + "/MF_Character_RoughnessRemap")
    b.L(masks, "Roughness", rough, "Roughness")
    r = mulx(b, rough, "Roughness", g, "Roughness_Scale")
    b.P(r, "", _MP.MP_ROUGHNESS)

    met = mul(b, masks, b.S("Metallic_Mult", 0.0, "02_Masks", 20), "Metallic")
    clamp = b.node(unreal.MaterialExpressionClamp)
    link(b, met, clamp, "")
    b.P(clamp, "", _MP.MP_METALLIC)

    ao = lerp(b, b.const(1.0), masks, b.S("AO_Strength", 1.0, "02_Masks", 21), "", "AO")
    b.P(ao, "", _MP.MP_AMBIENT_OCCLUSION)

    n = normal_block(b, uvs, "Normal", "Use_DetailNormal", "DetailNormal",
                     "Detail_Tiling", "Detail_Strength", "Detail_FadeDistance", "Normal_Strength")
    b.P(n, "", _MP.MP_NORMAL)

    tmask = b.T("Tint_Mask", "05_Tint", 51, "SAMPLERTYPE_LINEAR_COLOR")
    b.L(uvs, "UV", tmask, "UVs")
    tintfn = b.C(FUNC + "/MF_Character_TintByMask")
    link(b, g, tintfn, "BaseColor")
    b.L(tmask, "RGB", tintfn, "TintMask")
    switch_tint = sw(b, b.SW("Use_ColorTint", False, "05_Tint", 50), tintfn, g, "Color", "Color")
    b.P(switch_tint, "", _MP.MP_BASE_COLOR)

    emis = b.T("Emissive", "06_Emissive", 61)
    b.L(uvs, "UV", emis, "UVs")
    ec = mul(b, mul(b, emis, b.V("Emissive_Color", group="06_Emissive", sort=62), "RGB"),
             b.S("Emissive_Intensity", 1.0, "06_Emissive", 63))
    sw_e = sw(b, b.SW("Use_Emissive", False, "06_Emissive", 60), ec, b.const(0.0))
    b.P(sw_e, "", _MP.MP_EMISSIVE_COLOR)

    sw_o = sw(b, b.SW("Use_OpacityMask", False, "07_Opacity", 70), masks, b.const(1.0), "Alpha")
    b.P(sw_o, "", _MP.MP_OPACITY_MASK)
    b.finish()


def build_skin(ssp):
    b, path = _new_master("M_Character_Skin", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE,
                          unreal.BlendMode.BLEND_OPAQUE, profile=ssp.get("SSP_Skin_Warm"))
    if b is None:
        return
    uvs = b.node(unreal.MaterialExpressionTextureCoordinate)
    base = b.T("BaseColor", "01_Base", 0)
    link(b, uvs, base, "UVs")
    c = mul(b, base, b.V("BaseColor_Tint", group="01_Base", sort=1), "RGB")
    g = global_block(b, c)
    b.P(g, "Color", _MP.MP_BASE_COLOR)

    masks = masks_block(b)
    remap = b.C(FUNC + "/MF_Character_RoughnessRemap")
    b.L(masks, "Roughness", remap, "Roughness")
    r = mulx(b, remap, "Roughness", g, "Roughness_Scale")
    b.P(r, "", _MP.MP_ROUGHNESS)
    b.P(b.S("Specular", 0.35, "02_Masks", 24), "", _MP.MP_SPECULAR)
    ao = lerp(b, b.const(1.0), masks, b.S("AO_Strength", 1.0, "02_Masks", 21), "", "AO")
    b.P(ao, "", _MP.MP_AMBIENT_OCCLUSION)

    n = normal_block(b, uvs, "Normal", "Use_MicroDetail", "MicroDetail_Normal",
                     "MicroDetail_Tiling", "MicroDetail_Strength", "MicroDetail_FadeDistance",
                     "Normal_Strength", strength_group="03_Normal")
    b.P(n, "", _MP.MP_NORMAL)
    b.P(b.S("SSS_Strength", 1.0, "05_SSS", 50), "", _MP.MP_OPACITY)
    b.finish()


def build_hair():
    b, path = _new_master("M_Character_Hair", unreal.MaterialShadingModel.MSM_HAIR,
                          unreal.BlendMode.BLEND_MASKED, two_sided=True)
    if b is None:
        return
    uvs = b.node(unreal.MaterialExpressionTextureCoordinate)
    color = b.T("Color", "01_Color", 0)
    link(b, uvs, color, "UVs")
    rt = dot_channel(b, color, b.V("RootTip_Channel", (0, 0, 0, 1), "01_Color", 3))
    tip = lerp(b, b.V("Root_Color", (0.5, 0.28, 0.12, 1), "01_Color", 1),
               b.V("Tip_Color", (0.9, 0.7, 0.35, 1), "01_Color", 2), rt)
    b.P(mul(b, color, tip, "RGB"), "", _MP.MP_BASE_COLOR)

    opacity = mul(b, color, b.S("Opacity", 1.0, "02_Shape", 10), "A")
    clipped = b.node(unreal.MaterialExpressionSubtract)
    link(b, opacity, clipped, "A")
    link(b, b.S("Opacity_Clip", 0.0, "02_Shape", 11), clipped, "B")
    dither = b.C("/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA")
    link(b, clipped, dither, "Alpha Threshold")
    use_dither = b.SW("Use_Dither", True, "02_Shape", 12)
    mask = sw(b, use_dither, dither, clipped, "Result")
    b.P(mask, "", _MP.MP_OPACITY_MASK)

    # UE5.8：Hair 的 Scatter/Tangent 复用 Metallic/Normal 引脚；Backlit 无 Python 枚举（MP_CustomData0），暂不接线。
    b.P(b.S("Scatter", 0.2, "03_Shading", 30), "", _MP.MP_METALLIC)
    b.P(b.S("Specular", 0.5, "03_Shading", 31), "", _MP.MP_SPECULAR)
    b.P(b.S("Roughness", 0.6, "03_Shading", 32), "", _MP.MP_ROUGHNESS)

    flow = b.T("Tangent_Map", "04_Tangent", 41, "SAMPLERTYPE_NORMAL")
    link(b, uvs, flow, "UVs")
    tangent = mul(b, flow, b.const(2.0), "RGB")
    sub = b.node(unreal.MaterialExpressionSubtract)
    link(b, tangent, sub, "A")
    link(b, b.v3(1, 1, 1), sub, "B")
    vertex = getattr(unreal, "MaterialExpressionVertexTangent", unreal.MaterialExpressionConstant3Vector)
    vt = b.node(vertex, **({} if vertex is unreal.MaterialExpressionConstant3Vector else {}))
    if vertex is unreal.MaterialExpressionConstant3Vector:
        vt.set_editor_property("constant", unreal.LinearColor(r=0, g=1, b=0, a=1))
    use_flow = b.SW("Use_FlowMap", False, "04_Tangent", 40)
    b.P(normalize(b, sw(b, use_flow, sub, vt)), "", _MP.MP_NORMAL)
    b.finish()


def build_eye():
    """T5 采用 Paragon 眼球 + Default Lit 简化方案（方案二，避免两套并存）。"""
    b, path = _new_master("M_Character_Eye", unreal.MaterialShadingModel.MSM_DEFAULT_LIT,
                          unreal.BlendMode.BLEND_OPAQUE)
    if b is None:
        return
    uv = b.node(unreal.MaterialExpressionTextureCoordinate)
    d = b.node(unreal.MaterialExpressionDistance)
    link(b, uv, d, "A")
    link(b, b.node(unreal.MaterialExpressionConstant2Vector, r=0.5, g=0.5), d, "B")
    iris = one_minus(b, mul(b, d, b.S("Iris_Size", 0.22, "01_Base", 2)))
    c = lerp(b, b.V("Sclera_Color", (0.92, 0.92, 0.9, 1), "01_Base", 0),
             b.V("Iris_Color", (0.12, 0.22, 0.32, 1), "01_Base", 1), iris)
    b.P(c, "", _MP.MP_BASE_COLOR)
    b.P(b.S("Roughness", 0.12, "02_Shading", 10), "", _MP.MP_ROUGHNESS)
    sw_e = sw(b, b.SW("Use_Emissive", False, "02_Shading", 11),
              mul(b, b.V("Iris_Color"), b.const(0.2)), b.const(0.0))
    b.P(sw_e, "", _MP.MP_EMISSIVE_COLOR)
    b.finish()


def build_translucent():
    b, path = _new_master("M_Character_Translucent", unreal.MaterialShadingModel.MSM_THIN_TRANSLUCENT,
                          unreal.BlendMode.BLEND_TRANSLUCENT,
                          lighting=_enum(unreal.TranslucencyLightingMode,
                                         "TLM_SURFACE_PER_PIXEL_LIGHTING",
                                         "TLM_SURFACE_PERPIXEL_LIGHTING"))
    if b is None:
        return
    trans = b.V("Transmittance_Color", (0.82, 0.87, 0.92, 1), "01_Base", 0)
    b.P(trans, "", _MP.MP_BASE_COLOR)
    tt = b.node(unreal.MaterialExpressionThinTranslucentMaterialOutput)
    link(b, trans, tt, "")

    fres = b.node(unreal.MaterialExpressionFresnel, exponent=4.0, base_reflect_fraction=0.04)
    op = b.node(unreal.MaterialExpressionAdd)
    link(b, b.S("Opacity", 0.3, "02_Opacity", 10), op, "A")
    link(b, mul(b, fres, b.S("Fresnel_Opacity_Boost", 0.6, "02_Opacity", 11)), op, "B")
    clamp = b.node(unreal.MaterialExpressionClamp)
    link(b, op, clamp, "")
    b.P(clamp, "", _MP.MP_OPACITY)
    b.P(b.S("Roughness", 0.05, "03_Surface", 20), "", _MP.MP_ROUGHNESS)
    default_normal = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal.DefaultNormal")
    if default_normal:
        n = b.T("Normal", "03_Surface", 21, "SAMPLERTYPE_NORMAL", default_normal)
        b.P(n, "", _MP.MP_NORMAL)
    b.finish()


def build_presets():
    """第一层实例：风格只改这里，角色 MI 只填贴图。"""
    values = {
        "MI_Preset_Metal": {"Roughness_Min": 0.15, "Roughness_Max": 0.45,
                            "Metallic_Mult": 1.0, "AO_Strength": 1.0},
        "MI_Preset_Leather": {"Roughness_Min": 0.45, "Roughness_Max": 0.8,
                              "Metallic_Mult": 0.0, "AO_Strength": 0.9},
        "MI_Preset_Fabric": {"Roughness_Min": 0.7, "Roughness_Max": 0.95,
                             "Metallic_Mult": 0.0, "AO_Strength": 0.8},
    }
    parent = unreal.EditorAssetLibrary.load_asset(MASTER + "/M_Character_Surface")
    if parent is None:
        unreal.log_warning("[PBR] Surface master missing, presets skipped")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    for name, params in values.items():
        path = PRESET + "/" + name
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            unreal.log("[PBR] SKIP " + path)
            continue
        mi = at.create_asset(name, PRESET, unreal.MaterialInstanceConstant,
                             unreal.MaterialInstanceConstantFactoryNew())
        unreal.MaterialEditingLibrary.set_material_instance_parent(mi, parent)
        for k, v in params.items():
            unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(mi, k, v)
        unreal.MaterialEditingLibrary.update_material_instance(mi)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        unreal.log("[PBR] CREATE " + path)


def verify():
    eal = unreal.EditorAssetLibrary
    mel = unreal.MaterialEditingLibrary
    expected = [FUNC + "/MF_Character_" + s for s in
                ("UV", "UnpackMasks", "DetailNormal", "TintByMask", "RoughnessRemap", "Global")]
    expected += [MASTER + "/M_Character_" + s for s in
                 ("Surface", "Skin", "Hair", "Eye", "Translucent")]
    expected += [MPC_PATH, PROFILE + "/SSP_Skin_Warm", PROFILE + "/SSP_Skin_Cool"]
    expected += [PRESET + "/MI_Preset_" + s for s in ("Metal", "Leather", "Fabric")]
    missing = [p for p in expected if not eal.does_asset_exist(p)]
    unreal.log("[PBR] assets expected=%d missing=%s" % (len(expected), missing))
    for p in expected:
        a = eal.load_asset(p)
        if isinstance(a, unreal.Material):
            st = mel.get_statistics(a)
            unreal.log("[PBR] STAT %s v=%d p=%d" %
                       (p, st.num_vertex_shader_instructions, st.num_pixel_shader_instructions))
        if isinstance(a, unreal.MaterialFunction):
            unreal.log("[PBR] FUNC %s nodes=%d" % (p, len(mel.get_material_function_expressions(a))))
    if missing:
        raise RuntimeError("PBR build missing assets: %s" % missing)


def main():
    for d in DIRS:
        unreal.EditorAssetLibrary.make_directory(d)
    build_mpc()
    build_functions()
    ssp = build_profiles()
    build_surface()
    build_skin(ssp)
    build_hair()
    build_eye()
    build_translucent()
    build_presets()
    verify()
    unreal.log("[PBR] DONE")


main()
