# Blender AI 影视短剧制作课程

本课程基于本项目 Blender 影视短剧工作流（`Scripts/MV/workflow/drama/`，
参考开源影视流程移植），把 12 个管线阶段拆成 12 章，从零基础到产出
商业级短剧成片。每章结构固定：**阶段目标 → 管线步骤（命令）→ AI 用法
→ 检查点验收 → 小白易错点 → 本章产出**。

## 课程约定

- 环境：Blender 5.x（本机实测 5.3.0）、Windows、工程根 = 任意 `*.uproject` 所在目录
- 所有命令在工程根运行；Blender 可执行文件由 `MV_BLENDER` 环境变量或 PATH 解析
- 全链路 30fps、4K、AgX 色彩口径，由 `Scripts/MV/workflow/drama/config/spec.py` 单一事实源约束，不得手改场景属性
- 每章结束时必须跑通该章检查点，再进入下一章（上一章 FAIL 不允许继续）

## 学习地图

| 章 | 阶段 | 一句话 | 检查点 |
|---|---|---|---|
| 1 | d00_Plan | AI 前期策划与逐镜计划 | 01 spec |
| 2 | d01_Model | 模型获取与标准化 | 02 role |
| 3 | d02_Rig | Auto-Rig Pro 绑定 | （UNCHECKED，靠 S2 人工复核） |
| 4 | d03_Physics | 布料与物理烘焙 | （UNCHECKED） |
| 5 | d04_Perf | 逐镜表演动画 | 03 perf |
| 6 | d05_Voice | TTS 对白与口型 | 04 voice |
| 7 | d06_Set | 摆场与机位 | 05 camera |
| 8 | d07_Light | 灯光与世界 | 06 light |
| 9 | d08_FX | 特效 | （UNCHECKED） |
| 10 | d09_Render | 渲染输出 | 07 render |
| 11 | d10_Comp | Cryptomatte 合成 | 08 post |
| 12 | d11_Grade | 剪辑调色与商业交付 | D1~D6 矩阵总门禁 |

---

# 第 1 章 d00_Plan：AI 前期策划与逐镜计划

## 阶段目标
把一个故事点子变成**分场表**（`drama_sections.json`）和**逐镜计划**
（`drama_plan.json`），这是全管线唯一的"剧本源数据"，后续所有阶段只认它。

## 管线步骤
1. **写分场表**：用大模型（Claude/GPT/通义等）生成故事大纲后，按契约字段
   手工或让 AI 输出 JSON：每镜必填 `shot_id`、`location`、`characters`、
   `dialogue`、`duration_sec`、`camera`；`fps` 填 30。
2. **校验分场表**：合法数据生成帧区间，非法数据（空标题、fps≤0、重复
   shot_id）必须显式报错——契约实现在 `Scripts/MV/contract/drama_sections.py`。
3. **生成逐镜计划**：用资产匹配结果跑
   `Scripts/MV/pipelines/drama/drama_handoff.py make`，产出 `drama-plan/v1`
   （逐镜 30fps 帧区间）。
4. **产阶段任务**：`python Scripts/MV/workflow/drama/produce.py` 一次性把
   计划裁剪成 d00/d04/d05/d06/d09 各阶段任务 JSON，供后续章节直接消费。
5. **机判注册表**：`python Scripts/MV/workflow/drama/cli.py registry`
   确认阶段结构与磁盘一致。

## AI 用法
- 大纲→分场：把契约字段表直接贴给大模型，让它只输出 JSON（温度调低）。
- 资产匹配：UE 只读扫描产物喂 `drama_asset_catalog`，缺镜头绑定会显式失败，不要编造绑定。

## 检查点验收
01 spec（30fps/AgX/4K/单位/帧范围）：
```bash
blender -b Assets/mv/pro/drama_master.blend -noaudio --python Scripts/MV/workflow/drama/d00_Plan/spec_check.py
```

## 小白易错点
- 让 AI"自由发挥"JSON 字段名——契约不认识就等于没有，先看 `drama_sections.py` 的字段定义。
- 帧区间秒数与帧数混写：分场表存秒，计划阶段统一按 30fps 换算。
- 剧本里写了 `location: 星球大战飞船`——资产目录里没有就永远匹配失败，场景名要先用第 7 章能做的资产校准。

