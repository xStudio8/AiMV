# -*- coding: utf-8 -*-
"""PBR/NPR 自动材质指派核心模块（第2、1步共用）。

功能：
  1. ensure_masters()  —— 确保 3 个母材质存在（调用 build_material_templates 逻辑）
  2. classify()        —— 按资产名/路径判定 PBR 还是 NPR
  3. assign_to_assets()—— 为核心网格资产生成 MIC 并指派

规则（可配置）：
  NPR 关键词：目/瞳/白/涙/eye/face/outline/toon/hair 等二次元部件
  PBR：其余（身体/服装/道具/场景）

MIC 命名：MI_[资产名]_[PBR|NPR]，放 /Game/MV/MaterialTemplates/Instances/
幂等：MIC 已存在则复用；母材质缺失时回退到引擎默认 /Engine/EngineMaterials/WorldGridMaterial。
"""
import os
import unreal

TPL = '/Game/MV/MaterialTemplates'
INS = TPL + '/Instances'
MARKER = '===ACOM_MA==='
def log(s): print(MARKER + ' ' + str(s))

NPR_KEYWORDS = ('目', '瞳', '白', '涙', 'hl', 'eye', 'face', 'hair', 'outline', 'toon', '眉毛', '口')
PBR_MASTER = TPL + '/M_TPL_PBR'
NPR_MASTER = TPL + '/M_TPL_NPR'


def classify(asset_name):
    low = asset_name.lower()
    if any(k in low for k in NPR_KEYWORDS):
        return 'NPR'
    return 'PBR'


def ensure_instances_dir():
    unreal.EditorAssetLibrary.make_directory(INS)


def get_master(kind):
    eal = unreal.EditorAssetLibrary
    p = NPR_MASTER if kind == 'NPR' else PBR_MASTER
    m = eal.load_asset(p)
    if not m:
        log('WARN 母材质缺失 %s, 回退默认材质' % p)
        m = eal.load_asset('/Engine/EngineMaterials/WorldGridMaterial')
    return m


def assign_one(asset_path, kind=None):
    """给单个静态网格/骨骼网格资产的所有材质槽指派 MIC。返回 (ok, mic_path)。"""
    eal = unreal.EditorAssetLibrary
    obj = eal.load_asset(asset_path)
    if not obj:
        return False, 'load fail'
    if not isinstance(obj, (unreal.StaticMesh, unreal.SkeletalMesh)):
        return False, 'not mesh'

    name = str(obj.get_name())
    kind = kind or classify(name)
    parent = get_master(kind)
    if not parent:
        return False, 'no master'

    at = unreal.AssetToolsHelpers.get_asset_tools()
    mic_path = '%s/MI_%s_%s' % (INS, name.replace('-', '_'), kind)
    mic = eal.load_asset(mic_path)
    if not mic:
        mic = at.create_asset('MI_%s_%s' % (name.replace('-', '_'), kind), INS,
                              unreal.MaterialInstanceConstant,
                              unreal.MaterialInstanceConstantFactoryNew())
    try:
        unreal.MaterialEditingLibrary.set_material_instance_parent(mic, parent)
    except Exception as e:
        log('  set parent err ' + str(e)[:60])
        return False, str(e)[:60]

    # 尝试从资产同目录/贴图库找 BaseColor 贴图
    tex = None
    tex_candidates = [
        '/Game/MV/_AnimProbe2/T_%s' % name,
        '/Game/MV/MaterialTemplates/T_%s' % name,
    ]
    for tp in tex_candidates:
        t = eal.load_asset(tp)
        if t and isinstance(t, unreal.Texture2D):
            tex = t
            break
    if tex:
        try:
            unreal.MaterialEditingLibrary.set_texture_parameter_value(mic, 'BaseColor', tex)
        except Exception:
            pass
    eal.save_asset(mic_path, only_if_is_dirty=False)

    # 资产级材质指派：
    # SkeletalMesh.materials / StaticMesh.static_materials 是结构体数组
    # （SkeletalMaterial / StaticMaterial），须改每个结构体的 material_interface
    # 字段后整体写回。set_material() 是组件 API，资产级不可直接调。
    cls = obj.get_class().get_name()
    prop = 'materials' if cls == 'SkeletalMesh' else 'static_materials'
    try:
        mats = obj.get_editor_property(prop)
    except Exception as e:
        return False, 'read %s err %s' % (prop, str(e)[:50])
    if not mats:
        return False, 'no material slots'
    # 关键：UE Python 的结构体数组元素是按值返回的临时副本，
    # 改原列表 mats 里的元素不会生效，必须收集到新列表整体写回。
    newmats = []
    for m in mats:
        m.set_editor_property('material_interface', mic)
        newmats.append(m)
    try:
        obj.set_editor_property(prop, newmats)
    except Exception as e:
        return False, 'write %s err %s' % (prop, str(e)[:50])
    # 写回后读回校验，防止"日志成功但内存没变"
    after = obj.get_editor_property(prop)
    got = set()
    for m in after:
        mi = m.get_editor_property('material_interface')
        got.add(mi.get_name() if mi else 'None')
    expect = {mic.get_name()}
    if got != expect:
        return False, 'verify mismatch got=%s expect=%s' % (sorted(got), sorted(expect))
    eal.save_asset(asset_path, only_if_is_dirty=False)
    log('  assigned %d slots via %s.material_interface' % (len(newmats), prop))
    return True, mic_path


def assign_to_assets(asset_paths, kind=None):
    ensure_instances_dir()
    ok = 0
    for p in asset_paths:
        success, detail = assign_one(p, kind)
        log('%s -> %s (%s)' % (p, 'OK' if success else 'FAIL', detail))
        if success:
            ok += 1
    log('SUMMARY %d/%d assigned' % (ok, len(asset_paths)))
    return ok
