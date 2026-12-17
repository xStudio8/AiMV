# -*- coding: utf-8 -*-
import unreal

PATHS = [
    "/Game/Tutorials/5_8/BasicCO/CO_Basic",
    "/Game/Tutorials/5_8/BasicCO/CO_Basic_Inst",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Basic",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Basic_Inst",
    "/Game/Tutorials/5_8/BasicCO/mu_PBR_Coat",
]

print("=== MUTABLE PROBE ===")

for path in PATHS:
    obj = unreal.load_asset(path)
    print("\nASSET:", path)
    print("  loaded:", obj is not None)
    if not obj:
        continue
    print("  class:", obj.get_class().get_name())

    # dependency / referencer info via asset registry
    try:
        registry = unreal.AssetRegistryHelpers.get_asset_registry()
        dep = registry.get_dependencies(path, unreal.AssetRegistryDependencyOptions(
            include_soft_package_references=True,
            include_hard_package_references=True,
            include_searchable_names=False,
            include_soft_management_references=False,
            include_hard_management_references=False))
        print("  dependencies count:", len(dep))
        for d in dep:
            print("    dep:", d)
    except Exception as exc:
        print("  dep query ERR:", exc)

    # customizable object specifics
    if isinstance(obj, unreal.CustomizableObject):
        try:
            groups = obj.get_editor_property("groups")
            print("  groups:", len(groups) if groups else 0)
        except Exception as exc:
            print("  groups ERR:", exc)

print("=== PROBE DONE ===")
