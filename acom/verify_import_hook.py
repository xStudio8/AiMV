# -*- coding: utf-8 -*-
"""验证 import_cc5 挂钩机制：设 PMP_NO_AUTORUN 后 import 不触发 main，upgrade API 可用。"""
import os
import sys
MARK = '===ACOM_IH==='
def log(s): print(MARK + ' ' + str(s))
try:
    acom = os.path.dirname(os.path.abspath(__file__))  # Scripts/MV/acom
except NameError:  # ExecCmds py exec(open(...)) 场景无 __file__
    acom = os.environ.get("MV_ACOM_DIR", "")
if acom and acom not in sys.path:
    sys.path.insert(0, acom)
os.environ['PMP_NO_AUTORUN'] = '1'
log('before import')
import paragon_material_pipeline as pmp
log('after import (若此处无 PMP main 日志则守护生效)')
log('has upgrade API = %s' % hasattr(pmp, 'upgrade'))
log('DONE')
