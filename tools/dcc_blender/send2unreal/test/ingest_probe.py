"""Probe: call export.send2ue directly and surface queued import errors."""
import bpy
import sys
import traceback

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

from send2ue.core import export
from send2ue.dependencies import unreal

print('=== INGEST PROBE ===', flush=True)

props = bpy.context.scene.send2ue
props.path_mode = 'send_to_project'
props.unreal_mesh_folder_path = '/Game/AutoTest/Headless/'
props.unreal_animation_folder_path = '/Game/AutoTest/Headless/Animations/'
props.unreal_groom_folder_path = '/Game/AutoTest/Headless/Groom/'
props.validate_time_units = 'off'
props.validate_paths = False
props.validate_project_settings = False
props.validate_scene_scale = False
props.import_materials_and_textures = False
props.import_animations = False
props.import_grooms = False

print('connected:', unreal.is_connected(), flush=True)
print('calling export.send2ue...', flush=True)
try:
    export.send2ue(props)
    print('export.send2ue returned OK', flush=True)
except Exception as exc:
    print('EXC:', type(exc).__name__, exc, flush=True)
    traceback.print_exc()

# dump the execution queue contents
q = bpy.app.driver_namespace.get('send2ue_execution_queue')
print('queue size:', q.qsize() if q else 'NO QUEUE', flush=True)

print('=== DONE ===', flush=True)
