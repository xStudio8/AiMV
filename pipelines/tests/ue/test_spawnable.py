# -*- coding: utf-8 -*-
"""spawnable-only 绑定契约测试（fake unreal）。

模块功能：锁定 spawnable 创建、禁止 possessable 回退、binding key 用 to_string。
"""
import importlib
import os
import sys
import types
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


class FakeGuid:
    def __init__(self, value):
        self.value = value

    def to_string(self):
        return self.value


class FakeBinding:
    def __init__(self, guid):
        self._guid = guid
        self.name = None

    def get_editor_property(self, key):
        if key == "binding_id":
            return self._guid
        return None

    def set_name(self, name):
        self.name = name


class FakeSeqExt:
    calls = []

    @staticmethod
    def add_spawnable_from_instance(seq, actor):
        FakeSeqExt.calls.append("spawnable")
        return FakeBinding(FakeGuid(" guid-1 "))

    @staticmethod
    def add_possessable(seq, actor):
        raise AssertionError("possessable fallback is forbidden")


_fake = types.ModuleType("unreal")
_fake.MovieSceneSequenceExtensions = FakeSeqExt
_fake.log = lambda *a, **k: None
sys.modules["unreal"] = _fake

_common = types.ModuleType("ue.common")
_common.log = lambda *a, **k: None
sys.modules["ue.common"] = _common

from ue import spawnable  # noqa: E402
importlib.reload(spawnable)  # 绑定到本测试的 FakeSeqExt，避免模块缓存污染


class TestSpawnable(unittest.TestCase):
    def setUp(self):
        FakeSeqExt.calls = []

    def test_spawnable_only(self):
        binding = spawnable.spawn_actor_binding(object(), object(), "MV_Cam_Wide")
        self.assertEqual(FakeSeqExt.calls, ["spawnable"])
        self.assertEqual(binding.name, "MV_Cam_Wide")

    def test_binding_key_uses_to_string(self):
        binding = spawnable.spawn_actor_binding(object(), object())
        self.assertEqual(spawnable.binding_key(binding), " guid-1 ")


if __name__ == "__main__":
    unittest.main()
