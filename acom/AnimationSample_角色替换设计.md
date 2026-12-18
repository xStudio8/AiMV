<!-- doc-audit:skip 历史设计文档，引用为历史事实 -->
# AnimationSample 角色替换设计 —— 把原动画主角换成任意 UE 模型

> 位置：`Scripts/MV/acom/AnimationSample_角色替换设计.md`
> 参考素材：`/Game/AnimationSample/`（UE 官方动画短片示例，Content/AnimationSample）
> 关联文档：`AnimationSample_分析报告.md`

## 1. 目标

把 AnimationSample 中原有主角（ch_alpha / ch_beta / ch_delta / ch_gamma / ch_omega / ch_robot）替换为**任意 UE 支持的模型**（UE 骨架模型、MMD/VRM、Blender FBX 等），并完整保留原动画的镜头、时序、VFX 与场景，形成可复用的通用换角管线。

## 2. AnimationSample 现状（设计依据）

| 事实 | 内容 |
|---|---|
| 动画载体 | 每个镜头一个 LevelSequence（`Episodes/02_intro_beta/02_010_0005/02_010_0005_Seq.uasset`），动画数据**直接烘焙在 Sequencer 动画轨内，无独立 AnimSequence** |
| 角色 | 6 套 `ch_*_ue`，每套 = `*_SK`（SkeletalMesh）+ `*_Skel`（Skeleton）+ `*_CtrlRig`（ControlRig）+ `*_PA`（PhysicsAsset，物理资产） |
| 公共设施 | `Rig_common/`（Agora 面部/身体 Control Rig 模块）、`Assets/Master_Materials/`（M_Base_Characters 等）、`Assets/VFX/` |
| 场景 | `locations/Lvl_Gym / Lvl_Corridor / Lvl_BetaRoom / LVL_WareHouse` 等 |
| 含义 | 换角不只是换资产，还要**把 LS 里的动画轨重定向到新骨架 + 把绑定指向新 Actor + 重挂手部道具** |

## 3. 总体架构

复用项目已验证的 "IK Retargeter 桥" 两跳模式（同 `retarget_gasp_to_standard → retarget_to_fbx_model`）：

```
AnimationSample 6 套 ch_*_Skel（源骨架）
  │   IKRig 源 + IKRig 目标 + IK Retargeter（每对新骨架 1 支，一次性手工建立）
  ▼
批量重定向  retarget_animsample_batch.py（幂等续跑，分批防崩）
  ▼
/Game/Characters/Motions/Retargeted_AnimationSample/<角色名>/   ← 重定向产物
  ▼
Sequencer 换绑  rebind_sequences.py：LS 动画轨指向新 Actor + 新动画
  ▼
/Game/MV/Sequences/AnimationSample_Remake/    ← 替换后的关卡序列（不动原资产）
```

### 接入点（"任意 UE 模型" 如何接入）

- 目标模型与某个 `ch_*_Skel` 骨骼命名/层级接近（同为 UE 骨架，如 SKM_Manny、Paragon、MB Rig 产物）→ 直接建一对 IKRig + 1 支 IK Retargeter 即完成接入。
- 目标是 MMD / VRM / Blender FBX 异构骨架 → 走两跳：
  `ch_*_Skel → MMD_Standard_Mesh_Skeleton（已有）→ 目标模型骨架`，
  第二跳复用 `RTG_Standard_To_FBX_lanruo_Apose` 的既有产物链。
- **一次配置、全部复用**：IK Retargeter 建好后，任意新模型只需补一对 IKRig + 1 支 Retargeter，其余全自动。

## 4. 三阶段流程

### 阶段① 骨架兼容性判定（check_skeleton_compat.py）

- 输出检查报告：
  - 骨名命中率（目标骨架 vs 源骨架）；
  - 比例差（AnimationSample 角色为真人尺寸；meta/cm 100× 失配在此提前拦截）；
  - 根骨位置轨情况（root motion 是否在 pelvis/root 上）。
- 判定走"单跳直连"还是"两跳经 MMD_Standard"。

### 阶段② 动画批量重定向

- **提取**：从 LevelSequence 动画轨 "Create Anim Sequence Asset" 导出为临时 AnimSequence（extract_ls_anims.py）。
  - 老规矩：**只在编辑器内 Output Log Python 面板手动执行，不走 `unrealEditor-Cmd -run=pythonscript`**（已四次实证 commandlet 不可用）。
