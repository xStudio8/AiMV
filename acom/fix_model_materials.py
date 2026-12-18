# -*- coding: utf-8 -*-
"""统一材质修复器：把 CC5 角色从 FBX Phong / WorldGrid 升级为 PBR/NPR 模板材质。

修复对象（修复的问题）：
  1. Tifa_ARP：1 槽 = WorldGridMaterial（棋盘格）→ 按语义建 PBR/NPR MIC 并指派
  2. CC3_Base_Plus / SourMiku_ARP / Miku_ARP：FBXLegacyPhongSurfaceMaterial（Phong，
     BaseColor 链路不输出贴图色 → 白模/黑屏）→ 迁移贴图到 M_TPL_PBR / M_TPL_NPR 实例
  3. 母材质补 usage flag（used_with_skeletal_mesh / used_with_morph_targets），
     避免 -game / MRQ 下回退 DefaultMaterial（白模）
  4. 结构体数组用新列表整体写回（UE Python 元素按值返回，改原列表不生效）

风格策略（默认混合，可环境变量覆盖 FIX_STYLE=pbr|npr|mixed）：
  mixed（默认）：皮肤/眼睛/牙齿/角膜 → PBR（保留质感）；头发/服装/其他 → NPR（卡通）
  pbr / npr    ：全部走单一母材质

贴图迁移：旧 Phong 的 DiffuseColorMap/NormalMap/EmissiveColorMap/OpacityMaskMap
  → M_TPL_PBR 的 BaseColor/Normal/EmissiveColor（Param2D）；NPR 走 BaseColor。
  OpacityMask 若母材质无对应参数则跳过（本模板未接 Opacity，透明部件后续单独处理）。

安全：
  - 幂等：MIC 已存在复用；母材质缺失则 FAIL 不回退 WorldGrid
  - 可回退：不改任何旧资产，只新增 MIC + 改 mesh 材质槽；原 Phong MI 全部保留
  - DRY_RUN=1 只打印方案不改资产

运行：
  env FIX_DRY_RUN=1     （先干跑）
  env FIX_STYLE=mixed   （pbr/npr/mixed）
  env FIX_TARGETS=/Game/CC5/Tifa_ARP/Tifa_ARP,/Game/CC5/SourMiku_ARP/SourMiku_ARP
  acom_fix.bat
"""
import os
import sys
import unreal

MARK = '===ACOM_FIX==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

TPL = '/Game/MV/MaterialTemplates'
PBR_MASTER = TPL + '/M_TPL_PBR'
NPR_MASTER = TPL + '/M_TPL_NPR'
INS = TPL + '/Instances'

DEFAULT_TARGETS = [
    '/Game/CC5/Tifa_ARP/Tifa_ARP',
    '/Game/CC5/CC3_Base_Plus/CC3_Base_Plus',
    '/Game/CC5/SourMiku_ARP/SourMiku_ARP',
    '/Game/CC5/Miku_ARP/Miku_ARP',
]

STYLE = os.environ.get('FIX_STYLE', 'mixed').strip().lower()
DRY = os.environ.get('FIX_DRY_RUN', '') == '1'
_targets_env = os.environ.get('FIX_TARGETS', '').strip()
TARGETS = [x.strip() for x in _targets_env.split(',') if x.strip()] or DEFAULT_TARGETS

# 语义分类（按材质槽名匹配；中文/日文不做 lower 影响）
PBR_KEYS = ('skin', 'eye', 'teeth', 'tongue', 'cornea', 'nail', 'body',
            'face', '目', '瞳', '涙', 'hl', '眼')
# 头发：简繁两写都要覆盖（资产用繁体「髮」，MAT_GROUP 用「髪」）
NPR_KEYS = ('hair', '髪', '髮', 'dress', 'cloth', 'pants', 'skirt', 'suit',
            '白', '红', '绿', '裙', 'belt', 'shoe', 'acc', '绿光', 'red_light')

# 旧 Phong 贴图参数 → 新母材质参数名
TEX_MAP = {
    'DiffuseColorMap': 'BaseColor',
    'NormalMap': 'Normal',
    'EmissiveColorMap': 'EmissiveColor',
}


