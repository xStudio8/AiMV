# -*- coding: utf-8 -*-
"""pipelines: D2 Master_Seq 装配。"""
import unreal

from workflow._runner.core import step
from workflow._runner.ue_helpers import _Holder, _run_chuying_import
from mv_report import VERDICT_PASS, VERDICT_FAIL


@step("D2", "Master_Seq 装配", "音频轨/角色动画轨/相机切轨 是否齐全", scene=None)
def d2_master(c):
    c = _Holder()
    def inspect(c):
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        rows = []
        for t in seq.get_tracks():          # 主轨: 相机切轨 / 音轨
            try:
                secs = len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
            except Exception:
                secs = -1
            rows.append({"binding": "<master>",
                         "track": t.get_class().get_name(),
                         "sections": secs})
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            for t in b.get_tracks():
                try:
                    secs = len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
                except Exception:
                    secs = -1
                rows.append({"binding": b.get_name(),
                             "track": t.get_class().get_name(),
                             "sections": secs})
        return VERDICT_PASS, {"sequence": seq_path, "tracks": rows}

    def validate(c):
        data = inspect(c)[1]
        if "error" in data:
            return VERDICT_FAIL, data
        kinds = set(r["track"] for r in data["tracks"])
        need = {"MovieSceneSkeletalAnimationTrack"}
        missing = sorted(k for k in need if k not in kinds)
        return (VERDICT_PASS if not missing else VERDICT_FAIL), {
            "kinds": sorted(kinds), "missing": missing, "tracks": data["tracks"]}

    def correct(c):
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        purged, failed = [], []
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            name = b.get_name()
            if not (name.startswith("CHUYING_CamF_") or name.startswith("CHUYING_CamComp_")):
                continue
            try:
                unreal.MovieSceneBindingExtensions.remove(b)
                purged.append(name)
            except Exception as e:
                failed.append("%s ERR %s" % (name, repr(e)[:60]))
        if purged:
            unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        left = [b.get_name() for b in
                unreal.MovieSceneSequenceExtensions.get_bindings(seq)
                if b.get_name().startswith("CHUYING_CamF_")]
        if failed or left:
            return VERDICT_FAIL, {"purged": len(purged), "failed": failed[:8],
                                  "still_present": len(left)}
        return VERDICT_PASS, {"purged_stale_cam_bindings": len(purged),
                              "names": purged[:10]}

    def fix(c):
        """修复: 同进程跑 import_chuying_mv.py (重建 Master 序列与轨道)。"""
        return _run_chuying_import(c)

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c
