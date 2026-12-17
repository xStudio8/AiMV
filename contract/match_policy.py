# -*- coding: utf-8 -*-
"""全局歌曲匹配策略加载器。

模块功能：从 `Scripts/MV/config/match_policy.json` 读取跨歌唯一匹配策略，
严格校验 schema、权重、硬过滤、默认值、镜头/特效/灯光规则与 trace 开关。
任何缺失、类型错误或越界都抛出带文件路径和字段名的 MatchPolicyError，
不在代码中保留第二套权重常量作为回退。
"""
import copy
import json
import math
import os

SCHEMA = "mv-match-policy/v1"
POLICY_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "asset", "config", "match_policy.json"))

_TOP_FIELDS = {"schema", "weights", "hard_filters", "defaults", "rules", "trace"}
_WEIGHT_FIELDS = {"genre", "mood", "energy", "section"}
_FILTER_FIELDS = {"vocal", "energy_min", "play_rate_min", "play_rate_max"}
_DEFAULT_FIELDS = {"character", "stage_level", "light", "fx"}
_RULE_FIELDS = {"camera", "fx", "light"}


class MatchPolicyError(ValueError):
    """策略文件缺失、解析失败或契约校验失败。"""


def _fail(path, field, reason):
    label = field or "<root>"
    raise MatchPolicyError("匹配策略无效 [%s] %s: %s" % (path, label, reason))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _require_object(value, field, path):
    if not isinstance(value, dict):
        _fail(path, field, "必须是 JSON 对象")
    return value


def _require_fields(obj, expected, field, path):
    missing = sorted(expected - set(obj))
    if missing:
        _fail(path, "%s.%s" % (field, missing[0]) if field else missing[0], "缺少字段")
    extra = sorted(set(obj) - expected)
    if extra:
        _fail(path, "%s.%s" % (field, extra[0]) if field else extra[0], "未知字段")


def _validate_weights(weights, path):
    weights = _require_object(weights, "weights", path)
    _require_fields(weights, _WEIGHT_FIELDS, "weights", path)
    for name in sorted(_WEIGHT_FIELDS):
        value = weights[name]
        if not _is_int(value) or value < 0:
            _fail(path, "weights.%s" % name, "必须是非负整数")


def _validate_filters(filters, path):
    filters = _require_object(filters, "hard_filters", path)
    _require_fields(filters, _FILTER_FIELDS, "hard_filters", path)
    vocal = filters["vocal"]
    if not isinstance(vocal, list) or not vocal:
        _fail(path, "hard_filters.vocal", "必须是非空字符串数组")
    for item in vocal:
        if not _is_nonempty_str(item):
            _fail(path, "hard_filters.vocal", "数组元素必须是非空字符串")

    energy_min = filters["energy_min"]
    if not _is_number(energy_min) or not 0 <= energy_min <= 1:
        _fail(path, "hard_filters.energy_min", "必须是 0–1 的数值")

    rate_min = filters["play_rate_min"]
    rate_max = filters["play_rate_max"]
    if not _is_number(rate_min) or rate_min <= 0:
        _fail(path, "hard_filters.play_rate_min", "必须是正数")
    if not _is_number(rate_max) or rate_max <= 0:
        _fail(path, "hard_filters.play_rate_max", "必须是正数")
    if rate_min > rate_max:
        _fail(path, "hard_filters.play_rate_max", "play_rate_min 不得大于 play_rate_max")


def _validate_defaults(defaults, path):
    defaults = _require_object(defaults, "defaults", path)
    _require_fields(defaults, _DEFAULT_FIELDS, "defaults", path)
    for name in sorted(_DEFAULT_FIELDS):
        if not _is_nonempty_str(defaults[name]):
            _fail(path, "defaults.%s" % name, "必须是非空字符串")