def style_for(slot_name):
    if STYLE == 'pbr':
        return 'PBR'
    if STYLE == 'npr':
        return 'NPR'
    low = slot_name.lower()
    if any(k in low for k in PBR_KEYS):
        return 'PBR'
    if any(k in low for k in NPR_KEYS):
        return 'NPR'
    return 'PBR'  # 默认 PBR（未知部件保守处理）


def read_old_textures(mi):
    """从旧材质实例读贴图参数，返回 {新参数名: 贴图对象}。"""
    out = {}
    if not isinstance(mi, unreal.MaterialInstanceConstant):
        return out
    try:
        vals = mi.get_editor_property('texture_parameter_values')
    except Exception:
        return out
    for v in vals:
        try:
            old_name = str(v.parameter_info.name)
        except Exception:
            continue
        new_name = TEX_MAP.get(old_name)
        if not new_name:
            continue
        tex = v.parameter_value
        if tex:
            out[new_name] = tex
    return out


def ensure_usage_flags(master):
    """给母材质设 skeletal/morph usage，避免 -game 渲染回退白模。"""
    if DRY:
        log('  [DRY] ensure usage flags on %s' % master.get_name())
        return True
    ok = True
    for prop in ('used_with_skeletal_mesh', 'used_with_morph_targets'):
        try:
            master.set_editor_property(prop, True)
            log('  usage %s=True' % prop)
        except Exception as e:
            log('  WARN usage %s: %s' % (prop, str(e)[:50]))
            ok = False
    try:
        mel.recompile_material(master)
    except Exception as e:
        log('  WARN recompile: %s' % str(e)[:50])
    eal.save_asset(master.get_path_name().split('.')[0], only_if_is_dirty=False)
    return ok


def ensure_mic(mesh_name, slot_name, kind, master, textures):
    """按槽位生成/复用 MIC，设置父类并迁移贴图。"""
    safe_slot = ''.join(c if c.isalnum() or c in '_-' else '_' for c in slot_name).strip('_-') or 'Slot'
    safe_mesh = ''.join(c if c.isalnum() or c in '_-' else '_' for c in mesh_name).strip('_-')
    mi_name = 'MI_%s_%s_%s' % (safe_mesh, safe_slot, kind)
    path = '%s/%s' % (INS, mi_name)
    log('  MIC %s (parent=%s, tex=%s)' % (
        mi_name, master.get_name(), [k for k in textures]))
    if DRY:
        return None

    eal.make_directory(INS)
    mi = eal.load_asset(path)
    if not mi:
        at = unreal.AssetToolsHelpers.get_asset_tools()
        mi = at.create_asset(mi_name, INS, unreal.MaterialInstanceConstant,
                             unreal.MaterialInstanceConstantFactoryNew())
        if not mi:
            log('  FAIL create MIC %s' % mi_name)
            return None
    # 复用时确保父类正确
    try:
        cur = mi.get_editor_property('parent')
        if not cur or cur.get_path_name() != master.get_path_name():
            mel.set_material_instance_parent(mi, master)
    except Exception:
        mel.set_material_instance_parent(mi, master)
    # 迁移贴图
    for pname, tex in textures.items():
        try:
            mel.set_material_instance_texture_parameter_value(mi, pname, tex)
        except Exception as e:
            log('  WARN set tex %s: %s' % (pname, str(e)[:50]))
    eal.save_asset(path, only_if_is_dirty=False)
    return mi


