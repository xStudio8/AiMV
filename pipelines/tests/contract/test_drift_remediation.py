# -*- coding: utf-8 -*-
"""004 防回归测试：锁定 rainbow 生产事实源与 7 条真实音频路径。"""
import ast
import json
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.paths import PROJECT  # noqa: E402
from workflow.s01_preprod.verify_song_bindings import verify_bindings  # noqa: E402
from pipelines.batch.make_batch_configs import resolve_audio_path  # noqa: E402

CHARACTER = "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516"
ACTOR_LABEL = "SourMiku_Dance_0060-5516"
MASTER = ("/Game/MV/Sequences/rainbow/"
          "MV_Master_SourMiku_Dance_0060-5516."
          "MV_Master_SourMiku_Dance_0060-5516")
STAGE = "/Game/MV/Maps/MV_Stage_rainbow"

AUDIO_MAP = {
    "xiaoyao_jianxian": "道-仙侠/国潮抒情-逍遥.剑仙-男.wav",
    "yisheng_bulao": "道-仙侠/星河长歌/国风-一生有你，此生不老-合唱.wav",
    "xinghe_xiaoyao": "道-仙侠/国风流行-星河逍遥-女声说唱Trap.wav",
    "qiannian_zhilian": "道-仙侠/星河长歌/星河长歌-千年之恋.wav",
    "xinghui_shikong": "道-仙侠/星河长歌/星回引-时空相随.wav",
    "shuidiao_shikong": "道-仙侠/星河长歌/水调歌头·时空相随.wav",
    "shuidiao_shikong2": "道-仙侠/星河长歌/水调歌头·时空相随2.wav",
}


def _load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def _song_master():
    path = os.path.join(_MV, "workflow", "s11_render", "render_config.py")
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "SONG_MASTER" for t in node.targets):
            return ast.literal_eval(node.value)
    return {}


class TestDriftRemediation(unittest.TestCase):
    def test_rainbow_sources_align_to_production_truth(self):
        outfit = _load(os.path.join(_MV, "contract", "outfit_map.json"))["彩虹节拍"]
        self.assertEqual(outfit["char_mesh"], CHARACTER)
        self.assertEqual(outfit["actor_label"], ACTOR_LABEL)
        self.assertEqual(outfit["stage_map"], STAGE)

        preset = _load(os.path.join(_MV, "asset", "config", "character_presets", "彩虹节拍.json"))
        self.assertEqual(preset["base_asset"], CHARACTER)

        song = _load(os.path.join(_MV, "asset", "config", "rainbow", "song.json"))
        self.assertEqual(song["characters"][0]["model"], CHARACTER)
        self.assertEqual(song["characters"][0]["label"], ACTOR_LABEL)

        render = _load(os.path.join(_MV, "asset", "config", "rainbow", "render.json"))
        self.assertEqual(render["master_seq"].split(".")[0], MASTER.split(".")[0])
        self.assertEqual(_song_master()["彩虹节拍"], MASTER)

    def test_rainbow_binding_report_is_match(self):
        report = verify_bindings(mv_root=_MV, config_root=os.path.join(_MV, "asset", "config"))
        rainbow = [item for item in report["items"] if item["song_id"] == "rainbow"]
        self.assertEqual(len(rainbow), 3)
        self.assertTrue(all(item["verdict"] == "MATCH" for item in rainbow), rainbow)

    def test_production_assets_exist_on_disk(self):
        required = (
            os.path.join(PROJECT, "Content", "MV", "_AnimProbe2",
                         "SourMiku_Dance_0060-5516.uasset"),
            os.path.join(PROJECT, "Content", "MV", "Sequences", "rainbow",
                         "MV_Master_SourMiku_Dance_0060-5516.uasset"),
            os.path.join(PROJECT, "Content", "MV", "Maps", "MV_Stage_rainbow.umap"),
        )
        for path in required:
            self.assertTrue(os.path.isfile(path), path)

    def test_batch_manifest_audio_paths_exist(self):
        manifest = _load(os.path.join(_MV, "asset", "config", "_batch_manifest.json"))
        entries = {item["song_id"]: item for item in manifest["songs"]}
        self.assertEqual(set(entries), set(AUDIO_MAP))
        for song_id, relative in AUDIO_MAP.items():
            path = os.path.join(PROJECT, entries[song_id]["audio_file"])
            self.assertTrue(os.path.isfile(path), (song_id, path))
            self.assertEqual(os.path.basename(path), os.path.basename(relative))

    def test_suno_style_audio_paths_exist(self):
        for song_id, relative in AUDIO_MAP.items():
            path = os.path.join(_MV, "asset", "config", song_id, "suno_style.json")
            data = _load(path)
            self.assertTrue(os.path.isfile(os.path.join(PROJECT, data["audio_file"])),
                            (song_id, data["audio_file"]))
            self.assertEqual(os.path.basename(data["audio_file"]), os.path.basename(relative))

    def test_generator_resolves_audio_without_dead_directory(self):
        for song_id, relative in AUDIO_MAP.items():
            resolved = resolve_audio_path(relative)
            self.assertTrue(os.path.isfile(resolved), (song_id, resolved))
        generator = os.path.join(_MV, "pipelines", "batch", "make_batch_configs.py")
        with open(generator, encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("仙侠-星河长歌", source)

    def test_old_values_are_absent_from_rainbow_sources(self):
        outfit = _load(os.path.join(_MV, "contract", "outfit_map.json"))["彩虹节拍"]
        self.assertNotIn("Fritia", json.dumps(outfit, ensure_ascii=False))
        preset = _load(os.path.join(_MV, "asset", "config", "character_presets", "彩虹节拍.json"))
        self.assertNotIn("Fritia", json.dumps(preset, ensure_ascii=False))
        song = _load(os.path.join(_MV, "asset", "config", "rainbow", "song.json"))
        self.assertNotIn("Fritia", json.dumps(song, ensure_ascii=False))
        self.assertNotIn("Fritia", _song_master()["彩虹节拍"])


if __name__ == "__main__":
    unittest.main()
