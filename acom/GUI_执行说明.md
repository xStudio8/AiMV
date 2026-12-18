# PBR/NPR 材质模板体系 — 执行说明

## 背景
无头 UE（`-NullRHI`）下**可以**构建母材质（2026-11-16 实测通过），不必强制走 GUI。

早先误以为「无头不能建材质」，真实卡死点是 `mat.get_editor_property('expressions')` 这类反射读取
（`probe_simple_material.py` 定位）。`build_material_templates.py` 已删除该调用，改用
`EditorAssetLibrary.does_asset_exist()` 做幂等判断，3 个母材质在无头下全部编译保存成功。
GUI 方式仍保留作为可选入口，但非必需。

## 第 3 步：构建母材质（GUI 里跑一次）

1. 打开 UE 编辑器（你已开着的那个）
2. 菜单 `Tools → Debug → Python Console`（或 Output Log 底部的 Python 命令行）
3. 粘贴执行：

```python
exec(open(r'D:\Project\VirtualStudio\Scripts\MV\acom\build_material_templates.py', encoding='utf-8').read())
```

4. 等待编译完成（Output Log 看 `===ACOM_BMT=== DONE`）
5. 确认生成 3 个母材质：`Content/MV/MaterialTemplates/M_TPL_PBR`、`M_TPL_NPR`、`M_TPL_Outline`

母材质说明：
- **M_TPL_PBR**：BaseColor×Tint / Normal / Roughness / Metallic / AO / Emissive×Strength
- **M_TPL_NPR**：Toon 阶梯（NdotV → Floor 量化，ToonSteps 参数）+ ShadowRamp + Fresnel 边缘光
- **M_TPL_Outline**：VertexNormal 外扩（OutlineWidth）+ 纯色，TwoSided（用于第二材质槽/描边 mesh）

## 第 2 步：导入即套模板

### 方式 A：GUI 里导入并自动指派（推荐）
选中要导入的文件后，在 Python 控制台：

```python
IMPORTS = [r'D:\path\to\model1.fbx', r'D:\path\to\model2.fbx']
DEST = '/Game/MV/Characters'
exec(open(r'D:\Project\VirtualStudio\Scripts\MV\acom\import_and_assign.py', encoding='utf-8').read())
```

### 方式 B：批量导入目录（无头也可）
```bat
set MA_IMPORT_DIR=D:\Assets\models
set MA_DEST=/Game/MV/Characters
python ... （通过 acom_import.bat，或直接 GUI 控制台设环境变量后跑 import_and_assign.py）
```

导入后自动：识别 mesh → 按名字分类 PBR/NPR → 生成 MIC → 指派 → 保存。

## 第 1 步：批量重套模板（已有资产）

先 DRY RUN 看分类（不修改）：
```bat
acom_br.bat   （已设 MA_DRY_RUN=1）
```

正式执行（去掉 MA_DRY_RUN）：
```bat
set MA_DRY_RUN=
set MA_SCAN_DIR=/Game/MV/_AnimProbe2
acom_br.bat
```

## 分类规则（material_auto_assign.py 的 NPR_KEYWORDS）
含以下关键词 → NPR，其余 → PBR：
`目 / 瞳 / 白 / 涙 / hl / eye / face / hair / outline / toon / 眉毛 / 口`

可在 `NPR_KEYWORDS` 元组里增删。

## 当前验证状态（2026-11-16，全链路已通）
- 母材质：3 个（`M_TPL_PBR` / `M_TPL_NPR` / `M_TPL_Outline`）无头编译保存成功 ✓
- DRY RUN 扫描 `/Game/MV/_AnimProbe2`：发现 1 网格，分类 PBR=1 NPR=0 ✓
- 正式批量指派：`SUMMARY 1/1 assigned` ✓
- 独立进程持久化复核：mesh 材质槽 = `MI_SourMiku_Dance_0060_5516_PBR`、父类 = `M_TPL_PBR` ✓

### 资产级材质指派的正确 API（血泪坑）
`SkeletalMesh` / `StaticMesh` **资产**没有 `set_material()`（那是组件 API）。正确做法：
1. `prop = 'materials'`（骨骼）或 `'static_materials'`（静态）——元素是 `SkeletalMaterial` / `StaticMaterial` **结构体**。
2. 改结构体的 `material_interface` 字段。**关键**：UE Python 结构体数组元素是按值返回的临时副本，
   必须收集到**新列表**再 `set_editor_property(prop, newmats)`；改原列表不生效（同进程读回仍是旧值）。
3. 写回后必须读回校验 + `save_asset`。相关探测脚本：`probe_set_mesh_materials_v2.py`、`diag_material_persist.py`。

## 统一工具链（Paragon 黄金标准，2026-11-17）
**以后所有导入模型统一走这一套**（Epic 官方 5 角色实测提炼，见 `Docs/3D角色动画/PBR/`）：

```bat
:: 单模型 / 批量升级
set PP_TARGETS=/Game/CC5/Tifa_ARP/Tifa_ARP        :: 或 set PP_SCAN_DIR=/Game/CC5
set PP_DRY_RUN=1                                  :: 先干跑
acom_pp.bat
```

- `paragon_material_pipeline.py`：统一入口（`PP_TARGETS` / `PP_SCAN_DIR` / `PP_STYLE=mixed|pbr|npr`）
- `fix_model_materials.py`：实现层（贴图迁移 + 语义分类 + 结构体写回 + usage flag），暴露 `upgrade_assets()`
- `import_cc5.py` 已挂钩：导入后自动升级（设 `CC5_SKIP_MATERIAL=1` 跳过，失败只 WARN 不影响导入）
- 混合风格：皮肤/眼/牙 → PBR，头发/服装 → NPR。已成功升级 Tifa/CC3/SourMiku/Miku 四角色并复核持久化。

**废弃工具（勿用）**：`ue_material_templates.py`、`auto_character_setup.py`、`pbr_loader.py`
（旧 `M_PBR/M_NPR` 体系，资产已不存在、API 错误）；`material_auto_assign.py` /
`import_and_assign.py` / `batch_reassign_materials.py` 为半废弃旧支链（分类/命名不同、母材质缺失回退 WorldGrid）。

## 与现有角色资产的关系
- `Content/CC5/`：原 Phong 材质角色**已于 2026-11-17 升级为 PBR/NPR**（见上），不要再当"未处理"重复重套。
- `Content/CC_Shaders/`：Reallusion CC 官方着色器库（`RL_HQSkin` 等 14 母材质，参数 231+，依赖 RLPlugin 填参），
  作为**参考标杆**不直接套用（MV 场景用不到其游戏交互参数，且核显填不满参数会崩）。
- XandraCharacterCreator（`/Game/XANDRA/`）：捏脸 + 换装系统靠主材质 + `T_Hide*_MASK` 遮罩，
  套通用母材质会破坏换装逻辑，**保持原样**。

本模板体系定位为**外部 MMD/FBX 导入模型的默认材质方案 + CC5 角色升级**；XANDRA 保持原样。
渲染出片见 `Scripts/MV/workflow/s11_render/README.md` 与 `Scripts/MV/render_mv.py`（通用渲染入口），
风格化渲染细节见 `Scripts/MV/workflow/s11_render/Docs/UE-风格化渲染.md`。
