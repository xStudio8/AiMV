"""Probe: force-save an imported asset folder via Unreal Remote Execution."""
import sys

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

from send2ue.dependencies import unreal

folder = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '/Game/AutoTest/Headless/'
print('=== SAVE PROBE ===', flush=True)
print('saving folder:', folder, flush=True)

commands = [
    'import unreal',
    'ok = unreal.EditorAssetLibrary.save_directory("%s", only_if_is_dirty=False, recursive=True)' % folder,
    'print("SAVE_RESULT:", ok)',
]
try:
    result = unreal.run_commands(commands)
    print('run_commands result:', repr(result), flush=True)
except Exception as exc:
    print('EXC:', type(exc).__name__, exc, flush=True)

print('=== DONE ===', flush=True)
