# -*- coding: utf-8 -*-
"""探针 v7(最终): raw_track 内容 + get_num_keys, 对比 侠客行-all 与 侠客行"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance7_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


for PATH in ["/Game/MV/Motions/侠客行/侠客行-all", "/Game/MV/Motions/侠客行/侠客行"]:
    p("=" * 60)
    anim = unreal.EditorAssetLibrary.load_asset(PATH)
    if not anim:
        p("%s NOT FOUND" % PATH)
        continue
    p("ANIM: %s" % PATH)
    try:
        p("  num_keys=%s" % unreal.AnimationLibrary.get_num_keys(anim))
    except Exception as e:
        p("  num_keys ERR: %s" % str(e)[:100])
    try:
        tn = unreal.AnimationLibrary.get_animation_track_names(anim)
        p("  notify/track names: %s" % list(tn)[:20])
    except Exception as e:
        p("  track_names ERR: %s" % str(e)[:100])
    for b in ["センター", "グルーブ", "左足", "上半身"]:
        try:
            d = unreal.AnimationLibrary.get_raw_track_data(anim, b)
            # d 可能是 RawTrackData: 看 pos/rot key 数
            try:
                nk = len(d.position_keys)
                nr = len(d.rotation_keys)
            except Exception:
                nk = nr = -1
            p("  raw %s: obj=%s pos_keys=%s rot_keys=%s" % (b, type(d).__name__, nk, nr))
            if nk and nk > 0:
                v0 = d.position_keys[0]
                vm = d.position_keys[nk // 2]
                p("      pos[0]=(%.2f,%.2f,%.2f) pos[mid]=(%.2f,%.2f,%.2f)" % (
                    v0.x, v0.y, v0.z, vm.x, vm.y, vm.z))
        except Exception as e:
            p("  raw %s ERR: %s" % (b, str(e)[:100]))
flush()
print("[ProbeDance7] done")