## 本章产出
`drama_sections.json`、`drama_plan.json`、`drama_tasks/*.json`、spec 检查 PASS。

---

# 第 2 章 d01_Model：模型获取与标准化

## 阶段目标
拿到角色/场景模型并**标准化**：米制单位、30fps、AgX、命名前缀
（CH- 角色 / SE- 场景 / LGHT- 灯光 / CAM- 相机 / MUS- 音乐）。

## 管线步骤
1. 获取模型三条路：AI 生成概念图后手工建模、免费资产库（Quixel/BlenderKit）、
   3D 扫描。角色模型进 `Assets/mv/pro/lib/char/<角色名>/`。
2. 打开 `drama_master.blend`，Link（链接）入角色模型 collection，不直接 import 到场景。
3. 标准化检查：单位 METRIC scale 1.0、材质命名带前缀、贴图路径相对化（//）。
4. 跑 02 role check（检查点脚本随产链补齐后启用）。

## AI 用法
- Meshy/Tripo/Kaolin 类文生 3D：生成的模型布料拓扑差，只用于**背景道具**，
  主角必须手工或资产库。
- AI 贴图（Substance AI / Polycam）：贴图分辨率 ≥2K，PBR 四张套图齐全。

## 检查点验收
注册表归属 02 role；模型 collection 内无红名（缺库）资产。

## 小白易错点
- 直接把模型拖进场景再缩放——破坏跨尺度体系（本项目禁止混拼不同尺度模型）。
- 贴图用绝对路径存桌面——换机器全断链，第 12 章 D1 矩阵会 FAIL。
- 模型带 Ngon/破面直接用——渲染黑斑，进 3D 打印式补洞流程。

## 本章产出
标准化角色/场景 collection，命名合规，链接无断链。

---

# 第 3 章 d02_Rig：Auto-Rig Pro 绑定

## 阶段目标
给角色装上"骨骼+控制器"，让第 5 章的动作库能直接套用。

## 管线步骤
1. Auto-Rig Pro 匹配：定位下巴/手腕/脚踝标记点 → Generate Rig。
2. 权重刷：腋下、大腿根、手指是三大重灾区。
3. 绑定产物单独存 `.blend`，主工程 Link 进来（保持本模块"模型归位资产库"约定）。
4. 人工复核：本阶段无自动检查点（注册表 UNCHECKED），靠双人交叉看变形。

## AI 用法
- AI 自动权重（如 rigging 插件的比例预估）初刷，人工只修腋下/腹股沟。
- 表情绑定可用 AI 面部标记预生成，重点核对嘴角与眼皮。

## 检查点验收
UNCHECKED 阶段：人工复核清单（抬臂不破腋、转头不破颈、踢腿不破胯）。

## 小白易错点
- 先刷权重再缩放模型——顺序反了权重全花，永远先定型再绑定。
- 控制器直接给动画师之外的人用——必须只暴露 UI 控制器，隐藏机械骨。

## 本章产出
`<角色名>_rig.blend`（含 ARP 绑定），主工程可 Link。

---

# 第 4 章 d03_Physics：布料与物理烘焙

## 阶段目标
裙子、披风、头发的物理模拟烘焙成缓存，让第 10 章渲染时零模拟开销。

## 管线步骤
1. 加 Cloth 模拟或骨骼物理（KawaiiPhysics 思路的 Blender 等价物：Dynamics 骨骼）。
2. 烘焙点缓存（Point Cache）+ Alembic 导出，存角色目录下 `cache/`。
3. 缓存文件路径相对化，随 `.blend` 一起走。

## AI 用法
- AI 面料生成（织物纹理/材质）提升真实感；物理参数仍用预设库起步。

## 检查点验收
UNCHECKED 阶段：人工抽 3 镜看布料穿模（重点：坐下、转身、跑动）。

## 小白易错点
- 帧范围改了忘重烘——缓存帧区间与场景不符，渲染出鬼影。
- 在 master 上直接烘——必须用副本，烘完只提交缓存与设置。

