# 音乐MV、短片自动化Pipeline

## 目录结构

顶层结构（Scripts 根已收口：仅本文件与 MV/、Docs/ 目录；备份统一放 Saved/MV/_Bak/，
MV 管线入口 bat/cmd——render_mv.bat、render_fs_*.bat、editor_run_*.bat、
memreport.bat 等——与 mutable_probe 探针（tools/）、VSK 脚本（vsk/）均移入 Scripts/MV）
```
MV/
│
├─ mv_pipeline.py                 # 公开入口 1：组装（AGENTS.md/README 直接引用，路径不动）
├─ render_mv.py                   # 公开入口 2：渲染（同上）
├─ verify_mv_pipeline.py          # 公开入口 3：总门禁（同上）
├─ pipelines/orchestration/mv_pipeline_song.py / mv_pipeline_batch.py  # 单歌 / 多歌编排（配置驱动）
│
├─ mv_*.py                        # 8 个兼容 shim（内核实现已迁到 contract/ ue/ tools/dcc_blender/）
│
├─ contract/                      # 纯数据契约：handoff / paths / sections / outfit_map（不 import unreal / bpy）
├─ tools/dcc_blender/                   # core + write_handoff + send2unreal（send2ue 无头自动推送角色到 UE）
├─ ue/                            # report log common timeline spawnable preflight import_handoff pipeline render_mv；XCC_Standard（XCC 参考骨架标准化 PoC：骨骼映射 / 服装槽拆分 / FBX 导出，UE 专有）
│   └─ stages/                    # STAGE 注册表 + 调度内核（registry.py / core.py）
├─ workflow/
│   ├─ __init__.py                # 兼容 shim → ue.stages.registry
│   ├─ _runner/                   # 调度器入口 run_stage.py（四动作 + 报告）
│   ├─ s01_preprod/               # 前期：分镜 / 节奏 / 音乐对齐
│   ├─ s02_model/                 # 角色与道具建模
│   │   └─ adapters/{mmd,cc5,humgen}/
│   ├─ s03_rig/                   # 角色 Rig 绑定
│   ├─ s04_anim/                  # 角色动画
│   ├─ s05_set/                   # 场景资产
│   ├─ s06_pcg/                   # 程序化生成
│   ├─ s07_fx/                    # 特效
│   ├─ s08_light/                 # 灯光
│   ├─ s09_camera/                # 相机
│   ├─ s10_color/                 # 色彩管理
│   ├─ s11_render/                # 渲染
│   └─ s12_post/                  # 后期
│
├─ pipelines/                     # 跨 ≥2 个阶段的一次性编排
├─ vendor/                        # 第三方原样代码（只读，不改）
├─ qa/                            # 验收与门禁
├─ pipelines/orchestration/mv_pipeline_song.py   # 歌曲驱动总编排器（--real 真实调用 UE；默认只校验）
├─ config/character_presets/      # 歌曲 → 角色预设数据（源码，随 git）
├─ pipelines/tests/               # 纯 Python 单测（python -m unittest discover -s pipelines/tests -t .）
├─ acom/                          # ACOM AnimationSample 换角/重绑定 + 通用 MRQ 渲染脚本集
└─ tools/                         # 编辑器菜单工具与一次性驱动（被 menu/bat 调用，非现役管线）
```

七个桶的准入规则，一句话各自：
桶	能进什么	不能进什么
根（3 入口 + 8 shim）	只有公开命令与一个发布周期的兼容 shim；实现分别在 contract/ ue/ tools/dcc_blender/ workflow/	新业务代码
workflow/sNN/	只服务该阶段的实现与 step	跨阶段的装配逻辑
pipelines/	按顺序调多个阶段的编排器	具体的建模/渲染实现
vendor/	别人的代码原样放入（MCP server、MIT 材质库、DAW 工具）	我们改过的适配器（那属于 adapters/）
qa/	只读验收、门禁、体检	会写资产的脚本
tools/	编辑器菜单注册、GUI 驱动、被 bat 点名的一次性工具	日常管线步骤（去 workflow/ 或 pipelines/）
legacy/ 已于 2026-11-20 清空：可用代码并入 ue/ pipelines/ qa/ tools/，一次性探针删除（git 可恢复）
阶段包内部（固定四件套，不许多）
workflow/s04_anim/
  __init__.py      # STAGE = {id,name,doc,sides,status,inputs,outputs,steps,legacy_ids}
  steps.py         # validate / inspect / correct / fix 四个动作，注册给 _runner
  dcc_*.py         # Blender 侧实现
  ue_*.py          # UE 侧实现
  data/            # 该阶段的小数据（exemplar json），可选
