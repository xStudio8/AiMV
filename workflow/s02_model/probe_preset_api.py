# -*- coding: utf-8 -*-
"""只读探针：检测角色定制/换装 API 在 commandlet 与完整编辑器两种执行面上的可达性。

输出 Saved/MV/Log/preset_api_probe.txt（追加，每次运行带时间戳头）。
四条判定 PARAM_WRITE / PARAM_READBACK / INSTANCE_VALID / MH_PREVIEW，末行 SURFACE=...。
只读：不 save_asset / create_asset / spawn / 改任何资产；每个检查独立包裹异常。
"""
import os
import sys
import time

try:
    import unreal
except Exception:  # 非 UE 环境也落一份全 FAIL 报告，不让异常逃逸
    unreal = None

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # s02_model->workflow->MV->Scripts->工程根
REPORT = os.path.join(PROJ, "Saved", "MV", "Log", time.strftime("%Y%m%d"), "qa", "preset_api_probe.txt")

CO_PATHS = (
    "/Game/MV/Mutable/MutableSample/CO_Basic_Inst",
    "/Game/MV/Mutable/MutableSample/CO_Basic",
)
SETTERS = ("set_int_parameter_selected_option", "set_float_parameter", "set_bool_parameter")
GETTERS = ("get_int_parameter_selected_option", "get_float_parameter", "get_bool_parameter")
MH_METHODS = ("get_preview_collection", "try_add_object_to_edit")


def detect_surface():
    # 显式环境变量优先，其次 CLI 标记，最后默认 commandlet
    env = (os.environ.get("MV_PROBE_SURFACE") or "").strip().lower()
    if env in ("commandlet", "editor"):
        return env
    # sys.argv 只含脚本路径；真正执行面从引擎命令行取
    cmdline = ""
    try:
        if unreal and hasattr(unreal, "SystemLibrary"):
            cmdline = unreal.SystemLibrary.get_command_line()
    except Exception:
        cmdline = ""
    hay = (cmdline + " " + " ".join(sys.argv)).lower()
    if "executepythonscript" in hay:
        return "editor"
    if "run=pythonscript" in hay:
        return "commandlet"
    return "commandlet"


def check(name, fn):
    try:
        verdict, reason = fn()
        return "%s=%s reason: %s" % (name, verdict, reason)
    except Exception as e:
        return "%s=FAIL reason: exception %s: %s" % (name, type(e).__name__, e)


def _co_class():
    return getattr(unreal, "CustomizableObjectInstance", None) if unreal else None


def c_param_write():
    cls = _co_class()
    if cls is None:
        return "FAIL", "unreal.CustomizableObjectInstance class not found"
    names = dir(cls)
    found = [n for n in SETTERS if n in names]
    related = sorted(n for n in names if "parameter" in n.lower())[:24]
    if found:
        return "PASS", "setters found: %s; parameter names: %s" % (", ".join(found), ", ".join(related))
    return "FAIL", "no expected setters; parameter names: %s" % (", ".join(related) or "none")


def c_param_readback():
    cls = _co_class()
    if cls is None:
        return "FAIL", "unreal.CustomizableObjectInstance class not found"
    names = dir(cls)
    found = [n for n in GETTERS if n in names]
    related = sorted(n for n in names if "parameter" in n.lower())[:24]
    if found:
        return "PASS", "getters found: %s; parameter names: %s" % (", ".join(found), ", ".join(related))
    return "FAIL", "no expected getters; parameter names: %s" % (", ".join(related) or "none")


def c_instance_valid():
    if unreal is None:
        return "FAIL", "unreal module unavailable"
    lib = getattr(unreal, "EditorAssetLibrary", None)
    loaded = {}
    for path in CO_PATHS:
        try:
            obj = lib.load_asset(path) if lib else unreal.load_asset(path)
            loaded[path] = obj.get_class().get_name() if obj else "None"
        except Exception as e:
            loaded[path] = "error: %s: %s" % (type(e).__name__, e)
    valid = any("CustomizableObjectInstance" in str(v) for v in loaded.values())
    try:
        transient = unreal.CustomizableObjectInstance()
        tname = transient.get_class().get_name() if transient else "None"
        valid = valid or tname != "None"
    except Exception as e:
        tname = "error: %s: %s" % (type(e).__name__, e)
    detail = "; ".join("%s -> %s" % (p.rsplit("/", 1)[-1], v) for p, v in loaded.items())
    return ("PASS" if valid else "FAIL"), "%s; transient=%s" % (detail, tname)


def c_mh_preview():
    if unreal is None:
        return "FAIL", "unreal module unavailable"
    cls = getattr(unreal, "MetaHumanCharacterEditorSubsystem", None)
    if cls is None:
        return "FAIL", "unreal.MetaHumanCharacterEditorSubsystem class not found"
    try:
        sub = unreal.get_editor_subsystem(cls)
    except Exception as e:
        return "FAIL", "get_editor_subsystem raised: %s: %s" % (type(e).__name__, e)
    if sub is None:
        return "FAIL", "subsystem returned None"
    names = dir(sub)
    found = [n for n in MH_METHODS if n in names]
    missing = [n for n in MH_METHODS if n not in names]
    if not missing:
        return "PASS", "subsystem available; methods: %s" % ", ".join(found)
    return "FAIL", "subsystem available; missing: %s; found: %s" % (
        ", ".join(missing), ", ".join(found) or "none")


def c_wardrobe():
    if unreal is None:
        return "INFO", "unreal module unavailable"
    found = []
    for cname in ("SkeletalMeshComponent", "SkinnedMeshComponent", "SkeletalMeshActor"):
        cls = getattr(unreal, cname, None)
        if cls is None:
            continue
        names = dir(cls)
        for m in ("set_skeletal_mesh", "set_skeletal_mesh_asset"):
            if m in names:
                found.append("%s.%s" % (cname, m))
    return "INFO", "set_skeletal_mesh or equivalent: %s" % (", ".join(found) or "none found")


def main():
    surface = detect_surface()
    lines = ["=== preset_api_probe %s ===" % time.strftime("%Y-%m-%d %H:%M:%S")]
    lines.append(check("PARAM_WRITE", c_param_write))
    lines.append(check("PARAM_READBACK", c_param_readback))
    lines.append(check("INSTANCE_VALID", c_instance_valid))
    lines.append(check("MH_PREVIEW", c_mh_preview))
    lines.append(check("WARDROBE_API", c_wardrobe))
    lines.append("SURFACE=%s" % surface)
    try:
        folder = os.path.dirname(REPORT)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with open(REPORT, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception as e:
        print("[PROBE] report write failed: %s: %s" % (type(e).__name__, e))
    print("[PROBE] %s -> %s" % (surface, REPORT))


try:
    main()
except Exception as e:
    print("[PROBE] FATAL %s: %s" % (type(e).__name__, e), file=sys.stderr)
    sys.exit(1)
