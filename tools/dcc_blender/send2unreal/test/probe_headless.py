"""Probe: can send2ue's execute path run headless without a UI context?"""
import bpy
import sys

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

print('=== HEADLESS PROBE ===')
print('mode:', 'factory' if '--factory-startup' in sys.argv else 'userprefs')

import addon_utils
addon_utils.enable('send2ue', default_set=False, persistent=False)

props = bpy.context.scene.send2ue
print('Scene has send2ue:', props is not None)
if props is None:
    print('FAILED: no scene properties')
    sys.exit(1)

props.path_mode = 'send_to_project'
props.unreal_mesh_folder_path = '/Game/AutoTest/Headless/'
props.unreal_animation_folder_path = '/Game/AutoTest/Headless/Animations/'
props.unreal_groom_folder_path = '/Game/AutoTest/Headless/Groom/'
props.validate_time_units = 'off'
props.validate_paths = False
props.validate_project_settings = False

print('folder:', props.unreal_mesh_folder_path)
print('operator poll:', bpy.ops.wm.send2ue.poll())
print('=== DONE PROBE ===')