## 本章产出
`cache/*.abc` 物理缓存 + 模拟设置归位。

---

# 第 5 章 d04_Perf：逐镜表演动画

## 阶段目标
按第 1 章的逐镜计划，给每个镜头的每个角色填上表演动画——短剧与 MV
最大的差异就在这里：**多角色、逐镜绑定**，而不是单曲舞蹈全场套用。

## 管线步骤
1. 读本章任务（d04_Perf 阶段任务 JSON）：每个 shot 的 `start_frame`、
   `end_frame`、`characters` 已经算好（30fps），不要自己掐表。
2. 动作来源三选一：动作库（RealMotion/Mixamo）、AI 视频动捕（用手机拍
   表演视频喂给动捕服务，重定向到 ARP 骨架）、关键帧手工（情绪特写镜）。
3. 每镜一个 Action，命名 `ACT_<shot_id>_<角色>`，帧区间严格对齐任务表。
4. NLA 轨道按镜拼接，镜间留 1 帧缓冲防止串帧。
5. 跑 03 perf check（检查点脚本随产链补齐后启用）核对帧区间与计划一致。

## AI 用法
- 视频→动作：表演者演得再差也比关键帧快；拍侧面+正面两机位，AI 重定向后
  人工只修脚底滑动（foot sliding）。
- 表情库：用 AI 从台词情绪标签预生成表情曲线，唇形留给第 6 章口型系统。

## 检查点验收
03 perf：镜头帧区间 == `drama_plan.json` 帧区间（这层对账由 plan_link 保证，改过计划必须重跑 produce）。

## 小白易错点
- 在镜头区间外加 keyframe——第 10 章逐镜渲染会切掉，白做。
- 多角色共镜时动作源帧率不同（60fps 动捕）不重定时——导入后统一 30fps 重采样。

## 本章产出
逐镜表演 Action + NLA 装配，03 perf PASS。

---

# 第 6 章 d05_Voice：TTS 对白与口型

## 阶段目标
把每镜台词变成**对白音轨 + 字幕 + 口型任务清单**。缺 wav 或镜内无角色
时系统显式失败——这一章的错误绝不允许带进第 10 章渲染。

## 管线步骤
1. **TTS 合成**：`Scripts/MV/workflow/s12_post/tts_adapters/` 支持 mock 与
   可配置 HTTP 后端；音色只用合成或已授权音色（商业合规红线）。
2. **字幕 cue**：`build_cues` 生成 SRT，字幕起点按镜头累计时长对齐——
   空台词镜头后不漂移。
3. **口型清单**：`Scripts/MV/workflow/s04_anim/lipsync/audio_to_lipsync.py`
   输出 `lipsync-manifest/v1`（每镜 wav→动画的帧区间任务）。
4. **挂接 drama 任务**：`plan_link.lipsync_jobs` 把清单转成
   d05_Voice 阶段任务 JSON；在 VSE 里铺 SOUND strip。
5. **覆盖率机判**：04 voice check 跑对白并集覆盖率，<90% FAIL。

## AI 用法
- TTS 选声：同一角色全剧一个音色，存 `voice_map.json` 防串音。
- 台词改写：让 AI 把书面语改成口语（TTS 念起来自然），但**不改事实内容**——口型与字幕以本章产物为准。

## 检查点验收
04 voice：对白并集覆盖率 ≥90%（WARN）/ ≥95%（PASS）；缺 wav 直接 FAIL 不落半成品。

## 小白易错点
- wav 时长与镜头时长不匹配——字幕漂移到下一镜，先对时长再合成。
- 用真人音色克隆没拿授权——商业交付的法律雷区，零容忍。

## 本章产出
对白 wav 集、SRT 字幕、`lipsync-manifest/v1`、VSE 对白轨覆盖 ≥90%。

---

# 第 7 章 d06_Set：摆场与机位

## 阶段目标
按分场表的 `location` 把场景装起来，按 `camera` 字段放机位。

