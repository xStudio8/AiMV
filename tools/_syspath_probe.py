# -*- coding: utf-8 -*-
import os
import time
import sys

lines = []
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines.append("FILE=%s" % globals().get("__file__"))
lines.append("SCRIPTDIR_IN_PATH=%s" % (here in sys.path))
lines.append("CWD=%s" % os.getcwd())
lines.append("SYS_PATH_HEAD=%s" % repr(sys.path[:8]))
try:
    import mv_log
    lines.append("IMPORT_MV_LOG=OK %s" % mv_log.__file__)
    lines.append("REPORT_PATH=%s" % mv_log.report_path("_syspath_probe_result.txt"))
except Exception as e:
    lines.append("IMPORT_MV_LOG=FAIL %r" % e)
_root = os.path.dirname(os.path.dirname(here))
_outd = os.path.join(_root, "Saved", "MV", "Log", time.strftime("%Y%m%d"),
                     "misc")
os.makedirs(_outd, exist_ok=True)
with open(os.path.join(_outd, "_syspath_probe_out.txt"),
          "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
