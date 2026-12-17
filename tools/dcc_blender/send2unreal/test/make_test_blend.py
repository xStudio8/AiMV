"""Create a minimal .blend with a Cube inside the Export collection."""
import bpy
import os

# <工程根>（文件在 MV/dcc_blender/send2unreal/test/，test 目录上溯 5 级）
_PROJECT_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', '..'))

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
cube = bpy.context.object
cube.name = 'AutoTestCube'

coll = bpy.data.collections.new('Export')
bpy.context.scene.collection.children.link(coll)
for c in list(cube.users_collection):
    c.objects.unlink(cube)
coll.objects.link(cube)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(
    _PROJECT_ROOT, 'Tools', 'send2ue_auto', 'test_scene.blend'))
print('saved test scene with Export/Cube')
