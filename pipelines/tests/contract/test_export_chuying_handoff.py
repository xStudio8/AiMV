# -*- coding: utf-8 -*-
"""Chuying FBX 导出器必须产出权威 handoff v1（静态契约测试）。

模块功能：锁定导出器导入并调用 dcc_blender/write_handoff.py，且调用发生在
私有 manifest 写出之后。使用 AST 避免依赖 Blender 运行时。
"""
import ast
import os
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_EXPORTER = os.path.join(
    _MV, "workflow", "s02_model", "adapters", "chuying", "export_chuying_fbx.py")


def _tree():
    with open(_EXPORTER, encoding="utf-8") as f:
        return ast.parse(f.read(), filename=_EXPORTER)


def _call_names(node):
    out = []
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                out.append((child.func.id, child.lineno))
            elif isinstance(child.func, ast.Attribute):
                out.append((child.func.attr, child.lineno))
    return out


class TestChuyingHandoffWiring(unittest.TestCase):
    def test_imports_write_handoff(self):
        tree = _tree()
        imported = any(
            isinstance(n, ast.ImportFrom)
            and n.module == "dcc_blender.write_handoff"
            and any(a.name == "write_handoff" for a in n.names)
            for n in ast.walk(tree)
        )
        self.assertTrue(imported, "导出器必须从 dcc_blender.write_handoff 导入 write_handoff")

    def test_calls_authoritative_write_after_private_manifest(self):
        main = next((n for n in ast.walk(_tree())
                     if isinstance(n, ast.FunctionDef) and n.name == "main"), None)
        self.assertIsNotNone(main, "导出器必须定义 main()")
        calls = _call_names(main)
        private = [ln for name, ln in calls if name == "write_manifest"]
        handoff = [ln for name, ln in calls if name == "write_handoff"]
        self.assertTrue(private, "现有私有 manifest 写出调用不应被删除")
        self.assertTrue(handoff, "main() 必须调用权威 write_handoff")
        self.assertGreater(min(handoff), min(private),
                           "权威 handoff 必须在私有 manifest 写出成功后生成")


if __name__ == "__main__":
    unittest.main()
