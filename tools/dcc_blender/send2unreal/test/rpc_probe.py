"""Probe: can headless Blender reach the running Unreal RPC server?"""
import bpy
import sys

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

from send2ue.dependencies import unreal
from send2ue.core import utilities

print('=== RPC PROBE ===')
try:
    print('is_connected:', unreal.is_connected())
except Exception as exc:
    print('is_connected EXC:', type(exc).__name__, exc)

try:
    print('is_unreal_connected():', utilities.is_unreal_connected())
except Exception as exc:
    print('is_unreal_connected EXC:', type(exc).__name__, exc)

print('env UNREAL_PORT:', __import__('os').environ.get('UNREAL_PORT'))
print('=== DONE ===')
