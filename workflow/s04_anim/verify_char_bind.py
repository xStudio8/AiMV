# -*- coding: utf-8 -*-
"""校验批量绑定结果：重新加载 BP，核对 Mesh / AnimClass / SingleNode 数据"""
import os
import sys
import unreal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))  # -> Scripts/MV
import mv_log


def main():
    report = mv_log.log_dir(stage="s04_anim") + "/character_bind_report.txt"
    out = mv_log.report_path("character_bind_verify.txt", stage="s04_anim")
    if not os.path.isfile(report):
        unreal.log_error("[verify] missing report: %s" % report)
        return 1

    rows = []
    with open(report, "r", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("OK\t"):
                continue
            parts = line.rstrip("\n").split("\t")
            mesh_path, binding = parts[1], parts[2]
            bp_path = binding.split(" -> ")[-1]
            bp = unreal.load_asset(bp_path)
            if not bp:
                rows.append("MISSING_BP\t" + bp_path)
                continue
            comp = unreal.get_default_object(bp.generated_class()).get_editor_property("mesh")
            mesh = comp.get_editor_property("skeletal_mesh_asset")
            actual_mesh = mesh.get_path_name().split(".")[0] if mesh else None
            mode = str(comp.get_editor_property("animation_mode"))
            cls = comp.get_editor_property("anim_class")
            actual_cls = cls.get_path_name() if cls else None
            data = comp.get_editor_property("animation_data")
            anim = None
            for name in ("anim_to_play", "animation"):
                try:
                    anim = data.get_editor_property(name)
                    break
                except Exception:
                    continue
            actual_anim = anim.get_path_name().split(".")[0] if anim else None
            expected = binding.split(" -> ")[0]
            if expected.startswith("ABP:"):
                abp_path = expected.split(":", 1)[1]
                expected_cls = abp_path + "." + abp_path.rsplit("/", 1)[-1] + "_C"
                ok = actual_cls == expected_cls
            else:
                ok = actual_anim == expected.split(":", 1)[1]
            rows.append("%s\t%s\tmesh=%s\tmode=%s\tclass=%s\tanim=%s\tstatus=%s"
                        % ("PASS" if ok and actual_mesh == mesh_path else "FAIL",
                           bp_path, actual_mesh, mode, actual_cls, actual_anim,
                           str(bp.get_editor_property("status"))))

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    unreal.log_warning("[verify] rows=%d" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
