<!-- doc-audit:skip 历史任务计划，引用为历史事实 -->
# 任务计划：MetaHumanSample 捏脸 + 换装 功能验证（使用 Paragon 官方模型）

> ⚠ **范围注记（2026-11-26）**：本计划针对 `MetaHumanSample` 子工程（含 MutableSample 合并的 Showcase CO），**不适用于主工程** VirtualStudio 的 Mutable 口径——主工程只合并 CO_Basic / CO_Basic_Inst / CO_Character_Head 最小集，无官方 Showcase 关卡。两者勿混读。

## 1. 目标与范围

把 `D:\Unreal\MutableSample` 合并进 `D:\Project\VirtualStudio\MetaHumanSample` 后，验证两项功能在该工程里真实可用：

- **捏脸**：MetaHuman 面部 DNA / Mutable 参数驱动的脸型、肤色、五官变化。
- **换装**：Mutable Customizable Object（CO）的上衣 / 下装 / 鞋 / 发型部件切换。
- **模型来源**：`D:\Project\VirtualStudio\Content\Paragon*`（UE 官方 Paragon 角色）作为被定制的角色资产。

本计划只做「验证 + 让合并后的工程具备可验证条件」，不做无关重构。

## 2. 已确认的现状（不要重复调查）

- `MetaHumanSample/` 是独立 UE 5.8 工程，有自己的 `.uproject`、`Content/`、`Config/`、`Binaries/`（已编译出 `UnrealEditor-MetaHumanSample.dll`）。
- 合并进来的 Mutable 资产确实存在：`Content/Showcase/COs/MetaHuman/CO_MH_Female.uasset`、`Content/MetaHumans/Customization/`（Categories / Parts / DA_Descriptor_MH_Female）、`Content/MetaHumans/Head/SKM_MH_Female_FaceMesh_DNA.uasset` 等。
- **阻塞点**：`MetaHumanSample.uproject` 只启用了 `RigLogic`/`MetaHumanRuntime` 等，**没有启用 `Mutable`、`MutableClothing`、`HairStrandsMutable`**（对比 `D:\Unreal\MutableSample\MutableSample.uproject` 已启用）。`MetaHumanSample/` 下没有 `Plugins/` 目录；Mutable 属引擎内置插件，需在 `.uproject` 里声明启用。
- Paragon 官方模型存在于**主工程** `D:\Project\VirtualStudio\Content\Paragon*`，不在 MetaHumanSample 内。可用角色：
  - `ParagonWraith/Characters/Heroes/Wraith/Meshes/Wraith`（+ Skeleton、多款皮肤）
  - `ParagonSparrow/.../Sparrow/Meshes/Sparrow`（+ Skeleton、多款皮肤）
  - `ParagonSunWukong/.../Wukong/Meshes/Wukong`（+ Skeleton、多款皮肤）
  - `ParagonPhase/.../Phase/Meshes/Phase_GDC`（+ Skeleton）
  - `ParagonShinbi/.../Shinbi/Meshes/Shinbi`（资产很少，候选度低）

## 3. 成功标准（什么算「验证通过」）

1. 编辑器能以命令行方式（`-run=pythonscript` 或 Commandlet）加载 MetaHumanSample 工程且无插件加载错误。
2. `CO_MH_Female` 能被加载并生成（Generate）出有效的 SkeletalMesh 实例，不报错。
3. **捏脸**：至少两组不同面部参数生成的实例，其网格顶点数 / 边界盒 / 参数值确有差异，或参数写入 DNA 后读取回一致。
4. **换装**：至少切换两组服装部件（如上衣 TShirt↔Hoodie、下装 Jeans↔Cargo），生成的实例部件集合 / 材质槽确有差异。
5. 至少 1 个 Paragon 角色网格被引入工程并能被 Mutable 系统加载 / 作为定制目标或参考；记录其 Skeleton 路径与兼容性结论。
6. 产出一份证据报告（日志片段 + 资产路径 + 参数名 + 通过/失败判定）。

## 4. 阶段划分与子代理分工

> 依赖：P0 → P1 →（P2、P3 可并行）→ P4。子代理按下面边界执行，发现新事实回写本文件「2/3 节」。

### P0 环境与可运行性（子代理 A：explore / quick）
- 定位 UE 5.8 安装（`UnrealEditor.exe` / `UnrealEditor-Cmd.exe`），确认能否跑 `MetaHumanSample.uproject -run=pythonscript`。
- 核查 `Binaries/Win64` 现有编译产物是否匹配当前 uproject。
- 输出：引擎绝对路径、可用的无头执行命令模板、是否可行结论。**只读，不写文件。**

