# -*- coding: utf-8 -*-
import unreal

MESH_PATHS = [
    "/Game/Character/Body/SK_BaseBody",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Coat",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Basic",
]

print("=== MUTABLE PROBE2 ===")

for path in MESH_PATHS:
    obj = unreal.load_asset(path)
    print("\nASSET:", path, "loaded:", obj is not None)
    if not obj:
        continue

    if isinstance(obj, unreal.SkeletalMesh):
        skel = obj.get_editor_property("skeleton")
        print("  SkeletalMesh.skeleton:", skel.get_path_name() if skel else "<NULL>")
        try:
            print("  lod count:", obj.get_num_lods())
        except Exception as exc:
            print("  lod count ERR:", exc)
        # preview / imported bounds quick check
        try:
            print("  asset_import_data source:", obj.get_editor_property("asset_import_data"))
        except Exception as exc:
            print("  import data ERR:", exc)

    elif isinstance(obj, unreal.CustomizableObject):
        # Try to read the source node graph via the editor-only property/methods.
        # Different UE versions expose different APIs; probe safely.
        for prop in ("source", "preview_instance", "compiled_object"):
            try:
                val = obj.get_editor_property(prop)
                print("  CO.%s: %s" % (prop, val))
            except Exception as exc:
                print("  CO.%s ERR: %s" % (prop, exc))

print("=== PROBE2 DONE ===")
