# -*- coding: utf-8 -*-
"""UE handoff 导入的骨架断言测试（fake unreal）。

模块功能：锁定导入后 Skeleton 名称必须与 manifest 声明一致。
"""
import importlib
import os
import sys
import types
import unittest
from types import SimpleNamespace

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import HandoffModel  # noqa: E402

_CURRENT = {"skeleton_name": "Skeleton_A"}


class FakeAssetImportTask:
    def set_editor_property(self, key, value):
        setattr(self, key, value)

    def get_editor_property(self, key):
        return getattr(self, key, None)


class FakeAssetTools:
    def import_asset_tasks(self, tasks):
        return None


class FakeEditorAssetLibrary:
    @staticmethod
    def does_asset_exist(path):
        return True

    @staticmethod
    def load_asset(path):
        return SimpleNamespace(get_name=lambda: _CURRENT["skeleton_name"])


_fake = types.ModuleType("unreal")
_fake.AssetImportTask = FakeAssetImportTask
_fake.AssetToolsHelpers = SimpleNamespace(get_asset_tools=lambda: FakeAssetTools())
_fake.EditorAssetLibrary = FakeEditorAssetLibrary
_fake.log = lambda *a, **k: None
sys.modules["unreal"] = _fake

from ue import import_handoff  # noqa: E402
importlib.reload(import_handoff)  # 绑定到本测试的 fake unreal，避免测试模块间互相污染


def _handoff():
    return HandoffModel(
        mesh_asset="/Game/Characters/A/A",
        mesh_fbx="D:/handoff/A.fbx",
        skeleton_asset="/Game/Characters/A/Skeleton_A",
        skeleton_name="Skeleton_A",
        anim_fbx_by_id={"dance": "D:/handoff/dance.fbx"},
        textures=(),
    )


class TestImportHandoff(unittest.TestCase):
    def setUp(self):
        _CURRENT["skeleton_name"] = "Skeleton_A"

    def test_matching_skeleton_passes(self):
        result = import_handoff.import_handoff(_handoff())
        self.assertEqual(result["mesh"], "/Game/Characters/A/A")
        self.assertEqual(result["anims"]["dance"],
                         "/Game/Characters/A/Motions/dance")

    def test_mismatched_skeleton_fails(self):
        _CURRENT["skeleton_name"] = "Wrong_Skeleton"
        with self.assertRaises(RuntimeError) as cm:
            import_handoff.import_handoff(_handoff())
        self.assertIn("Skeleton 名称不一致", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
