# -*- coding: utf-8 -*-
import unreal

# In original MutableSample project: check what the SAME asset references.
PATHS = [
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Coat",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Basic",
    "/Game/Character/Body/SK_BaseBody",
]

print("=== PROBE3 (source project) ===")
for path in PATHS:
    obj = unreal.load_asset(path)
    print("ASSET:", path, "loaded:", obj is not None)
    if not obj:
        continue
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    opts = unreal.AssetRegistryDependencyOptions(
        include_soft_package_references=True,
        include_hard_package_references=True,
        include_searchable_names=False,
        include_soft_management_references=False,
        include_hard_management_references=False)
    dep = reg.get_dependencies(path, opts)
    print("  deps:", len(dep))
    for d in dep:
        ds = str(d)
        if "Body" in ds or "SK_" in ds or "Skeletal" in ds or "Tutorial" in ds:
            print("    >>", ds)
    if isinstance(obj, unreal.SkeletalMesh):
        skel = obj.get_editor_property("skeleton")
        print("  skeleton:", skel.get_path_name() if skel else "<NULL>")
print("=== PROBE3 DONE ===")