def fix_mesh(mesh_path, masters):
    """修复单个 mesh 的所有材质槽。"""
    obj = eal.load_asset(mesh_path)
    if not obj or not isinstance(obj, (unreal.SkeletalMesh, unreal.StaticMesh)):
        log('FAIL mesh load: %s' % mesh_path)
        return False
    mats = obj.get_editor_property('materials')
    mesh_name = obj.get_name()
    log('MESH %s slots=%d' % (mesh_name, len(mats)))
    if not mats:
        log('FAIL no slots: %s' % mesh_path)
        return False

    new_mats = []
    changed = 0
    for i, sm in enumerate(mats):
        try:
            slot = str(sm.get_editor_property('material_slot_name')) or ('Slot%d' % i)
        except Exception:
            slot = 'Slot%d' % i
        old = sm.get_editor_property('material_interface')
        old_name = old.get_name() if old else 'None'
        kind = style_for(slot)
        master = masters[kind]
        textures = read_old_textures(old)
        # 跳过已经是本模板 MIC 的槽（幂等）
        if old and isinstance(old, unreal.MaterialInstanceConstant):
            try:
                par = old.get_editor_property('parent')
                if par and par.get_path_name() in (masters['PBR'].get_path_name(),
                                                    masters['NPR'].get_path_name()):
                    log('  [%02d] %s -> SKIP(already template)' % (i, slot))
                    new = unreal.SkeletalMaterial() if isinstance(obj, unreal.SkeletalMesh) else unreal.StaticMaterial()
                    new.set_editor_property('material_slot_name', slot)
                    new.set_editor_property('material_interface', old)
                    new_mats.append(new)
                    continue
            except Exception:
                pass
        mic = ensure_mic(mesh_name, slot, kind, master, textures)
        log('  [%02d] %s (%s, parent=%s) -> %s' % (
            i, slot, old_name, master.get_name(),
            mic.get_name() if mic else 'DRY'))
        new = unreal.SkeletalMaterial() if isinstance(obj, unreal.SkeletalMesh) else unreal.StaticMaterial()
        try:
            new.set_editor_property('material_slot_name', slot)
        except Exception:
            pass
        if mic:
            new.set_editor_property('material_interface', mic)
            changed += 1
        else:
            # DRY：保留原引用占位
            new.set_editor_property('material_interface', old)
        new_mats.append(new)

    if DRY:
        log('  [DRY] would change %d/%d slots' % (changed, len(mats)))
        return True
    # 新列表整体写回 + 读回校验
    obj.set_editor_property('materials', new_mats)
    after = obj.get_editor_property('materials')
    ok = len(after) == len(new_mats)
    for j, (a, b) in enumerate(zip(after, new_mats)):
        ai = a.get_editor_property('material_interface')
        bi = b.get_editor_property('material_interface')
        if (ai.get_name() if ai else None) != (bi.get_name() if bi else None):
            log('  FAIL verify slot %d: %s != %s' % (
                j, ai.get_name() if ai else 'None', bi.get_name() if bi else 'None'))
            ok = False
    saved = eal.save_asset(mesh_path, only_if_is_dirty=False)
    log('  writeback verify=%s saved=%s changed=%d' % (ok, saved, changed))
    return ok and saved


def main():
    log('=' * 60)
    log('STYLE=%s DRY=%s TARGETS=%d' % (STYLE, DRY, len(TARGETS)))
    if STYLE not in ('pbr', 'npr', 'mixed'):
        log('FAIL bad FIX_STYLE=%s' % STYLE)
        return
    masters = {
        'PBR': eal.load_asset(PBR_MASTER),
        'NPR': eal.load_asset(NPR_MASTER),
    }
    for k, m in masters.items():
        if not m:
            log('FAIL missing master %s (%s)' % (k, PBR_MASTER if k == 'PBR' else NPR_MASTER))
            return
        if not DRY:
            ensure_usage_flags(m)
    ok_count = 0
    for t in TARGETS:
        if fix_mesh(t, masters):
            ok_count += 1
    log('SUMMARY %d/%d meshes fixed' % (ok_count, len(TARGETS)))
    log('DONE')
    return ok_count


def upgrade_assets(asset_paths, style='mixed', dry=False):
    """可复用 API：给外部导入链调用。返回成功数量。

    用法（import_cc5.py 导入后一行调用）：
        import sys; sys.path.insert(0, r'<工程根>/Scripts/ACOM')
        import fix_model_materials as fmm
        fmm.upgrade_assets([dest + '/' + name], style='mixed')
    """
    global STYLE, DRY
    STYLE, DRY = style, dry
    masters = {
        'PBR': eal.load_asset(PBR_MASTER),
        'NPR': eal.load_asset(NPR_MASTER),
    }
    for k, m in masters.items():
        if not m:
            log('FAIL missing master %s' % k)
            return 0
        if not dry:
            ensure_usage_flags(m)
    ok = 0
    for p in asset_paths:
        if fix_mesh(p, masters):
            ok += 1
    return ok


# 直接运行（bat / -ExecCmds）时才自动执行；被 import 时不触发
if os.environ.get('FMM_NO_AUTORUN', '') != '1':
    main()
