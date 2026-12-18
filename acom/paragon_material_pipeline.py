# -*- coding: utf-8 -*-
"""角色材质标准管线（Paragon Golden Reference）——以后所有导入模型的统一入口。

设计依据（Epic 官方 Paragon 5 角色实测 2026-11-17，见 Docs/3D角色动画/PBR/）：
  · 母材质 + MIC 实例分层：官方 M_Phase_body_head(Parent) → MIC_Phase_body_head，
    实例只覆盖参数值，不改节点。→ 本管线用 M_TPL_PBR / M_TPL_NPR + MIC。
  · 打包贴图 + 统一调色：官方 Skin Texture RGBA / FadeMask / BaseColortint / ScaleNormal。
    → 本管线迁移 Diffuse/Normal/Emissive → BaseColor/Normal/Emissive，tint 走参数。
  · usage flag：官方 Skeletal/Morph 材质必勾。→ 本管线设 used_with_* 防白模。
  · 分部件语义：皮肤/眼/牙 → PBR 保质感，头发/服装 → NPR 卡通（MV 混合风格）。
  · 借鉴结构，不照搬节点复杂度：官方 Damage/HitFlash/FadeOut 是游戏交互参数，
    MV 渲染用不到，不引入。

三种用法：
  1) 单/多模型（环境变量 PP_TARGETS，逗号分隔 UE 路径）：
       set PP_TARGETS=/Game/CC5/Tifa_ARP/Tifa_ARP
       acom_pp.bat
  2) 目录批量（PP_SCAN_DIR）：扫描目录下所有 SkeletalMesh/StaticMesh：
       set PP_SCAN_DIR=/Game/CC5
       acom_pp.bat
  3) 导入链挂钩（在 import_cc5.py 导入后一行调用，见 hook_import_example）：
       import paragon_material_pipeline as pmp
       pmp.upgrade(dest_paths)

通用开关：
  PP_DRY_RUN=1        只预览不改
  PP_STYLE=mixed|pbr|npr   （默认 mixed）
  PP_NO_USAGE=1       跳过 usage flag 设置（母材质已设过时加速）

报告：Saved/MV/Log/paragon_material_pipeline.log（含每槽分类/贴图/结果）
"""
import os
import sys
import unreal

MARK = '===ACOM_PMP==='
def log(s): print(MARK + ' ' + str(s))

try:
    _ACOM = os.path.dirname(os.path.abspath(__file__))
except NameError:  # ExecCmds py exec(open(...)) 场景无 __file__
    _ACOM = os.environ.get("MV_ACOM_DIR", "")
if _ACOM and _ACOM not in sys.path:
    sys.path.insert(0, _ACOM)

eal = unreal.EditorAssetLibrary

STYLE = os.environ.get('PP_STYLE', 'mixed').strip().lower()
DRY = os.environ.get('PP_DRY_RUN', '') == '1'
NO_USAGE = os.environ.get('PP_NO_USAGE', '') == '1'


def upgrade(asset_paths, style=None, dry=None):
    """核心 API：按 Paragon 标准升级一组 mesh 资产。返回 (成功数, 总数)。"""
    style = style or STYLE
    dry = DRY if dry is None else dry
    paths = [p.split('.')[0] for p in asset_paths if p]
    log('upgrade style=%s dry=%s targets=%d' % (style, dry, len(paths)))
    if not paths:
        log('WARN 空目标列表')
        return 0, 0
    # 必须先设守护再 import：否则 fix_model_materials 加载时会触发其模块级 main()
    os.environ['FMM_NO_AUTORUN'] = '1'
    import fix_model_materials as fmm
    n = fmm.upgrade_assets(paths, style=style, dry=dry)
    log('RESULT %d/%d upgraded' % (n, len(paths)))
    return n, len(paths)


def scan_dir(ue_dir, recursive=True):
    """扫描目录下所有 SkeletalMesh / StaticMesh 资产路径。"""
    out = []
    for ad in eal.list_asset_data(ue_dir, recursive=recursive):
        pn = str(ad.package_name)
        try:
            cls = str(ad.asset_class)
        except Exception:
            cls = ''
        if cls in ('SkeletalMesh', 'StaticMesh', 'SkeletalMeshAsset', 'StaticMesh'):
            out.append(pn)
    log('scan %s -> %d meshes' % (ue_dir, len(out)))
    return out


def hook_import_example(dest_paths):
    """给 import_cc5.py 用的挂钩示例（不自动执行）。

    在 import_cc5.py 的导入循环之后加：
        try:
            import sys; sys.path.insert(0, r'<工程根>/Scripts/ACOM')
            import paragon_material_pipeline as pmp
            pmp.upgrade([d for d in imported_mesh_paths])
        except Exception as e:
            log('材质升级挂钩失败(不影响导入): %r' % e)
    """
    return upgrade(dest_paths)


def main():
    log('=' * 60)
    log('Paragon Material Pipeline  STYLE=%s DRY=%s NO_USAGE=%s' % (STYLE, DRY, NO_USAGE))
    targets_env = os.environ.get('PP_TARGETS', '').strip()
    scan_dir_env = os.environ.get('PP_SCAN_DIR', '').strip()
    if targets_env:
        targets = [x.strip() for x in targets_env.split(',') if x.strip()]
    elif scan_dir_env:
        targets = scan_dir(scan_dir_env)
    else:
        log('无输入。设置 PP_TARGETS 或 PP_SCAN_DIR')
        return
    if not targets:
        log('WARN 未找到目标资产')
        return
    upgrade(targets)
    log('DONE')


# 作为工具直接运行时执行；被 import 作挂钩时不触发
if os.environ.get('PMP_NO_AUTORUN', '') != '1':
    main()