- **重定向**：对每个镜头的提取动画跑 `retarget_animsample_batch.py`（参照 `retarget_anim_gasp_batch.py`）：
  - `does_asset_exist` 幂等跳过，支持续跑；
  - 大批量分批执行，避免 Foreground Worker 线程崩溃（EXIT=3，疑 OOM）；
  - 产物绑目标模型 Skeleton，落 `/Game/Characters/Motions/Retargeted_AnimationSample/<角色名>/`。
- **面部 / ControlRig 表情轨**：CR 轨按 **control 名**存关键帧，数值与体型无关，换骨骼不会失效；能否复用只取决于目标模型有没有暴露**同名 control** 的 ControlRig。
  - 没有同名 rig → 默认 `ACOM_FACE_MODE=keep`：`_Seq_AnimWork`（原角色网格 + 4 条 CR 轨：Beta/Gamma 身体+面部、门/牙刷 Sculpt）原样保留在 Remake 中，作为可复用的表情/表演层，不删数据。
  - 有 morph/骨骼表情 → 给目标模型重建同名 ControlRig（或改 rig 暴露同名 control）后复用这些轨；UE 5.8 里轨指向的 rig 资产 `ControlRigAssetReference` **只能在编辑器重新指定**，Python 读不到、改不了（`control_rig_class` 已废弃）。
  - Manny 无面部骨骼/形态键 → 表情无法呈现：用 `ACOM_FACE_MODE=remove` 得到纯 Manny 身体，或 keep 保留表情层待编辑器处理。

### 阶段③ Sequencer 换绑（rebind_sequences.py）

遍历 `Episodes/**/*_Seq.uasset`，对每个镜头：

1. 新建目标角色 Actor（Spawnable，SK = 新模型）；
2. 把原动画轨/变换轨 rebind 到新 Actor，动画引用替换为阶段②重定向产物；
3. **手部道具**（如 robot 的枪）：查找挂在原手骨的 attachment，重挂到新模型对应手骨；
4. 材质：目标模型用自己的 MIC（`ue/auto_character_setup.py` 产物），**不套** M_Base_Characters；
5. 替换后的 LS 存 `/Game/MV/Sequences/AnimationSample_Remake/`（或原目录旁 `_replaced` 副本）。

## 5. 落地文件

| 文件 | 阶段 | 职责 |
|---|---|---|
| `Scripts/MV/acom/check_skeleton_compat.py` | ① | 骨架兼容性检查报告 |
| `Scripts/MV/extract_ls_anims.py` | ② | 从 LevelSequence 批量导出动画轨 |
| `Scripts/MV/acom/retarget_animsample_batch.py` | ② | 批量重定向（幂等） |
| `Scripts/MV/acom/rebind_sequences.py` | ③ | LS 换绑 + 道具重挂（`ACOM_FACE_MODE=keep\|remove`） |

## 6. 关键风险与对策

| # | 风险 | 对策 |
|---|---|---|
| 1 | 动画烘焙在 LS 内，无法直接重定向 | 先 extract_ls_anims.py 提取为 AnimSequence 再重定向；提取只在编辑器内执行 |
| 2 | 源角色带 CtrlRig（表演层）与 `*_PA`（PhysicsAsset），重定向只覆盖 SK 数据轨 | 表现为姿态略有差异；残差在 Sequencer 微调或直接接受 |
| 3 | 体型差异导致位置漂移 | root/pelvis 的 location 轨**必须重定向而非重算**；源动画是干净米制 UE 尺度，pelvis 轨保留即可 |
| 4 | 大批量 commandlet 崩溃 | 分批 + 幂等续跑（GASP 1879 支已验证的经验） |
| 5 | 手部道具脱手 | 阶段③按原 attachment 骨位重挂 |
| 6 | MSYS 路径改写 | 传 `/Game/...` 参数时须 `MSYS_NO_PATHCONV=1` |

## 7. 验证方式

1. 选取单镜头（如 `02_010_0005`）跑完整三阶段，编辑器内打开替换后的 LS 播放检查；
2. 帧对齐：替换前后同帧截屏对比，确认姿态/相机/道具一致；
3. 通过后再批量跑全集。
