# -*- coding: utf-8 -*-
"""只读诊断：定位触发 ImagePlate::SetMaterial ensure 的坏属性轨道在哪个序列。

在【当前打开的编辑器】Output Log -> Python 标签执行：
    py exec(open(r'<MV>/acom/diag_imageplate_track.py').read())

不改任何资产，只报告命中轨道。找到后在 Sequencer UI 里选中该轨道右键删除即可。
"""
import unreal

MARK = '===ACOM_MATTRACK==='
def log(s):
    print(MARK + ' ' + str(s))

ROOT = '/Game/AnimationSample/Episodes/02_intro_beta/'

ar = unreal.AssetRegistryHelpers.get_asset_registry()
assets = ar.get_assets_by_path(ROOT, recursive=True)
seqs = []
for a in assets:
    try:
        cls = str(a.asset_class)
    except Exception:
        cls = ''
    if 'LevelSequence' in cls:
        seqs.append(a)
log('序列总数: ' + str(len(seqs)))

hits = 0
for a in seqs:
    seq = None
    try:
        seq = a.get_asset()
    except Exception:
        pass
    if not seq:
        continue

    buckets = []
    try:
        buckets.append(('MASTER', list(seq.get_master_tracks())))
    except Exception:
        pass
    for coll_name, getter in (('POSS', 'get_possessables'), ('SPAWN', 'get_spawnables')):
        try:
            binds = list(getattr(seq, getter)())
        except Exception:
            continue
        for b in binds:
            try:
                nm = str(b.get_display_name())
            except Exception:
                nm = '?'
            try:
                buckets.append((coll_name + ':' + nm, list(b.get_tracks())))
            except Exception:
                pass

    for bucket, tracks in buckets:
        for t in tracks:
            tn = t.get_class().get_name()
            pname = ''
            try:
                pname = str(t.get_editor_property('property_name'))
            except Exception:
                try:
                    pname = str(t.get_property_name())
                except Exception:
                    pass
            low = (tn + ' ' + pname).lower()
            if ('material' in low) or ('imageplate' in low) or ('mediaplate' in low):
                hits += 1
                log('HIT seq=' + str(a.asset_name) + ' | ' + bucket + ' | track=' + tn + ' | prop=' + pname)

log('命中数: ' + str(hits))
log('DONE')