### P1 插件配置补全（子代理 B：quick）
- 对比两份 `.uproject`，在 `MetaHumanSample.uproject` 中补齐 `Mutable`、`MutableClothing`、`HairStrandsMutable`（及合并内容需要的 `SkeletalMeshModelingTools`、`GameFeatures`、`ModelingToolsEditorMode` 若清单资产依赖）。
- 保持 5.8 / 现有插件条目不动，只增不删。
- 输出：精确 diff 与理由。**允许改 `MetaHumanSample.uproject` 一个文件。**

### P2 合并资产盘点（子代理 C：explore）
- 列出与捏脸/换装直接相关的全部资产路径与关键参数名：
  - CO：`Content/Showcase/COs/MetaHuman/CO_MH_Female`、`CO_MH_Female_Inst`
  - 描述符 / 类别 / 部件：`Content/MetaHumans/Customization/**`
  - DNA / 面部网格：`Content/MetaHumans/Head/**`
  - 动态 GUI 参数控件：`Content/UI/DynamicallyGeneratedGUI_DGGUI/**`（可读出参数名）
- 输出：资产清单 + 捏脸参数名 + 换装状态/部件名。**只读。**

### P3 Paragon 模型接入（子代理 D：explore + 迁移执行）
- 从主工程 `Content/Paragon*` 选定 1–2 个角色（优先 Wraith / Sparrow），确认 Skeleton 与 Mesh 路径。
- 判断迁移方式：直接复制 `.uasset` 到 `MetaHumanSample/Content/Paragon.../` 后能否在目标工程加载（重定向器 / 依赖缺失风险）。
- 输出：候选角色表、迁移可行性结论、推荐角色与 Skeleton 路径。**先只读评估；迁移动作待 P1 完成后执行。**

### P4 功能验证脚本与执行（子代理 E、F：deep-low，可并行）
- **E（捏脸验证）**：写 Python（UE Python API）脚本，加载 CO / DNA，设置面部参数生成实例，比较两次结果差异，落日志到 `Saved/MetaHumanVerify/face.txt`。
- **F（换装验证）**：写 Python 脚本，切换服装状态生成实例，比较结果差异，落日志到 `Saved/MetaHumanVerify/outfit.txt`。
- 两者都通过 P0 得到的命令模板在 MetaHumanSample 工程上运行；失败时记录具体报错，不改无关代码。

### P5 汇总报告（主代理）
- 收集 P0–P4 证据，写 `Saved/MetaHumanVerify/REPORT.md`，逐项给出 PASS / FAIL / BLOCKED 与证据路径。

## 5. 风险与注意事项

- **最大风险**：Mutable 插件在 5.8 引擎里是否随引擎安装。若引擎未装 Mutable，启用 .uproject 会报缺失插件 → 需回退 P1 改动并标记为 BLOCKED，不要伪造通过。
- Paragon 模型骨架与 MetaHuman 骨架不同，不能直接套用 CO_MH_Female；已用 IK Retarget 管线验证跨骨架重定向（PASS，见 P3），但新建 Paragon 基准 CO 不在本次范围。
- 无头运行若不稳定，退而使用编辑器内 Python 控制台手工执行，并如实标注验证方式。
- 所有验证日志必须真实来自运行输出，禁止手写「通过」字样充当证据。

## 6. 进度记录

- [x] P0 环境确认 — 引擎 `D:\Unreal\UE_5.8`；无头命令可行，但 Mutable 生成需常驻编辑器 + Python 远程执行
- [x] P1 插件配置 — 已补齐 6 个插件，JSON 校验通过
- [x] P2 资产盘点 — CO_MH_Female 编译后 12 参数；参数名/选项已枚举
- [x] P3 Paragon 接入 — Wraith 可加载；直接套 CO 因骨架不兼容 FAIL；IK Retarget 管线（`IK_Wraith` + `RTG_BaseBody_To_Wraith_v5`）验证 PASS，产出 227 帧重定向动画并与源动画逐骨一致
- [x] P4 捏脸/换装验证执行 — 换装 PASS（bounds 差异）；捏脸 PASS（Head 参数切换 4 个 MetaHuman 脸型，bounds 各不相同）
- [x] P5 汇总报告 — `Saved/MetaHumanVerify/REPORT.md`（含第二轮补充定论）

> 子代理两轮共 5 次派发全部因模型访问被禁用 / 余额不足失败，全部工作由主代理直接完成。
