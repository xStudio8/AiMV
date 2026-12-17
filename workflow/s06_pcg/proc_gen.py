# -*- coding: utf-8 -*-
"""s06 程序化生成：辅助元素的散布配置（纯 Python，不改 UE 资产）。

模块功能：把"辅助元素分布需求"转成 PCG 配置（实例数预算、固定种子、范围），
并给出门禁校验；UE 侧按配置跑 PCG 图，本模块只产配置与校验。
"""
from __future__ import annotations

import json
import math
import os

DEFAULT_BUDGET = 20000  # 实例数预算（Assets/mv/AGENTS.md 05→06 门禁）


def _parse_count(value):
    """count → 正整数；布尔/非数字/非整数/非正数返回 None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer() and value > 0:
            return int(value)
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            n = int(text)
            return n if n > 0 else None
    return None


def _is_num(value):
    """非布尔、有限数值。"""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _parse_budget(value):
    """budget → 正数；None 回退 DEFAULT_BUDGET；非法返回 None。"""
    if value is None:
        return DEFAULT_BUDGET
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) and value > 0 else None
    if isinstance(value, str):
        try:
            num = float(value)
        except ValueError:
            return None
        if math.isfinite(num) and num > 0:
            return int(num) if num.is_integer() else num
    return None


def validate_scatter(scatters, budget: object = None):
    """校验散布配置：数组、实例数预算、范围合法、随机种子固定 → (ok, errors, total)。"""
    errs = []
    total = 0
    if not isinstance(scatters, list) or not scatters:
        return False, ["scatters 必须为非空数组"], 0
    budget_num = _parse_budget(budget)
    if budget_num is None:
        errs.append("budget 必须为正数（当前 %r）" % (budget,))
    for i, s in enumerate(scatters):
        if not isinstance(s, dict):
            errs.append("scatter[%d] 必须为对象" % i)
            continue
        n = _parse_count(s.get("count"))
        if n is None:
            errs.append("scatter[%d].count 必须为有限正整数（当前 %r）"
                        % (i, s.get("count")))
        else:
            total += n
        if s.get("seed") is None:
            errs.append("scatter[%d] 缺 seed（须固定种子）" % i)
        bounds = s.get("bounds")
        if (not isinstance(bounds, (list, tuple)) or len(bounds) != 2
                or not all(_is_num(x) for x in bounds)):
            errs.append("scatter[%d].bounds 需为 [min,max] 数值" % i)
        elif not bounds[0] < bounds[1]:
            errs.append("scatter[%d].bounds min>=max" % i)
    if budget_num is not None and total > budget_num:
        errs.append("实例总数 %d 超过预算 %d" % (total, budget_num))
    return not errs, errs, total


def build_config(song_id, scatters, budget: object = None):
    ok, errs, total = validate_scatter(scatters, budget)
    budget_num = _parse_budget(budget)
    return {"schema": "mv-pcg/v1", "song_id": song_id,
            "budget": budget_num if budget_num is not None else budget,
            "total_instances": total,
            "scatters": scatters, "valid": ok, "errors": errs}


def _existing_budget(out_dir):
    """已有配置的 budget；缺失或不可读返回 None（回退默认预算）。"""
    p = os.path.join(out_dir, "proc_config.json")
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data.get("budget") if isinstance(data, dict) else None


def write_config(song_id, out_dir, scatters, budget: object = None):
    """校验通过才落盘；失败不创建/不覆盖文件。返回 (path|None, data)。"""
    if budget is None:
        budget = _existing_budget(out_dir)
    data = build_config(song_id, scatters, budget)
    if not data["valid"]:
        return None, data
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, "proc_config.json")
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    except OSError as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise OSError("写 proc_config.json 失败: %s (%s)" % (p, exc))
    return p, data
