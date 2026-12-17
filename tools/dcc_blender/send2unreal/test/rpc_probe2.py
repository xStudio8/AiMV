"""Probe step-by-step: is_unreal_connected and ingest path."""
import bpy
import sys

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

from send2ue.core import utilities
from send2ue.dependencies import unreal

print('=== RPC PROBE2 ===', flush=True)

props = bpy.context.scene.send2ue
props.path_mode = 'send_to_project'

print('calling is_unreal_connected...', flush=True)
try:
    result = utilities.is_unreal_connected()
    print('RESULT:', result, flush=True)
except Exception as exc:
    import traceback
    print('EXC:', type(exc).__name__, exc, flush=True)
    traceback.print_exc()

print('=== DONE ===', flush=True)
