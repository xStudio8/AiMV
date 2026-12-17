# workflow/s02_model/wardrobe · 衣柜资产构建

Tifa 完整套与通用 wardrobe 构建、MustardUI 换装登记/切换、回传 CC5 的导出工具。

## 模块职责

把角色服装组装成干净 .blend + FBX，按 MustardUI outfit pieces 规范搭建/切换 wardrobe 资产库，并把服装部件导出为 CC5 兼容 FBX 回传。

## 关键文件与入口

- `build_tifa_complete.py` — `blender.exe -b --python build_tifa_complete.py -- --out <目录>`；Tifa FBX 组装干净 .blend + FBX（中间产物）。
- `build_wardrobe.py` — `blender -b <role_divine_physics.blend> --python build_wardrobe.py -- --save <out.blend>`；搭建 wardrobe 资产库并按 MustardUI outfit pieces 规范登记。
- `switch_wardrobe.py` — `blender -b <role_wardrobe.blend> --python switch_wardrobe.py -- --outfit divine_sakura` / `-- --outfit original --save <out.blend>`；切换/校验 outfit 并产出换装状态契约。
- `export_wardrobe_to_cc.py` — `blender -b --python export_wardrobe_to_cc.py -- --wardrobe "Assets/mv/pro/lib/char/hm08/outfit" [--id divine_green] [--keep-rig]`；outfit.blend → CC5 兼容 FBX（回传链第 1 段）。

## 依赖与边界

- 全部标准库 + `bpy`（`build_wardrobe.py` 另用 `bmesh`）；无 sNN、无 `ue/`、无 `contract/` import。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- `build_tifa_complete.py` 与 `export_wardrobe_to_cc.py` 均置 `FBX_UE_READY=False`：前者没有 UE 导入消费链（三个导入脚本扫描根不覆盖 `_ready`），旧 docstring 声称「可直接进 UE」无证据；后者服装部件只回传 CC5，`import_cc5.py` 明确排除 wardrobe 目录。
- `export_wardrobe_to_cc.py`：CC5 入库需在 CC5 内手动走「创建服装」流程（自动化边界）。
- `build_wardrobe.py` 要求干净输入（已有 Wardrobe collection 即报错），`quick_setup` 不可用、physics_items 保持 0；`switch_wardrobe.py` 不传 `--outfit` 为只读校验，原生切换失败时兜底手动显隐。
