"""XCC <-> VirtualStudio pipeline path resolver (single source of truth).

Pure stdlib on purpose: this module is imported from three runtimes that must
agree on paths -- Unreal Editor Python, headless Blender Python and plain
system Python / PowerShell. It never imports ``unreal`` or ``bpy``.

Config lookup order:
  1. explicit ``config_path`` argument
  2. ``XCC_PIPELINE_CONFIG`` (full path to poc_config.json)
  3. ``XCC_PIPELINE_ROOT`` (directory containing poc_config.json)
  4. ``poc_config.json`` next to this module

Any root can be overridden without editing the JSON, using
``XCC_ROOT_<ROOT_NAME_IN_UPPERCASE>``. ``MV_BLENDER`` (the main project's
Blender override) is honoured too, so both pipelines use the same executable.

Run ``python xcc_paths.py`` for a self-check that prints the resolved paths.
"""

from __future__ import annotations

import json
import os
import pathlib
import re

CONFIG_NAME = "poc_config.json"
ENV_CONFIG = "XCC_PIPELINE_CONFIG"
ENV_ROOT = "XCC_PIPELINE_ROOT"
ENV_ROOT_PREFIX = "XCC_ROOT_"
VAR = re.compile(r"\$\{([^{}]+)\}")


def here() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent


def find_config(config_path=None) -> pathlib.Path:
    candidates = []
    if config_path:
        candidates.append(pathlib.Path(config_path))
    if os.environ.get(ENV_CONFIG):
        candidates.append(pathlib.Path(os.environ[ENV_CONFIG]))
    if os.environ.get(ENV_ROOT):
        candidates.append(pathlib.Path(os.environ[ENV_ROOT]) / CONFIG_NAME)
    candidates.append(here() / CONFIG_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "%s not found; set %s or %s" % (CONFIG_NAME, ENV_CONFIG, ENV_ROOT)
    )


def _expand(text, values):
    def substitute(match):
        key = match.group(1)
        if key.startswith("env:"):
            value = os.environ.get(key[4:], "")
            if not value:
                raise KeyError(key)
            return value
        value = values.get(key)
        # A dependency that is itself still templated is not ready yet.
        if not isinstance(value, str) or not value or VAR.search(value):
            raise KeyError(key)
        return value

    return VAR.sub(substitute, text)


def _walk(value, values):
    if isinstance(value, str):
        return _expand(value, values)
    if isinstance(value, list):
        return [_walk(item, values) for item in value]
    if isinstance(value, dict):
        return {key: _walk(item, values) for key, item in value.items()}
    return value


def resolve(raw, config_path) -> dict:
    roots = dict(raw.get("roots", {}))
    for name in list(roots):
        override = os.environ.get(ENV_ROOT_PREFIX + name.upper())
        if override:
            roots[name] = override

    values = dict(roots)
    for key, value in raw.items():
        if key != "roots" and isinstance(value, str):
            values[key] = value

    for _ in range(12):
        changed = False
        for key, value in list(values.items()):
            if isinstance(value, str) and VAR.search(value):
                try:
                    expanded = _expand(value, values)
                except KeyError:
                    continue
                if expanded != value:
                    values[key] = expanded
                    changed = True
        if not changed:
            break

    unresolved = sorted(
        key for key, value in values.items()
        if isinstance(value, str) and VAR.search(value)
    )
    if unresolved:
        raise KeyError("unresolved config variables: %s" % ", ".join(unresolved))

    cfg = {key: _walk(value, values) for key, value in raw.items()
           if key != "roots"}
    cfg["roots"] = {key: values[key] for key in roots}
    cfg["_config_file"] = str(config_path)

    # Honour the main project's Blender resolution convention.
    if os.environ.get("MV_BLENDER"):
        cfg["blender"] = os.environ["MV_BLENDER"]
    return cfg


def load_config(config_path=None) -> dict:
    path = find_config(config_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    return resolve(raw, path)


def add_to_sys_path():
    """Make ``import xcc_paths`` work for scripts launched by UE or Blender."""
    import sys

    directory = str(here())
    if directory not in sys.path:
        sys.path.insert(0, directory)
    return directory


def self_check(config_path=None) -> dict:
    cfg = load_config(config_path)
    keys = [
        "uproject", "main_uproject", "ue_cmd", "ue_editor", "blender",
        "tools_dir", "reference_dir", "exchange_dir", "report_path",
        "source_fbx",
    ]
    present = {
        key: (pathlib.Path(cfg[key]).parent.is_dir()
              if key == "report_path" else pathlib.Path(cfg[key]).exists())
        for key in keys
        if key not in ("uproject", "main_uproject")
    }
    present["uproject"] = pathlib.Path(cfg["uproject"]).is_file()
    present["main_uproject"] = pathlib.Path(cfg["main_uproject"]).is_file()
    return {
        "config_file": cfg["_config_file"],
        "schema": cfg.get("schema"),
        "layout": cfg.get("layout"),
        "roots": cfg["roots"],
        "resolved": {key: cfg[key] for key in keys},
        "exists": present,
        "all_required_exist": all(
            value for key, value in present.items()
            if key not in ("ue_editor", "blender")
        ),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true",
                        help="print the fully resolved config instead of the self-check")
    parser.add_argument("--config", default=None)
    args = parser.parse_args()
    if args.json:
        print(json.dumps(load_config(args.config), ensure_ascii=True, indent=2))
    else:
        print(json.dumps(self_check(args.config), ensure_ascii=False, indent=2))
