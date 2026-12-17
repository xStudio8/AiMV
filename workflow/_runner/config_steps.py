# -*- coding: utf-8 -*-
"""配置类步骤公共工厂：validate/inspect/correct/fix 四动作共用同一套骨架。

模块功能：消除各阶段 steps.py 里逐字重复的"加载 json → inspect 摘要 →
validate_data 校验 → write_fn 生成"样板。阶段文件只需提供：
  - config_file : 配置文件名（如 "proc_config.json"，落在 Scripts/MV/config/<song>/）
  - validate_data(data) -> (ok, errs)      领域校验函数
  - write_fn(song, cfg_dir, demands) -> (out_path, data)  生成/修正函数
  - demands_key : correct 动作从 args 取参数数组的键名（如 "scatters"）
  - inspect_keys: inspect 摘要暴露的字段 → 默认值
"""
from __future__ import annotations

import json
import os

from ue.report import VERDICT_PASS, VERDICT_FAIL  # noqa: E402

_CONFIG_ROOT = os.path.join(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))), "config")


def make_config_step(c, config_file, validate_data, write_fn, demands_key,
                     inspect_keys):
    """构造四动作分发 dict。c 为 runner 传入的步骤上下文（dict 或 _Holder）。"""
    args = c.get("args") or {}
    song = args.get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
    if not (args.get("song") or os.environ.get("MV_SONG_ID")):
        # 审计 P4：song 缺省回退时显式留痕，避免多歌批跑静默校验错歌的配置
        _DEFAULTED = True
    else:
        _DEFAULTED = False
    cfg_path = os.path.join(_CONFIG_ROOT, song, config_file)

    def _load():
        if not os.path.isfile(cfg_path):
            return None, "缺 %s: %s" % (config_file, cfg_path)
        with open(cfg_path, encoding="utf-8") as f:
            return json.load(f), None

    def inspect(c):
        d, err = _load()
        if err:
            return VERDICT_FAIL, {"error": err, "path": cfg_path}
        payload = {"path": cfg_path}
        for k, dflt in inspect_keys.items():
            payload[k] = d.get(k, dflt) if isinstance(d, dict) else dflt
        if _DEFAULTED:
            payload["warn"] = ("song 未显式指定，缺省回退 %s（多歌批跑请传 --song 或 MV_SONG_ID）" % song)
        return VERDICT_PASS, payload

    def validate(c):
        data = inspect(c)[1]
        if data.get("error"):
            return VERDICT_FAIL, data
        d, _ = _load()
        ok, errs = validate_data(d)
        if not ok:
            return VERDICT_FAIL, {"error": "; ".join(errs), **data}
        return VERDICT_PASS, data

    def correct(c):
        demands = args.get(demands_key) or []
        if not demands:
            return VERDICT_FAIL, {"error": "生成 %s 需 --%s（JSON 数组）"
                                  % (config_file, demands_key)}
        p, data = write_fn(song, os.path.dirname(cfg_path), demands)
        payload = {"out": p, "data": data}
        if _DEFAULTED:
            payload["warn"] = ("song 未显式指定，缺省回退 %s" % song)
        return (VERDICT_PASS if data["valid"] else VERDICT_FAIL), payload

    def fix(c):
        return correct(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}
