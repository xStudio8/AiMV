# -*- coding: utf-8 -*-
"""US2 单一入口静态契约测试：无 legacy 回退、shim 转发、阶段绑定与报告。

模块功能：用 AST/临时配置证明生产入口不再走 auto/mmd/ue 双派发，
且注册表能从唯一配置源产出四机位装配计划、报告能落 mv-report/v1。
"""
import ast
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import HandoffModel  # noqa: E402
from ue import report as mv_report  # noqa: E402
from ue.stages.registry import build_assembly_plan  # noqa: E402


def _read(rel):
    with open(os.path.join(_MV, rel), encoding="utf-8") as f:
        return f.read()


def _tree(rel):
    return ast.parse(_read(rel), filename=rel)


def _func(tree, name):
    return next((n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == name), None)


def _calls(node):
    out = []
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                out.append(child.func.id)
            elif isinstance(child.func, ast.Attribute):
                out.append(child.func.attr)
    return out


def _handoff():
    return HandoffModel(
        mesh_asset="/Game/Characters/Demo/Demo",
        mesh_fbx="D:/handoff/Demo.fbx",
        skeleton_asset="/Game/Characters/Demo/Skeleton_Demo",
        skeleton_name="Skeleton_Demo",
        anim_fbx_by_id={"dance": "D:/handoff/dance.fbx"},
        textures=(),
    )


class TestNoLegacyFallback(unittest.TestCase):
    def test_pipeline_main_has_no_legacy_dispatch(self):
        main = _func(_tree("ue/pipeline.py"), "main")
        self.assertIsNotNone(main)
        calls = _calls(main)
        self.assertNotIn("run_legacy", calls, "main 不得调用 legacy 调度")
        self.assertNotIn("detect_pipeline", calls, "main 不得做 auto 管线探测")
        self.assertIn("run_handoff", calls, "main 必须走 handoff 路径")

    def test_pipeline_missing_manifest_names_expected_path(self):
        text = _read("ue/pipeline.py")
        self.assertIn("缺少 handoff manifest", text)
        self.assertIn("MV_HANDOFF", text)
        self.assertIn("handoff_manifest.json", text)

    def test_root_shim_is_forwarder(self):
        tree = _tree("mv_pipeline.py")
        detect = _func(tree, "detect_pipeline")
        self.assertIsNotNone(detect)
        body = ast.get_source_segment(_read("mv_pipeline.py"), detect) or ""
        self.assertIn("已废弃", body, "detect_pipeline 必须变成迁移提示 shim")
        self.assertNotIn("return \"mmd\"", body)

        main = _func(tree, "main")
        self.assertNotIn("run_legacy", _calls(main))
        self.assertIn("main", _calls(main))

    def test_stage_bindings_use_spawnable_only(self):
        text = _read("ue/stages/assemble.py")
        self.assertIn("from ue.spawnable import", text)
        self.assertIn("spawn_actor_binding", text)
        self.assertNotIn("add_possessable", text)

    def test_registry_plan_from_unique_config(self):
        with tempfile.TemporaryDirectory() as td:
            song_dir = os.path.join(td, "demo")
            os.makedirs(song_dir, exist_ok=True)
            with open(os.path.join(song_dir, "song.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "song_id": "demo",
                    "music_asset": "/Game/MV/Music/Demo",
                    "characters": [{"id": "Lead"}, {"id": "Follow"}],
                }, f)
            with open(os.path.join(song_dir, "sections.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "song": "demo",
                    "audio": "/Game/MV/Music/Demo",
                    "fps": 30,
                    "sections": [
                        {"id": "a", "start": 0, "end": 1, "cam": "MV_Cam_Wide"},
                        {"id": "b", "start": 1, "end": 2, "cam": "MV_Cam_Close"},
                        {"id": "c", "start": 2, "end": 3, "cam": "MV_Cam_Side"},
                        {"id": "d", "start": 3, "end": 10, "cam": "MV_Cam_High"},
                    ],
                }, f)
            plan = build_assembly_plan("demo", _handoff(), config_root=td)
            self.assertEqual(plan["frame_start"], 0)
            self.assertEqual(plan["frame_end"], 300)
            self.assertEqual(plan["fps"], 30)
            self.assertEqual([c["camera"] for c in plan["camera_cuts"]],
                             ["Wide", "Close", "Side", "High"])
            self.assertEqual(len(plan["master_sequences"]), 2)
            self.assertNotEqual(*plan["master_sequences"])
            self.assertTrue(all(b["spawnable"] for b in plan["bindings"]))

    def test_report_emits_step_results(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "assembly.json")
            data = mv_report.emit_step_results(
                path,
                [{"name": "import", "status": "PASS"},
                 {"name": "bind", "status": "PASS"}],
                generator="test")
            self.assertEqual(data["verdict"], mv_report.VERDICT_PASS)
            self.assertEqual(data["schema"], "mv-report/v1")
            self.assertEqual(mv_report.verify_report(path), [])


if __name__ == "__main__":
    unittest.main()
