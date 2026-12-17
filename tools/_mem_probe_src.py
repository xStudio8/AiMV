
import ctypes, io
import os
import time
class MS(ctypes.Structure):
    _fields_=[("a",ctypes.c_ulong),("b",ctypes.c_ulong),("c",ctypes.c_ulonglong),("d",ctypes.c_ulonglong),("e",ctypes.c_ulonglong),("f",ctypes.c_ulonglong),("g",ctypes.c_ulonglong),("h",ctypes.c_ulonglong),("i",ctypes.c_ulonglong)]
st=MS(); st.a=ctypes.sizeof(st)
ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_out = os.path.join(root, "Saved", "MV", "Log", time.strftime("%Y%m%d"),
                     "misc", "_mem_probe.txt")
os.makedirs(os.path.dirname(_out), exist_ok=True)
io.open(_out, "w").write("avail_commit_GB=%.2f total_commit_GB=%.2f avail_phys_GB=%.2f" % (st.f/2**30, st.e/2**30, st.d/2**30))