规则：
- 目录名必须带 s 前缀，否则 import workflow.s01_preprod 不合法。
- 不许出现 utils.py / __main__.py / 子包（adapters/ 除外）；入口只允许 _runner/run_stage.py 和根目录那 3 个。
- planned 阶段只有 __init__.py，没有 steps.py，--list 打 planned，--step all 跳过，注册表检查报 WARN 不报 FAIL。
- 运行产物不进源码树，落在 Saved/MV/Log/<date>/stages/<stage>_<action>.json（复用现有 mv_report envelope）。
现有 16 个目录的去向
现目录	去向
suno/	stages/s01_preprod/
mmd/	stages/s02_model/adapters/mmd/（3 个现役）+ 已删除（27）
cc5/	s02/adapters/cc5/（导入导出换装）+ s08_light/（light beats）+ vendor/cc5-mcp-server/（14）
humgen/	s02/adapters/humgen/
retarget/	s03_rig/（1）+ s04_anim/（4）+ qa/（1）+ 已删除（27）
animation/	s04_anim/（2）+ 已删除（24）
ue/	s02_model/（材质 PBR）、s11_render/（MRQ）、pipelines/（总装）、qa/（handoff）、vendor/UnrealMaterialGeneration/
ue_stage/	stages/_runner/
ude/	pipelines/ude/（4）+ qa/（2）
chuying/	s02_model/、s09_camera/、qa/、pipelines/chuying/
blender/	各阶段 dcc_*.py（约 30）+ pipelines/（装配器）+ qa/（doctor/steps）+ 已删除（其余）
asset_audit/	qa/asset_audit/
sequence/	已删除
_debug/	tools/（在用 40 个）+ 其余已删除
*/debug/	已删除
根目录 11 个 py	3 公开入口 + 8 内核模块
根目录 8 个 md	并入 Scripts/MV/README.md；重复的已删除
blender/pipeline/（layout/breakdown/build/bindings/anim/cams/master/render/check）不用保留：它的十个模块正好是 s01/s02/s03/s04/s09/pipelines/s11/qa 的种子，按阶段拆掉。
依赖方向
contract/  ←  tools/dcc_blender/  ue/  ←  workflow/  ←  pipelines/
   ↑              ↑                  ↑              ↑
   └────────────  qa  ───────────────┴──────────────┘        （qa 只读，谁都可以调）
三条 import 规则：
1. workflow/* 只 import contract/ 和本包内文件；阶段之间不互相 import。
2. ue/ 不许 import bpy / 启动 blender.exe；tools/dcc_blender/ 不许 import unreal；两边都要用的东西 → 提到 contract/。
3. pipelines/* 可以 import 任意层；阶段永远不知道编排者的存在。
这条规则会立刻暴露几个越界点：three_point_light 被相机/渲染/预览脚本引用（说明那些脚本其实是 pipeline 或 preview），make_mv 被渲染脚本共用（渲染底座，归 s11 内部），fbx_contract 被 Blender 导出和 doctor 共用（所以上提到根）。
对外命令面
命令	变化
Scripts/MV/mv_pipeline.py	路径不变，内部调 ue/pipeline.py；MV_HANDOFF 走 handoff 流程
Scripts/MV/render_mv.py	路径不变，读 workflow/s11_render/render_config.py
python Scripts/MV/verify_mv_pipeline.py	路径不变，新增“阶段 8 阶段契约”
Scripts/MV/ue_stage/run_stage.py	变为 Scripts/MV/workflow/_runner/run_stage.py（全仓只有 CLEANUP_LIST.md 引用）
各 *.ps1 / Blender 一键脚本	路径随阶段移动，同一次提交更新 blender/README.md
里程碑（目录逐步成形，每步可回滚）
里程碑	目录变化	验收
M0 骨架	只建 stages/ + __init__.py 注册表（12 条），--check 校验	verify_mv_pipeline.py 多一节 PASS
M1 runner	ue_stage/ → stages/_runner/；7 个 step 落到各阶段 steps.py	--step all --action validate 逐 step verdict 与拆分前一致
M2 拆巨块	setup_mv_project / mv_pipeline_ue / mv_pipeline_sections_fill 的灯光相机段落下沉	重跑三条管线，产物帧数不变
M3 整目录搬迁	mmd retarget animation ue ude chuying blender 现役文件按表归位	verify_mv_pipeline.py 全绿（除既有基线 FAIL）
M4 冷冻	一次性探针删除；在用工具迁 tools/；文档合并	全仓 grep 无 legacy 被 import
Assets/、Content/、Docs/、Plugins/、Content/Python/ 本次一行不动。s12 后期要吸收 Content/Python/mv_render_executor.py，放在 M3 之后单独做。
这一轮不定的细节
留到下一轮补：每个阶段的 inputs/outputs 字段与 schema、STAGE 字典的最终字段、_runner 的动作分发细节、s10/s12 薄模块的边界、fbx_contract 上提后的 import 改法、vendor/dance-of-the-sugar 是否留在 MV 目录、unpack_ue_pak.py 挂 s02 还是独立工具、以及工具目录的判定清单。