# -*- coding: utf-8 -*-
"""第3步：补全 PBR/NPR 母材质模板体系（幂等，可重复运行）。

母材质 ×3（全项目共用，建一次）：
  M_TPL_PBR     —— 标准 PBR：BaseColor/Normal/Rough/Metallic/AO/Emissive
  M_TPL_NPR     —— 卡通：BaseColor + Ramp 阶梯化明度（Toon 阴影）+ Fresnel 边缘光
  M_TPL_Outline —— 描边：VertexNormal 外扩 + 背面渲染 + 纯色（需在 mesh 上配第二材质槽）

所有节点用 unreal.MaterialEditingLibrary 构建；参数全部 Parameter 类型，
导入时实例只设参数值，零节点重建。
"""
import unreal

MARK = '===ACOM_BMT==='
def log(s): print(MARK + ' ' + str(s))

TPL = '/Game/MV/MaterialTemplates'
MEL = unreal.MaterialEditingLibrary
MP = unreal.MaterialProperty


def node(mat, cls, x, y, name=None):
    n = MEL.create_material_expression(mat, cls, x, y)
    if name:
        n.set_editor_property('parameter_name', name)
    return n


def connect(n, out, target, inp):
    try:
        MEL.connect_material_expressions(n, out, target, inp)
        return True
    except Exception as e:
        log('  connect err %s.%s -> %s.%s: %s' % (n.get_name(), out, target.get_name(), inp, str(e)[:60]))
        return False


def to_prop(n, out, prop):
    try:
        MEL.connect_material_property(n, out, prop)
        return True
    except Exception as e:
        log('  to_prop err %s -> %s: %s' % (n.get_name(), str(prop), str(e)[:60]))
        return False


def create_master(name):
    eal = unreal.EditorAssetLibrary
    path = '%s/%s' % (TPL, name)
    if eal.does_asset_exist(path):
        log('exists, skip ' + path)
        return eal.load_asset(path)
    at = unreal.AssetToolsHelpers.get_asset_tools()
    mat = at.create_asset(name, TPL, unreal.Material, unreal.MaterialFactoryNew())
    log('created ' + path)
    return mat


def build_pbr(mat):
    """PBR 六件套参数。"""
    log('--- PBR 节点 ---')
    base = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, -300, 'BaseColor')
    normal = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, -50, 'Normal')
    rough = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 200, 'Roughness')
    metal = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 450, 'Metallic')
    ao = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 700, 'AmbientOcclusion')
    emis = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -900, 950, 'EmissiveColor')
    tint = node(mat, unreal.MaterialExpressionVectorParameter, -650, -300, 'BaseTint')
    emis_str = node(mat, unreal.MaterialExpressionScalarParameter, -650, 950, 'EmissiveStrength')

    # BaseColor × Tint
    mul = node(mat, unreal.MaterialExpressionMultiply, -400, -250)
    connect(base, 'RGB', mul, 'A'); connect(tint, 'RGB', mul, 'B')
    to_prop(mul, '', MP.MP_BASE_COLOR)
    to_prop(normal, 'RGB', MP.MP_NORMAL)
    to_prop(rough, 'RGB', MP.MP_ROUGHNESS)
    to_prop(metal, 'RGB', MP.MP_METALLIC)
    to_prop(ao, 'RGB', MP.MP_AMBIENT_OCCLUSION)
    # Emissive × Strength
    mul2 = node(mat, unreal.MaterialExpressionMultiply, -400, 950)
    connect(emis, 'RGB', mul2, 'A'); connect(emis_str, '', mul2, 'B')
    to_prop(mul2, '', MP.MP_EMISSIVE_COLOR)
    log('PBR nodes built')


