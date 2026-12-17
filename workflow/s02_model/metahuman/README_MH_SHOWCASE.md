# MetaHuman + Mutable Showcase 测试执行方案

> 命令行已完成的验证见 `Saved/MV/Log/20261119/mh_full_test_result.txt` 与
> `mh_deep_test_result.txt`、`mh_mutable_showcase_result.txt`。
> 本文档覆盖**只能在完整编辑器内执行**的深度测试项。

## 前置条件（命令行已确认）

- [x] Mutable 插件族启用（MutableClothing / MutableDataflow / MutableExtensionExample / MutablePopulation）
- [x] `r.SkinCache.CompileShaders=True`（Config/DefaultEngine.ini:233）
- [x] MetaHuman 示例包 4.1.0（Ada/Taro + Common 共享库）
- [x] MorphsPlayer 插件版本已修为 5.8.0（需重启编辑器生效）
- [ ] Groom 插件：引擎自带 HairStrands 已启用（如报错检查 `Support Compute Skin Cache` 项目设置）

## 测试序列（编辑器内）

### 1. Showcase 关卡
官方 Mutable Showcase 关卡未合并进本项目（仅有 MutableSample 最小集
CO_Basic / CO_Basic_Inst / CO_Character_Head）。若要跑官方演示需先合并
Mutable Showcase 示例包；本方案基于现有资产。

1. 打开 `Content/MetaHuman/Levels/MH_Turntable`
2. 放置 `BP_Ada` / `BP_Taro`（Ada=女性、Taro=男性）

### 2. 捏脸（ControlRig/DNA 路线，非 morph）
- MetaHuman 4.1 人脸网格 **无 morph targets**（实测 0 个），捏脸走
  Face_ControlBoard_CtrlRig / DNA
- 编辑器内：双击 BP_Ada → MetaHuman Character Editor → Face 面板
  - 全局：GlobalDelta / HighFrequencyDelta / HeadScale 滑杆
  - 分区：眉/眼/鼻/嘴/下巴逐项调整
- Python 可用接口（完整编辑器内）：
  `unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)`
  → `try_add_object_to_edit(bp)` → `get_preview_collection()`
  （commandlet 下无此属性，已实测）

### 3. 换装（三种路径）
- **MH 官方 Wardrobe**：BP 细节面板 Wardrobe 区块换 Tops/Bottoms/Shoes
  （Common 库已实测 19 个资产，网格级 `set_skeletal_mesh` 替换 3/3 成功）
- **XANDRA 数据表**：`DT_Standard_Outfits` 等表驱动
  （BP_Character_Custom + WBP_WardrobeItemButton UI）
- **SchoolGirl 同骨架 4 套**：`SK_SchoolGirl_{School,Casual,Dress,Sport}Outfit`
  轻量回归

### 4. 体型 由瘦到胖
- 依赖 Mutable Showcase 示例包（体型 morph 参数）——**未合并，当前缺失**
- 合并后：CustomizableObjectInstance float 参数
  `set_float_parameter_selected_option(参数名, 0.0→1.0)` 逐档验证
- 重点观察：服装网格是否跟随身体形变（Mutable 自动重生成）

### 5. 发型 / 妆容 / 肤色
- 发型：Groom 资产 + `*_Archetype_Binding` 绑定（换发后若网格结构变化
  需重烘 GroomBinding）
- 妆容/肤色：Ada/Taro 的 `Materials/` 下 MI_ 材质实例参数

### 6. LOD 矩阵
- 视口 Player Commission Settings 或 `r.SkeletalMeshLODBias` 逐级切换
- 检查：LOD0→最低 LOD 的面部细节、服装裁片、groom 密度退化

### 7. 行走 / 说话
- 行走：GASP 动画重定向到 `metahuman_base_skel`
  （Common 库自带 `RTG_MetaHuman_m_med_nrw` 重定向资产）
- 说话：PoseLibrary Visemes 口型（约 27 个）+ MorphsPlayer 播放
  （插件已修复，重启编辑器后可用）；或 MetaHuman Animator 音频驱动

## 结果判读
每次编辑器测试后在 Output Log 过滤 `===MHTEST===` / `===MHDEEP===` 标记，
报告落盘 `Saved/MV/Log/<日期>/`。

---

## 命令行验证执行记录（2026-11-19，三套脚本全部跑通）

### 已验证（命令行，报告见 Saved/MV/Log/20261119/）

| 验证项 | 脚本 | 结果 |
|---|---|---|
| 关键资产存在性（9 项） | mh_full_test.py | PASS |
| Ada/Taro Face/Body morph 枚举 | mh_full_test.py | 探明：gen4 网格 morph=0，捏脸走 ControlRig/DNA |
| Common 库换装网格级替换（3 变体） | mh_deep_test.py | PASS 3/3 |
| Showcase.umap 加载 + 16 个 CustomizableSkeletalComponent 枚举 | mh_showcase_level_test.py | PASS（关卡级组件随关卡序列化保留） |
| 合并包注册表扫描 + 43 个 CO 清单 | mh_merge_verify.py | PASS 零缺失 |
| COI_Character 实例 float 参数 set/get 机制 | mh_mutable_showcase_test.py | 机制可用（回读验证 0.0 档 ok） |
| MetaHumanPerformance 类可用性 | mh_audio_feasibility_test.py | 类存在（MetaHumanPerformance 等） |

### commandlet 环境已探明的边界

1. **gen4 捏脸不走 mesh morph targets**（实测 Ada/Taro Face/Body morph=0），走 ControlRig/DNA
2. `MetaHumanCharacterEditorSubsystem` 在 commandlet 的 unreal 模块中不存在——DNA 捏脸只能完整编辑器内做
3. BP_Ada/BP_Taro 生成 Actor 构造脚本不执行（只出 BillboardComponent）——角色级组件测试必须编辑器/关卡反序列化
4. Showcase 关卡内 16 个 CustomizableSkeletalMeshComponent 的参数面在 commandlet 下不暴露
   （组件持有 CustomizableObjectInstance 对象，float API 存在，但 contains/set 全类型候选未命中——
   参数 ID 需在编辑器 Details 面板确认）

### GUI 待办清单（编辑器内，按用户精简版方案）

**模块 1 捏脸**（MetaHuman Creator 面板）：
双击 BP_Ada → Face/Skin 选项卡拖滑杆 → 网格实时变形 → Save 同步

**模块 2 换装**（Showcase 关卡，已验证可加载）：
选中 CustomizableSkeletalMeshActor → Details 面板 CustomizableObjectInstance
参数组 → 逐项切换上衣/发型/鞋子 → 体型滑杆由瘦到胖 → 观察腰部分界贴合

**模块 3 音频驱动**（MetaHuman Animator）：
插件已启用（引擎内置）→ Performance 资产项目内现无，需新建 →
Input Type=Audio → 选 SoundWave（`Content/MV/Music/彩虹节拍音频.wav`，
拖入即自动生成 SoundWave）→ Visualization Mesh 选角色面部网格 →
Generate Blinks 开 / Mood=Auto Detect → Process → Sequencer 播放验证口型

**前置条件状态**：Mutable 插件族已启用、SkinCache=True、MorphsPlayer 已修 5.8.0
（重启生效）、测试音频 WAV 在 `Content/MV/Music/`
