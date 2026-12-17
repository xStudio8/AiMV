# -*- coding: utf-8 -*-
"""CameraCut 绑定属性兼容：UE 5.8 使用 camera_binding_id。

模块功能：用假 Sequencer 对象锁定 write_camera_cuts() 的属性写入顺序，
防止旧属性名 camera_cut_binding_id 回归导致 5.8 装配失败。
"""
import os
import sys
import types
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

# 规范发现顺序里其他测试可能先注入不完整的 unreal 桩；导入期只补足两个属性，
# 导入后立刻还原，避免污染其他测试的桩。
_saved_unreal = sys.modules.get("unreal")
_bootstrap = types.ModuleType("unreal")
_bootstrap.MovieSceneSequenceExtensions = object()
_bootstrap.MovieSceneTrackExtensions = object()
sys.modules["unreal"] = _bootstrap
from ue.stages import assemble  # noqa: E402
if _saved_unreal is None:
    sys.modules.pop("unreal", None)
else:
    sys.modules["unreal"] = _saved_unreal

OID = object()


class FakeSection:
    def __init__(self):
        self.written = {}
        self.start = None
        self.end = None
        self.order = []

    def set_start_frame(self, value):
        self.start = value
        self.order.append("start")

    def set_end_frame(self, value):
        self.end = value
        self.order.append("end")

    def set_editor_property(self, name, value):
        if name != "camera_binding_id":
            raise Exception("Failed to find property '%s'" % name)
        self.written[name] = value


class FakeTrack:
    def __init__(self):
        self.sections = []


class FakeSeq:
    def __init__(self, track):
        self.track = track

    def add_track(self, _track_type):
        return self.track


class FakeSeqExt:
    def __init__(self, track):
        self.track = track

    def find_tracks_by_type(self, _seq, _track_type):
        return [self.track]


class FakeTrackExt:
    def __init__(self):
        self.added = []

    def get_sections(self, track):
        return list(track.sections)

    def remove_section(self, track, section):
        track.sections.remove(section)

    def add_section(self, track):
        section = FakeSection()
        track.sections.append(section)
        self.added.append(section)
        return section


class FakeUnreal:
    MovieSceneCameraCutTrack = object()


class TestAssembleCameraCut(unittest.TestCase):
    def test_writes_camera_binding_id_on_ue58(self):
        original_seqx = assemble.SEQX
        original_trkx = assemble.TRKX
        original_unreal = assemble.unreal
        original_binding_id = assemble.binding_id
        track = FakeTrack()
        trkx = FakeTrackExt()
        try:
            assemble.SEQX = FakeSeqExt(track)
            assemble.TRKX = trkx
            assemble.unreal = FakeUnreal
            assemble.binding_id = lambda seq, binding: OID
            plan = {"camera_cuts": [
                {"camera": "Wide", "start_frame": 0, "end_frame": 10},
                {"camera": "Close", "start_frame": 10, "end_frame": 20},
            ]}
            bindings = {
                "MV_Cam_Wide": object(),
                "MV_Cam_Close": object(),
            }
            result = assemble.write_camera_cuts(plan, FakeSeq(track), bindings)
            self.assertIs(result, track)
            self.assertEqual(len(trkx.added), 2)
            for section in trkx.added:
                self.assertIs(section.written.get("camera_binding_id"), OID)
                self.assertEqual(section.order, ["end", "start"])
            self.assertEqual([s.start for s in trkx.added], [0, 10])
            self.assertEqual([s.end for s in trkx.added], [10, 20])
        finally:
            assemble.SEQX = original_seqx
            assemble.TRKX = original_trkx
            assemble.unreal = original_unreal
            assemble.binding_id = original_binding_id

    def test_missing_camera_binding_fails_loudly(self):
        original_seqx = assemble.SEQX
        original_trkx = assemble.TRKX
        original_unreal = assemble.unreal
        track = FakeTrack()
        trkx = FakeTrackExt()
        try:
            assemble.SEQX = FakeSeqExt(track)
            assemble.TRKX = trkx
            assemble.unreal = FakeUnreal
            with self.assertRaises(RuntimeError) as ctx:
                assemble.write_camera_cuts(
                    {"camera_cuts": [{"camera": "Wide", "start_frame": 0,
                                      "end_frame": 1}]},
                    FakeSeq(track), {})
            self.assertIn("MV_Cam_Wide", str(ctx.exception))
        finally:
            assemble.SEQX = original_seqx
            assemble.TRKX = original_trkx
            assemble.unreal = original_unreal


if __name__ == "__main__":
    unittest.main()
