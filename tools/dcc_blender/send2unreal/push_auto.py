"""send2ue headless auto-push.

Usage:
  blender.exe -b --factory-startup --python push_auto.py -- \
      --char <角色名> [--blend <file.blend>] [--dry-run] [--json <report.json>]

Sets unreal folders from the character name, validates the Export collection,
runs the send2ue operator (execute path), and writes a JSON report. Asset landing
is verified by the accompanying PowerShell wrapper (UE side), not here.
"""
import argparse
import bpy
import json
import os
import sys
import traceback

ADDONS = r'C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.3\scripts\addons'
if ADDONS not in sys.path:
    sys.path.insert(0, ADDONS)

REPORT = {
    'ok': False,
    'char': None,
    'blend': None,
    'dry_run': False,
    'connected': None,
    'export_objects': [],
    'folders': {},
    'operator_result': None,
    'error': None,
}


def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--char', required=True, help='character name, e.g. lanruo')
    p.add_argument('--blend', default=None, help='optional .blend to open before pushing')
    p.add_argument('--dry-run', action='store_true', help='configure + validate only, no push')
    p.add_argument('--json', default=None, help='write JSON report to this path')
    return p.parse_args(argv)


def finish(report, json_path):
    if json_path:
        os.makedirs(os.path.dirname(json_path), exist_ok=True) if os.path.dirname(json_path) else None
        with open(json_path, 'w', encoding='utf-8') as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    print('=== PUSH REPORT ===')
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print('=== PUSH END ===')


ARGS = parse_args()


def main():
    args = ARGS
    REPORT['char'] = args.char
    REPORT['blend'] = args.blend
    REPORT['dry_run'] = args.dry_run

    import addon_utils
    addon_utils.enable('send2ue', default_set=False, persistent=False)

    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=args.blend)

    from send2ue.core import utilities

    # configure paths from character name
    props = bpy.context.scene.send2ue
    root = '/Game/Characters/%s/' % args.char.strip('/')
    folders = {
        'unreal_mesh_folder_path': root,
        'unreal_animation_folder_path': root + 'Motions/',
        'unreal_groom_folder_path': root + 'Groom/',
    }
    for key, value in folders.items():
        setattr(props, key, value)
        REPORT['folders'][key] = value

    props.path_mode = 'send_to_project'
    props.validate_time_units = 'off'
    props.validate_paths = False
    props.validate_project_settings = False
    props.validate_scene_scale = False

    # validate Export collection
    export_coll = bpy.data.collections.get('Export')
    REPORT['export_objects'] = [o.name for o in export_coll.objects] if export_coll else []
    if not REPORT['export_objects']:
        REPORT['error'] = 'Export collection missing or empty; nothing to push'
        return REPORT

    REPORT['connected'] = utilities.is_unreal_connected()
    if not REPORT['connected']:
        REPORT['error'] = 'Unreal RPC not connected (is the Editor open with remote enabled?)'
        return REPORT

    if args.dry_run:
        REPORT['ok'] = True
        return REPORT

    try:
        result = bpy.ops.wm.send2ue()
        REPORT['operator_result'] = list(result)
        if 'FINISHED' in result:
            # headless pushes land in UE memory but are not saved to disk; force-save.
            from send2ue.dependencies import unreal
            save_cmds = [
                'import unreal',
                'ok = unreal.EditorAssetLibrary.save_directory("%s", only_if_is_dirty=False, recursive=True)' % root,
                'print("SAVE_RESULT:", ok)',
            ]
            save_out = unreal.run_commands(save_cmds)
            REPORT['save_result'] = save_out
            REPORT['ok'] = ('SAVE_RESULT: True' in (save_out or ''))
            if not REPORT['ok']:
                REPORT['error'] = 'push finished but UE save_directory did not report True'
        else:
            REPORT['ok'] = False
            REPORT['error'] = 'send2ue operator did not return FINISHED'
    except Exception as exc:
        REPORT['error'] = '%s: %s' % (type(exc).__name__, exc)
        REPORT['traceback'] = traceback.format_exc()

    return REPORT


try:
    result = main()
except Exception as exc:
    REPORT['error'] = '%s: %s' % (type(exc).__name__, exc)
    REPORT['traceback'] = traceback.format_exc()
    result = REPORT

finish(result, ARGS.json)
