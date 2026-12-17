# -*- coding: utf-8 -*-
"""短剧 doctor 门禁（Blender 无头）：注册表一致性 + master 交付规格。

用法:
  blender --factory-startup -b -noaudio --python drama/doctor_check.py [-- --strict]
输出 VERDICT= 行；门禁项：
  1. registry 三视图一致（strict 时 UNCHECKED 阶段升级 FAIL）
  2. drama_master.blend 存在且逐项符合 config/spec.py（30fps/AgX/4K/单位/帧范围）
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402
import registry  # noqa: E402


def main():
    strict = "--strict" in common.argv_after_dashdash()
    checks = []  # (name, level, detail)

    # 门禁 1：registry 三视图
    try:
        registry.validate_registry(_HERE, strict=strict)
        checks.append(("registry", "PASS", "stages=%d checkpoints=%d" % (
            len(registry.WORKFLOW_STAGES), len(registry.CHECKPOINT_STEPS))))
    except registry.RegistryError as exc:
        checks.append(("registry", "FAIL", str(exc)))

    # 门禁 2：master 存在 + SPEC 逐项符合
    root = common.repo_root()
    master = os.path.join(root, "Assets", "mv", "pro", "drama_master.blend") if root else ""
    if not master or not os.path.isfile(master):
        checks.append(("master", "FAIL", "缺 drama_master.blend（先跑 build_master.py）"))
    else:
        bpy.ops.wm.open_mainfile(filepath=master)
        sc = bpy.context.scene
        if sc is None:
            checks.append(("master", "FAIL", "master 无场景"))
        else:
            for name, level, detail in common.spec_check_scene(sc):
                if level != "PASS":
                    level = "FAIL"
                checks.append(("master_%s" % name, level, detail))

    common.finish("doctor", checks, {"mode": "doctor", "strict": strict},
                  suffix="doctor")


if __name__ == "__main__":
    main()
