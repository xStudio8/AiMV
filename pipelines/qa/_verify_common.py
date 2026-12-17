# -*- coding: utf-8 -*-
"""qa 校验脚本共用的输出与判定辅助。

p 收集输出行，safe 吞掉探针异常，chk 统一打印并回调 verdict 记录器。
两个 verifier 的 verdict 口径（FAILS 列表 / TOTAL 计数）与列宽不同，
由 make_helpers 的 record 回调与宽度参数注入，输出格式与判定逻辑保持原样。
"""


def make_helpers(lines, record, stage_width, label_width):
    """返回 (p, chk, safe)，三者共享 lines 与 record。

    record(ok, stage, label) 由调用方实现各自的 verdict 累计。
    """
    def p(s=""):
        lines.append(str(s))

    def chk(ok, stage, label, detail=""):
        record(ok, stage, label)
        p("[%s] %-*s %-*s %s" % (
            "OK  " if ok else "FAIL", stage_width, stage, label_width, label, detail))

    def safe(fn, default=None):
        try:
            return fn()
        except Exception as e:
            return default if default is not None else "ERR:%s" % e

    return p, chk, safe