## 管线步骤
1. 读 d06_Set 阶段任务 JSON（每镜 location/camera 视图）。
2. 场景装配用 GN（几何节点）分布场实例化：草、树、 crowd 用实例，不复制实体。
3. 机位命名 `CAM-<shot_id>`，逐镜锁定位置与焦段；镜与镜之间不共用相机 keyframe。
4. 跑 05 camera check：每镜至少一台相机、相机有动画或约束。

## AI 用法
- AI 生成 HDRI（天空/氛围）与环境概念图，照着摆；布局密度交给 GN 预设。

## 检查点验收
05 camera：镜头清单齐、每镜机位存在、跨镜不串。

## 小白易错点
- 相机手动 keyframe 与约束混用——逐镜锁定原则：一镜一相机一来源。
- 场景实体复制铺 crowd——面数爆炸渲染崩，一律 GN 实例。

## 本章产出
逐镜场景装配 + `CAM-<shot_id>` 机位体系，05 camera PASS。

---

# 第 8 章 d07_Light：灯光与世界

## 阶段目标
三点光体系（主光/辅光/轮廓光）+ World 环境，逐镜情绪可复现。

## 管线步骤
1. 世界节点打底（HDRI 或渐变），黑底必须显式设计而非默认。
2. 每镜三点光：主光定情绪（正/侧/逆），辅光比 1:3，轮廓光分离人物与背景。
3. 灯光命名 `LGHT-<shot_id>-<key|fill|rim>`，走 Link 体系不散落。
4. 跑 06 light check：≥1 盏灯 + World 节点存在。

## AI 用法
- 用 AI 概念图（电影截图风格）反推光位——把图给灯位排布建议模型或自己临摹。

## 检查点验收
06 light：灯与 World 检查 PASS；人工抽镜看肤色曝光（AgX 下 0.5~0.8 中灰）。

## 小白易错点
- 拉曝光补偿救灯光——先修光比再谈曝光，AgX 下过曝拉不回来。
- 逐镜灯光全在一处 keyframe——镜与镜光位差异靠 collection 切换，不靠动画灯。

## 本章产出
三点光体系 + World 环境，06 light PASS。

---

# 第 9 章 d08_FX：特效

## 阶段目标
发光、烟尘、魔法等特效层，与主场景解耦，渲染时单独 AOV 输出。

## 管线步骤
1. Emission 体系起步（参考开源流程：发光球环 + maxLum 上限约束）。
2. 烟火水用 Mantaflow 模拟，烘焙缓存归位角色/场景目录同级 `fx_cache/`。
3. 特效与表演帧区间对齐（读 d04_Perf 阶段任务 JSON 的帧表）。

## AI 用法
- AI 生成特效贴图序列（火焰/魔法阵），贴到 emission 面片上——比模拟快十倍。

## 检查点验收
UNCHECKED 阶段：人工抽镜看亮度溢出（maxLum 约束）与帧对齐。

## 小白易错点
- 特效亮度超阈值——AgX 会压但色相会偏，遵守 maxLum 约束。
- 模拟缓存没烘就渲染——第 10 章逐镜渲染时特效全丢。

## 本章产出
特效层 + 烘焙缓存，帧区间与表演对齐。

---

# 第 10 章 d09_Render：渲染输出

## 阶段目标
逐镜渲染 EXR/序列帧，产物结构可被第 11 章合成树直接吃进。

## 管线步骤
1. 渲染设置只来自 SPEC（3840x2160@100%、30fps、PNG RGBA 预览口径，
   成片用 EXR 多层），改场景不 grill 设置文件。
2. 逐镜目录：`render/<日期>/<shot_id>/`，帧文件名带帧号（`f_####.png`）。
3. 先渲样张：每镜首帧低采样确认构图/光效，再全镜渲染。
4. 跑 07 render check：输出格式/分辨率机判。

## AI 用法
- AI 降噪（OptiX/NeRF 类后处理）允许低采样渲染，节省一半时间；
  噪声过大的镜头优先修灯光而不是拉采样。

## 检查点验收
07 render：D5 视图（格式/分辨率）PASS；产物目录可被 filmplan 定位。

