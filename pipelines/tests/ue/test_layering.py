# -*- coding: utf-8 -*-
import ast
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


def _read(rel):
    with open(os.path.join(_MV, rel), encoding="utf-8", errors="replace") as f:
        return f.read()


def _root_shim_imports(path):
    tree = ast.parse(_read(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module \
                and node.module.split(".")[0] in ("mv_common", "mv_log", "mv_paths",
                                                  "mv_report", "mv_sections",
                                                  "mv_timeline", "mv_dcc_core"):
            found.append(node.module)
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in ("mv_common", "mv_log", "mv_paths",
                                                "mv_report", "mv_sections",
                                                "mv_timeline", "mv_dcc_core"):
                    found.append(alias.name)
    return found


class TestNoRootShimImports(unittest.TestCase):
    def test_ue_modules_do_not_import_root_shims(self):
        offenders = {}
        for name in sorted(os.listdir(os.path.join(_MV, "ue"))):
            if name.endswith(".py"):
                found = _root_shim_imports(os.path.join("ue", name))
                if found:
                    offenders[name] = found
        self.assertEqual(offenders, {})


if __name__ == "__main__":
    unittest.main()
