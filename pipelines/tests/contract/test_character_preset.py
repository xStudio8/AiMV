# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.character_preset import (  # noqa: E402
    SCHEMA_VERSION, CharacterPreset, PresetError, load_character_preset,
    validate_character_preset, write_character_preset,
)


def _preset(**kw):
    base = dict(preset_id="rainbow", version=SCHEMA_VERSION, source="metahuman",
                base_asset="/Game/Characters/NPR/Fritia/Fritia",
                face={}, body={}, outfit={}, groom=(), materials=(), slots=(),
                provenance={}, preset_sha256="")
    base.update(kw)
    return CharacterPreset(**base)


class TestCharacterPreset(unittest.TestCase):
    def test_valid_seeds_have_no_problems(self):
        for song in ("彩虹节拍", "秦王破阵歌", "青云之恋", "最初的翅膀"):
            path = os.path.join(_MV, "asset", "config", "character_presets", song + ".json")
            with self.subTest(song=song):
                self.assertEqual(
                    validate_character_preset(load_character_preset(path)), [])

    def test_bad_version_is_rejected(self):
        problems = validate_character_preset(_preset(version=99))
        self.assertTrue(any("version" in p for p in problems))
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "preset.json")
            with self.assertRaises(PresetError):
                write_character_preset(_preset(version=99), path)

    def test_roundtrip_preserves_fields(self):
        p = _preset(body={"morphs": {"jawWidth": 0.15}},
                    groom=("hair_a",), materials=("mat_skin",), slots=("body",))
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "preset.json")
            write_character_preset(p, path)
            self.assertEqual(load_character_preset(path), p)


if __name__ == "__main__":
    unittest.main()