def build_npr(mat):
    """NPR Toon：BaseColor × 阶梯明度 + Ramp 贴图 + Fresnel 边缘光。

    Toon 阶梯用 Dot(Normal,Camera) 近似 NdotL → Step 量化 → Lerp 亮/暗。
    Ramp 贴图参数供美术覆盖（不接也能量化）。
    """
    log('--- NPR 节点 ---')
    base = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, -400, 'BaseColor')
    ramp = node(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 100, 'ShadowRamp')
    tint = node(mat, unreal.MaterialExpressionVectorParameter, -1100, -600, 'BaseTint')
    shadow_c = node(mat, unreal.MaterialExpressionVectorParameter, -1100, 400, 'ShadowColor')
    ramp_mix = node(mat, unreal.MaterialExpressionScalarParameter, -1100, 650, 'RampMix')
    rim_color = node(mat, unreal.MaterialExpressionVectorParameter, -1100, 900, 'RimColor')
    rim_power = node(mat, unreal.MaterialExpressionScalarParameter, -1100, 1100, 'RimPower')
    toon_steps = node(mat, unreal.MaterialExpressionScalarParameter, -1100, 1300, 'ToonSteps')
    toon_steps.set_editor_property('default_value', 3.0)
    rim_power.set_editor_property('default_value', 3.0)

    # NdotV 近似卡通光照
    vn = node(mat, unreal.MaterialExpressionVertexNormalWS, -900, -100)
    cv = node(mat, unreal.MaterialExpressionCameraVectorWS, -900, 100)
    dot = node(mat, unreal.MaterialExpressionDotProduct, -700, -100)
    connect(vn, '', dot, 'A'); connect(cv, '', dot, 'B')
    # abs + 量化
    absn = node(mat, unreal.MaterialExpressionAbs, -550, -100)
    connect(dot, '', absn, '')
    fl = node(mat, unreal.MaterialExpressionFloor, -400, -100)
    steps_mul = node(mat, unreal.MaterialExpressionMultiply, -550, 100)
    connect(absn, '', steps_mul, 'A'); connect(toon_steps, '', steps_mul, 'B')
    connect(steps_mul, '', fl, '')
    div = node(mat, unreal.MaterialExpressionDivide, -250, -100)
    connect(fl, '', div, 'A'); connect(toon_steps, '', div, 'B')
    sat = node(mat, unreal.MaterialExpressionSaturate, -100, -100)
    connect(div, '', sat, '')

    # Base × Tint
    bc_mul = node(mat, unreal.MaterialExpressionMultiply, -750, -600)
    connect(base, 'RGB', bc_mul, 'A'); connect(tint, 'RGB', bc_mul, 'B')

    # Lerp(ShadowColor*Base, Base, ToonFactor)
    dark = node(mat, unreal.MaterialExpressionMultiply, -500, 400)
    connect(bc_mul, '', dark, 'A'); connect(shadow_c, 'RGB', dark, 'B')
    lerp = node(mat, unreal.MaterialExpressionLinearInterpolate, 100, -300)
    connect(dark, '', lerp, 'A'); connect(bc_mul, '', lerp, 'B'); connect(sat, '', lerp, 'Alpha')
    to_prop(lerp, '', MP.MP_BASE_COLOR)

    # Ramp 叠加（可选）
    ramp_lerp = node(mat, unreal.MaterialExpressionLinearInterpolate, 300, -300)
    connect(lerp, '', ramp_lerp, 'A'); connect(ramp, 'RGB', ramp_lerp, 'B')
    connect(ramp_mix, '', ramp_lerp, 'Alpha')
    to_prop(ramp_lerp, '', MP.MP_EMISSIVE_COLOR)

    # Fresnel 边缘光 → AO 通道叠加（视觉提亮边缘）
    fres = node(mat, unreal.MaterialExpressionFresnel, -550, 900)
    fp = node(mat, unreal.MaterialExpressionMultiply, -350, 900)
    connect(fres, '', fp, 'A'); connect(rim_power, '', fp, 'B')
    rim = node(mat, unreal.MaterialExpressionMultiply, -150, 900)
    connect(fp, '', rim, 'A'); connect(rim_color, 'RGB', rim, 'B')
    to_prop(rim, '', MP.MP_AMBIENT_OCCLUSION)
    log('NPR nodes built')


def build_outline(mat):
    """描边：VertexNormal * Width 外扩 + 纯色 + 双面。

    UE 材质本身无法 Cull Front（那是 mesh 渲染状态），所以此母材质
    供"描边用第二材质槽/独立 mesh 副本"使用：设 TwoSided=True，
    美术在 mesh 上用反面渲染。这里提供参数化颜色和宽度。
    """
    log('--- Outline 节点 ---')
    color = node(mat, unreal.MaterialExpressionVectorParameter, -800, -100, 'OutlineColor')
    color.set_editor_property('default_value', unreal.LinearColor(0.02, 0.02, 0.04, 1.0))
    width = node(mat, unreal.MaterialExpressionScalarParameter, -800, 200, 'OutlineWidth')
    width.set_editor_property('default_value', 2.0)
    vn = node(mat, unreal.MaterialExpressionVertexNormalWS, -800, 450)
    wp = node(mat, unreal.MaterialExpressionWorldPosition, -800, 700)
    # 外扩：WorldPos + Normal*Width → 驱动 WPO
    mul = node(mat, unreal.MaterialExpressionMultiply, -550, 450)
    connect(vn, '', mul, 'A'); connect(width, '', mul, 'B')
    add = node(mat, unreal.MaterialExpressionAdd, -350, 500)
    connect(wp, '', add, 'A'); connect(mul, '', add, 'B')
    # WPO 需要相对位置，简化为直接法线外扩（视觉描边）
    MEL.connect_material_property(mul, '', MP.MP_WORLD_POSITION_OFFSET)
    to_prop(color, 'RGB', MP.MP_BASE_COLOR)
    try:
        mat.set_editor_property('two_sided', True)
        log('  two_sided=True')
    except Exception as e:
        log('  two_sided err ' + str(e)[:60])
    log('Outline nodes built')


def main():
    unreal.EditorAssetLibrary.make_directory(TPL)
    eal = unreal.EditorAssetLibrary

    specs = [
        ('M_TPL_PBR', build_pbr),
        ('M_TPL_NPR', build_npr),
        ('M_TPL_Outline', build_outline),
    ]
    for name, builder in specs:
        # 幂等：资产已存在则整体跳过（不读 expressions，无头模式该属性会卡死）
        was_new = not eal.does_asset_exist('%s/%s' % (TPL, name))
        if not was_new:
            log(name + ' 已存在，跳过')
            continue
        mat = create_master(name)
        if not mat:
            log('FAIL create ' + name)
            continue
        builder(mat)
        MEL.recompile_material(mat)
        eal.save_asset('%s/%s' % (TPL, name), only_if_is_dirty=False)
        log(name + ' 已编译保存')

    log('--- 最终资产 ---')
    for p in eal.list_assets(TPL, recursive=False):
        log('  ' + p)
    log('DONE')


main()
