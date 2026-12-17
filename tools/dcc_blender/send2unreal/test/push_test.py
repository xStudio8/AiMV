"""Real headless push test: create a cube, send to UE, report result."""
import bpy
import sys

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

print('=== PUSH TEST START ===')

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

# clean scene, create a fresh cube
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
cube = bpy.context.object
cube.name = 'AutoTestCube'

# put it in an "Export" collection (send2ue exports from Export collection)
export_coll = bpy.data.collections.get('Export')
if not export_coll:
    export_coll = bpy.data.collections.new('Export')
    bpy.context.scene.collection.children.link(export_coll)
for c in list(cube.users_collection):
    c.objects.unlink(cube)
export_coll.objects.link(cube)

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

from send2ue.core import utilities as _util
print('connected before push:', _util.is_unreal_connected(), flush=True)
q0 = bpy.app.driver_namespace.get('send2ue_execution_queue')
print('queue before:', q0.qsize() if q0 else 'NO QUEUE', flush=True)
print('pushing object:', cube.name, 'to', props.unreal_mesh_folder_path)
try:
    result = bpy.ops.wm.send2ue()
    q1 = bpy.app.driver_namespace.get('send2ue_execution_queue')
    print('queue after:', q1.qsize() if q1 else 'NO QUEUE', flush=True)
    print('OPERATOR RESULT:', result)
except Exception as exc:
    print('PUSH EXCEPTION:', type(exc).__name__, exc)

print('=== PUSH TEST DONE ===')
