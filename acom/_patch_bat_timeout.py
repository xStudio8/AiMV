# -*- coding: utf-8 -*-
"""一次性：把所有 acom*.bat 的 timeout /t 换成不依赖 stdin 的 ping。"""
import glob
import os

d = os.path.dirname(os.path.abspath(__file__))  # Scripts/MV/acom
n = 0
for f in glob.glob(os.path.join(d, '*.bat')):
    with open(f, encoding='utf-8', errors='ignore') as fh:
        s = fh.read()
    if 'timeout /t' not in s:
        continue
    s2 = s.replace('timeout /t 2 /nobreak >nul', 'ping -n 3 127.0.0.1 >nul 2>&1')
    s2 = s2.replace('timeout /t 1 /nobreak >nul', 'ping -n 2 127.0.0.1 >nul 2>&1')
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s2)
    n += 1
print('patched %d bat files' % n)
