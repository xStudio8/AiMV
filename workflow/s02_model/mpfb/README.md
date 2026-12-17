# workflow/s02_model/mpfb · MPFB 2 + MakeClothes 制衣 PoC

角色/服装实验与试作产物，与 Divine Cut + MustardUI wardrobe 并列，不接 UE 主线。

## 模块职责

用 MPFB 2 + MakeClothes 做角色建模/制衣并列试作：生成多体型人体、跨体型服装复用、换脸部件装配，产出独立试验库。

## 关键文件与入口

- `mpfb_makeclothes_workflow.py` — `python mpfb_makeclothes_workflow.py --doctor` / `blender -b --python mpfb_makeclothes_workflow.py -- --probe` / `blender -b --python mpfb_makeclothes_workflow.py -- --doctor --build [--outfit NAME]`。
- `mpfb_asset_lab.py` — `blender -b --python mpfb_asset_lab.py -- --out <试验库目录>`；多体型人体 + 服装跨体型复用试验。
- `mpfb_asset_lab_b.py` — `blender -b --python mpfb_asset_lab_b.py -- --root <role/hm08 目录>`；补 face 换脸/材质/骨架，产出可出片 assemblies。
- `make_mpfb_blend.py` — `blender -b --python make_mpfb_blend.py -- --build` / `blender -b Assets/mv/pro/lib/char/mpfb.blend --python make_mpfb_blend.py -- --verify`。

## 依赖与边界

- 仅标准库 + 可选 `bpy` + 动态 `bl_ext.blender_org.mpfb.*`；无 sNN、无 `ue/`、无 `contract/` import。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- 尚未接入 FBX/UE：`.mhclo` 需 `load_clothes` 回读，`.obj` 只有静态几何（无骨架/材质/顶点组）。
- docstring 称产物在 `workflow/s02_model/mpfb/trial/`，代码实际写 `Scripts/MV/_debug/mpfb_trial`。
- `make_mpfb_blend.py` 的 `SKIP_FACE={"hair_cap"}`（与 outfit/hair_shell 几何重叠）；烘焙 `.abc` 不能跨体型复用。
