# -*- coding: utf-8 -*-
r"""移植 MutableSample 换装参考资产到本工程（已获用户授权执行）。"""
import os
import shutil

# SRC 是外部参考工程（MutableSample），不在本工程内，只允许 env 覆盖指定
SRC = os.environ.get("MV_MUTABLE_SRC", "")
DST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))),
    "Content", "MV", "Mutable")  # <工程>/Content/MV/Mutable
assert SRC, "请设环境变量 MV_MUTABLE_SRC 指向 MutableSample/Content"

COPIES = [
    (os.path.join(SRC, r"Tutorials\5_8\BasicCO\CO_Basic.uasset"),
     os.path.join(DST, "MutableSample", "CO_Basic.uasset")),
    (os.path.join(SRC, r"Tutorials\5_8\BasicCO\CO_Basic_Inst.uasset"),
     os.path.join(DST, "MutableSample", "CO_Basic_Inst.uasset")),
    (os.path.join(SRC, r"Character\Body\CO_Character_Head.uasset"),
     os.path.join(DST, "MutableSample", "CO_Character_Head.uasset")),
]
# DatalessCustomization 蓝图组（全量拷贝）
DC_SRC = os.path.join(SRC, r"DatalessCustomization\Core")

n = 0
for src, dst in COPIES:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print("[COPY] %s (%.1fKB)" % (os.path.basename(dst),
                                  os.path.getsize(dst) / 1024))
    n += 1
dc_dst = os.path.join(DST, "DatalessCustomization")
os.makedirs(dc_dst, exist_ok=True)
for f in os.listdir(DC_SRC):
    if f.endswith(".uasset"):
        shutil.copy2(os.path.join(DC_SRC, f), os.path.join(dc_dst, f))
        print("[COPY] DatalessCustomization/%s" % f)
        n += 1
print("[COPY] TOTAL=%d" % n)