def _validate_camera_rule(rule, field, path):
    rule = _require_object(rule, field, path)
    pool = rule.get("pool")
    if not isinstance(pool, list) or not pool or not all(_is_nonempty_str(x) for x in pool):
        _fail(path, field + ".pool", "必须是非空字符串数组")
    sections = rule.get("sections")
    if not isinstance(sections, dict):
        _fail(path, field + ".sections", "必须是 JSON 对象")
    for tag, item in sections.items():
        label = "%s.sections.%s" % (field, tag)
        item = _require_object(item, label, path)
        sizes = item.get("sizes")
        cams = item.get("cams")
        if not isinstance(sizes, list) or not sizes or not all(_is_int(x) and x > 0 for x in sizes):
            _fail(path, label + ".sizes", "必须是正整数数组")
        if not isinstance(cams, list) or not all(_is_nonempty_str(x) for x in cams):
            _fail(path, label + ".cams", "必须是字符串数组")
        if "unused" in item and not isinstance(item["unused"], bool):
            _fail(path, label + ".unused", "必须是 boolean")
    if "fallback" in rule:
        fallback = _require_object(rule["fallback"], field + ".fallback", path)
        sizes = fallback.get("sizes")
        cams = fallback.get("cams")
        if not isinstance(sizes, list) or not sizes or not all(_is_int(x) and x > 0 for x in sizes):
            _fail(path, field + ".fallback.sizes", "必须是正整数数组")
        if not isinstance(cams, list) or not cams or not all(_is_nonempty_str(x) for x in cams):
            _fail(path, field + ".fallback.cams", "必须是非空字符串数组")


def _validate_rules(rules, path):
    rules = _require_object(rules, "rules", path)
    _require_fields(rules, _RULE_FIELDS, "rules", path)
    _validate_camera_rule(rules["camera"], "rules.camera", path)

    fx = _require_object(rules["fx"], "rules.fx", path)
    top = fx.get("max_per_section")
    if not _is_int(top) or top < 1:
        _fail(path, "rules.fx.max_per_section", "必须是正整数")
    if not isinstance(fx.get("sections"), dict):
        _fail(path, "rules.fx.sections", "必须是 JSON 对象")
    if "energy_tolerance" in fx and (not _is_int(fx["energy_tolerance"])
                                     or fx["energy_tolerance"] < 0):
        _fail(path, "rules.fx.energy_tolerance", "必须是非负整数")

    light = _require_object(rules["light"], "rules.light", path)
    if not isinstance(light.get("sections"), dict):
        _fail(path, "rules.light.sections", "必须是 JSON 对象")
    if not isinstance(light.get("energy_tiers"), dict):
        _fail(path, "rules.light.energy_tiers", "必须是 JSON 对象")
    for tier, item in light["energy_tiers"].items():
        label = "rules.light.energy_tiers.%s" % tier
        item = _require_object(item, label, path)
        if not _is_number(item.get("energy")):
            _fail(path, label + ".energy", "必须是数值")
        moods = item.get("moods")
        if not isinstance(moods, list) or not all(_is_nonempty_str(x) for x in moods):
            _fail(path, label + ".moods", "必须是字符串数组")


def load_policy(path=None):
    """加载并校验策略；path 缺省时读取仓库唯一全局策略文件。"""
    policy_path = os.path.abspath(path or POLICY_PATH)
    if not os.path.isfile(policy_path):
        _fail(policy_path, "", "期望的策略文件不存在")
    try:
        with open(policy_path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        _fail(policy_path, "", "读取或解析 JSON 失败: %s" % exc)

    data = _require_object(data, "", path=policy_path)
    _require_fields(data, _TOP_FIELDS, "", policy_path)
    if data["schema"] != SCHEMA:
        _fail(policy_path, "schema", "必须是 %s" % SCHEMA)
    _validate_weights(data["weights"], policy_path)
    _validate_filters(data["hard_filters"], policy_path)
    _validate_defaults(data["defaults"], policy_path)
    _validate_rules(data["rules"], policy_path)
    if not isinstance(data["trace"], bool):
        _fail(policy_path, "trace", "必须是 boolean")
    return copy.deepcopy(data)
