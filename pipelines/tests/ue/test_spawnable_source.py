# -*- coding: utf-8 -*-
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


def _read(rel):
    with open(os.path.join(_MV, rel), encoding="utf-8", errors="replace") as f:
        return f.read()


class TestSpawnable(unittest.TestCase):
    def test_uses_spawnable_without_possessable_fallback(self):
        text = _read("ue/spawnable.py")
        self.assertIn("add_spawnable_from_instance", text)
        self.assertNotIn("SEQX.add_possessable", text)

    def test_common_bind_character_delegates_to_spawnable(self):
        text = _read("ue/common.py")
        self.assertIn("from ue.spawnable import add_actor_binding", text)


if __name__ == "__main__":
    unittest.main()
