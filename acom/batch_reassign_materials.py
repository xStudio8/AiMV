# -*- coding: utf-8 -*-
"""第1步：批量重套模板——扫描指定目录所有网格资产，按 PBR/NPR 规则生成 MIC 并指派。

用法（无头 bat 或 GUI 控制台）：
  环境变量 MA_SCAN_DIR=/Game/MV/_AnimProbe2  （默认）
              MA_DRY_RUN=1                   （只扫描不修改）

幂等：MIC 已存在复用；只改父类与贴图引用，不动节点。
"""
import os
import sys
import unreal

try:
    _ACOM = os.path.dirname(os.path.abspath(__file__))
except NameError:  # ExecCmds py exec(open(...)) 场景无 __file__
    _ACOM = os.environ.get("MV_ACOM_DIR", "")
if _ACOM:
    sys.path.insert(0, _ACOM)
import material_auto_assign as ma

MARKER = '===ACOM_BR==='
def log(s): print(MARKER + ' ' + str(s))


def main():
    scan = os.environ.get('MA_SCAN_DIR', '/Game/MV/_AnimProbe2')
    dry = os.environ.get('MA_DRY_RUN', '') == '1'
    eal = unreal.EditorAssetLibrary
    log('scan=%s dry=%s' % (scan, dry))

    assets = eal.list_assets(scan, recursive=True)
    meshes = []
    for p in assets:
        obj = eal.load_asset(p.split('.')[0] if '.' in p else p)
        if obj and isinstance(obj, (unreal.StaticMesh, unreal.SkeletalMesh)):
            meshes.append(p.split('.')[0])
    log('发现网格资产 %d 个' % len(meshes))

    pbr = npr = 0
    for p in meshes:
        name = os.path.basename(p)
        kind = ma.classify(name)
        if kind == 'NPR':
            npr += 1
        else:
            pbr += 1
        log('  [%s] %s' % (kind, p))
    log('分类: PBR=%d NPR=%d' % (pbr, npr))

    if dry:
        log('DRY RUN 结束，未修改')
    else:
        ma.assign_to_assets(meshes)
    log('DONE')


main()