## 小白易错点
- 渲染目录散在桌面——filmplan 找不到素材，一律进工程渲染根目录。
- 忘记渲染 Cryptomatte 层——第 11 章合成无法按对象抠像，重渲。

## 本章产出
逐镜渲染帧序列（含 AOV/Cryptomatte 层），07 render PASS。

---

# 第 11 章 d10_Comp：Cryptomatte 合成

## 阶段目标
在合成场景（`comp_scene.blend` 思路）里搭合成树：EXR 输入 → 分层调校 → 输出。

## 管线步骤
1. 读入第 10 章逐镜 EXR（Image 序列节点）。
2. Cryptomatte 按角色/道具抠像：角色单独调色，背景单独做雾。
3. 合成树模板化：输入层/处理层/输出层三段，跨镜只换输入。
4. 跑 08 post check：输出总线（格式/色彩）机判。

## AI 用法
- AI 去瑕疵/补帧（光流插帧）放合成树末端节点，可开关可回滚。

## 检查点验收
08 post：输出总线 PASS；抽镜确认抠像边缘干净（发丝级放大看）。

## 小白易错点
- 在合成里"顺手"改构图/裁切——构图是第 7 章机位的事，合成只管像素质量。
- 色彩口径在合成里又改一次——全链 AgX 单一口径，合成树只做相对调整。

## 本章产出
逐镜合成产物（单镜成片），08 post PASS。

---

# 第 12 章 d11_Grade：剪辑调色与商业交付

## 阶段目标
VSE（视频序列编辑器）把逐镜合成产物装配成片，跑完全部矩阵门禁，交付商业级成片。

## 管线步骤
1. **对账基准**：镜头起点按镜头累计时长排布（与第 6 章字幕同一套对账逻辑），空镜头不跳拍。
2. **VSE 装配**：逐镜合成产物铺视频轨，对白铺音轨，字幕轨挂 SRT。
3. **调色**：整段统一 look（AgX 下用 look/曲线做轻微风格化），单镜偏差用合成树解决，不在 VSE 里逐镜改色。
4. **矩阵总门禁**：
```bash
blender -b Assets/mv/pro/drama_master.blend -noaudio --python Scripts/MV/workflow/drama/matrix.py
```
   D1 装配断链 / D2 表演 / D3 对白覆盖 ≥90% / D4 灯光 / D5 渲染输出 / D6 交付规格，任何 FAIL 必须回对应章节修完重跑。
5. **doctor 终检**：`python Scripts/MV/workflow/drama/cli.py doctor`，
   registry 与 master 规格双 PASS 才出片。
6. 交付物：母版视频（4K 30fps）、逐镜 EXR 归档、SRT 字幕、音频分轨。

## 商业交付篇：从"能看"到"能卖"

- **合同合规**：音色授权（第 6 章）、资产许可（第 2 章）、AI 生成物披露条款，逐项进交付清单。
- **验收标准写进合同**：分辨率/帧率/色彩口径直接引用 `Scripts/MV/workflow/drama/config/spec.py` 的值，避免口头约定。
- **归档**：master + 缓存 + 渲染产物 + 报告（`Saved/MV/Log/`）整包归档，客户改稿时从对应章节重跑，不从头再来。
- **迭代纪律**：任何上游修改（改词/换角色），按依赖方向重跑下游章节并复跑 D1~D6 矩阵——管线存在的意义就是让改稿成本可控。

## 小白易错点
- 跳过矩阵直接给客户看成片——D3 对白缺一段、D1 贴图断链这种事故全部暴露在客户面前。
- 成片另存工程外路径——归档失败等于项目丢失。

## 本章产出
母版成片 + 全部门禁 PASS + 交付归档包。

---

# 课程完成标准

学完本课程并独立跑通一轮，你应该能：

1. 用 AI 完成策划→分场→逐镜计划的全数据链（第 1 章）；
2. 让每个阶段的产物通过对应检查点，而不是凭感觉宣布"做完了"（各章检查点）；
3. 理解并执行**负例闭环**：故意破坏一条规格，看 doctor/matrix 如实报 FAIL，再修复恢复 PASS；
4. 交付一版能通过 D1~D6 矩阵总门禁的商业级短剧。
