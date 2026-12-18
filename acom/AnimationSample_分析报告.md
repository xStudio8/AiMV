# Content/AnimationSample 深度分析报告

> 生成日期：2026-11-17
> 分析范围：`d:\Project\VirtualStudio\Content\AnimationSample`（UE 官方动画短片样例 ACOM — A Character Odyssey Mannequin）
> 用途：为本项目（虚拟摄影棚 + MMD 音乐 MV 双管线）提供可借鉴的工业化动画短片生产范式

---

## 1. 总体概况

| 指标 | 数值 |
|---|---|
| 总文件数 | 1416 |
| 总体积 | 约 3.5 GB |
| .uasset | 1403 |
| .umap（关卡） | 13 |
| 顶层结构 | Assets / BlueprintUtilities / Episodes / Presets / Widgets / Welcome_Level.umap |

这是一个**完整的 UE 动画短片（短剧）生产工程样例**：官方团队用它演示了"角色 + 场景 + 分镜镜头 + 灯光 + 特效 + 音频 + 渲染预设"的全流程组织方式，与本项目"用 3D 角色在虚拟场景制作短剧/电影"的目标高度对应。

## 2. 目录结构拆解

### 2.1 Assets（公共资产层，925 个文件，3.0 GB）

| 子目录 | 文件数 | 体积 | 内容 |
|---|---|---|---|
| characters | 125 | 868M | 6 个角色：ch_alpha_ue / ch_beta_ue / ch_delta_ue / ch_gamma_ue / ch_omega_ue / ch_robot_ue |
| locations | 456 | 1.2G | 5 个场景：Lvl_BetaRoom、Lvl_Corridor、Lvl_Gym、Lvl_Gym_DMG（损坏版）、LVL_WareHouse，按场景分静态网格子集（SE_ 前缀）+ Decals + 公共纹理 |
| props | 215 | 915M | 约 20 组道具（pr_ 前缀）：门、电池、枪械、机器人残件、猫爬架、记分牌等 |
| Master_Materials | 55 | 35M | 母材质体系：M_Base_Characters、M_MasterMat、M_Emissive 系列 + material_collections（MIC）+ material_functions + baseTex/holo_reveal_tex 贴图库 |
| Rig_common | 32 | 49M | **Agora 通用 Control Rig 骨架库**：约 20 个 CRM_ 模块（Spine/Chain/Foot/QuadArm/QuadLeg/Twist/LookAt/Mouth/Brow/Lid/Meta/MultiParent/Piston/DeltaMush 等）+ Controls 形状库 |
| VFX | 42 | 34M | 特效分类：Debris/Dust/Electricity/ lasers/Smoke(VDB)/Sparks/Steam/Thrusters/EyeFlares + Flipbooks 翻页贴图 |
| BlueprintUtilities | 17 | 1.1M | （见 2.2） |

**角色资产内部规范**（以 ch_beta_ue 为例，6 角色统一）：
```
ch_beta_ue/
├── Materials/   MI_Beta_Body / Head / Eyes / Mouth（MIC 实例）
├── Rigs/        Beta_ABP(动画蓝图) Beta_CtrlRig(控制绑定)
│                Beta_CR_Corrective(修正绑定) Beta_PA(物理资产 PhysicsAsset)
│                Beta_SK(蒙皮网格) Beta_Skel(骨架) + Extra_Animation/
└── Textures/    T_Beta_D / _N / _ORM（基础/法线/ORM 三件套）
```

### 2.2 BlueprintUtilities（工程蓝图工具，17 个文件）

- **AgoraLocator**：定位标记（Locator 骨骼网格 + CR 绑定），用于镜头/道具对位
- **CameraRig**：Cam_CtrlRig 相机 Rig —— 电影相机的控制绑定方案
- **BP_LightManager**：灯光管理器（light_groups_struct + enum_light_state，按组状态切换灯光）
- **BP_EditorTicker / BPI_EditorTick**：编辑器内 Tick 基础设施
- **FXCameraPlane**：相机平面特效（遮幅/镜头效果材质）
- **ENUM_Omega_Expression / Mesh_Deformer_Collection**：表情与网格变形器集合

### 2.3 Episodes（分集/分镜层，468 个文件，467M）

组织方式 = **剧集(Episode) → 镜头(Shot) → 主序列 + 子关卡分层**：

```
Episodes/
├── 02_intro_beta/                     # 一个剧集
│   ├── Intro_Beta_Master_lvl.umap     # 剧集主关卡
│   ├── Intro_Beta_Edit.uasset         # 剧集剪辑序列（主 Sequencer）
│   ├── 02_010_0005/ … 02_010_0210/    # 25 个镜头目录（编号 = 剧集_场_镜）
│   ├── Audio/       每镜一个 SFX 序列 + Music_all / SFX_all 汇总
│   ├── Clips2D/     2D 卡片段（部分镜头）
│   ├── Enviro/      环境元素
│   └── Lighting/    每场景一个灯光子关卡（Lvl_Gym_Lights 等共 6 个）
└── Welcome_Idles/                     # 欢迎页待机动画集
```

**单个镜头的分层结构**（以 02_010_0010 为例，规范镜头模板）：
```
02_010_0010/
├── 02_010_0010_Seq.uasset             # 镜头主序列
├── 02_010_0010_Seq_B.uasset           # B 版本（镜头备选/迭代）
├── AnimWorkspace/                     # 动画工作区（ Anim 工作副本）
└── SubLevels/                         # 子关卡分层
    ├── 02_010_0010_Seq_Animation.uasset
    ├── 02_010_0010_Seq_FX.uasset
    └── 02_010_0010_Seq_Lighting.uasset
```

共 24 个 `*_Seq` 镜头序列，多数镜头目录只有单 Seq 文件（简单镜头不强制拆层，**按需分层**）。

### 2.4 Presets / Widgets（渲染与编辑器 UI）

- `Beta_Edit_RenderQueue`：MRQ 渲染队列配置
- `MRG_Beta_Edit_HD`：Movie Render Graph（HD 质量预设）—— 官方已用 **MRG（图节点式渲染）**而非纯 MRQ
- `WBP_ACOMS_BurninMRG`：Burn-in 字幕/水印控件（渲染审阅用）
- `EUW_OpenLevel`：编辑器工具面板（Editor Utility Widget），一键开关关卡

### 2.5 Welcome_Level.umap

入口演示关卡，串联 Welcome_Idles 待机动画。

## 3. 核心设计模式总结

1. **公共资产与镜头内容严格分层**：Assets 只放可复用资产（角色/场景/道具/材质/绑定/VFX），Episodes 只放"每镜独有"的序列/音频/子关卡 —— 高内聚低耦合的范本。
2. **镜头编号系统**：`02_010_0010` = 剧集_场景_镜头号，目录/序列/SFX/子关卡全部同编号，全局可检索、可并行制作。
3. **Sequencer 分层制**：主序列引用 Animation / FX / Lighting 三个子序列（对应子关卡），复杂镜头才拆，简单镜头单序列 —— 避免"一个巨型序列"。
4. **灯光不进场景，进子关卡**：每场景一套 `Lvl_*_Lights` 关卡，镜头通过 Level 实例化组合，同一场景不同镜头共享灯光资产。
5. **母材质 + MIC 实例**：所有角色/场景材质都是 `M_Base_*` 母材质的 Material Instance，零材质重建 —— 与本项目 `/Game/MV/MaterialTemplates/` 的 M_PBR/M_NPR + MIC 体系完全同构。
6. **Control Rig 模块化绑定**：Rig_common 里 20+ 个 CRM_ 独立 Rig 模块（脊柱、IK、Twist、表情 LookAt 等），按需组装到角色 Rig —— 骨架复用的工业化做法。
7. **相机 Rig 驱动**：电影相机不走关键帧平移，而是 CameraRig + CtrlRig 操控，可复用、可局部调整 —— 对应本项目的 4 机位电影相机方案。
8. **音频按镜头切分**：每镜一个 `_SFX` 序列 + 全剧 `Music_all`/`SFX_all` 汇总，渲染单镜时音画对齐。
9. **B 版本迭代**：`_Seq_B` 备份备选版本，保留镜头演进历史。
10. **渲染走 MRG + Burn-in**：Movie Render Graph 节点式渲染配置 + WBP 水印，审阅与成片共用一套预设。

## 4. 对本项目的借鉴价值

| AnimationSample 做法 | 本项目现状 | 建议 |
|---|---|---|
| 镜头编号 `02_010_0010` 目录化 | MV 序列按 MV 名一个文件夹 | MV 可引入 `MV名_段落_镜号` 子目录，长 MV 分镜头管理 |
| 主序列 + Animation/FX/Lighting 子序列分层 | Master + SEC_* 分段序列 | 复杂 MV 段落可加相机/灯光子序列分层 |
| 每场景独立 Lights 子关卡 | MV_Stage 单场景 4 机位 | 灯光变化多的 MV 段落可拆灯光子关卡按需启用 |
| 母材质 + MIC 实例体系 | 已有 M_PBR/M_NPR + MIC | 体系一致，可直接沿用其参数化思路 |
| CameraRig 相机绑定 | 4 固定机位相机 | VMD 相机导入外，可考虑 CameraRig 做机位间平滑过渡 |
| MRG 渲染预设 + Burn-in | render_mv.py 分批 MRQ（60帧/批） | MRG 可做更复杂的渲染图；Burn-in 可用于审阅版输出 |
| 按镜切分 SFX + Music 汇总 | 音乐轨整曲挂载 | MV 若加音效层，可按段落切分对齐 |

## 5. 风险与注意事项

- 体积 3.5 GB，属于纯参考资产，**不参与 MV 成片时建议不打入打包内容**（Cook 排除 `Content/AnimationSample/`）。
- 角色（Alpha/Beta/Gamma/Delta/Omega/Robot）为官方 UE 骨架（GASP 同源的 UE5 骨架系），其动画可直接用于本项目 GASP→MMD 重定向链的**测试素材**。
- 官方样例基于较新引擎特性（MRG、Mesh Deformer），需确认与本项目 UE5.8 环境的兼容性。

---
*报告基于目录结构与文件命名静态分析；.uasset 内部数据（序列帧数、轨道内容）需在编辑器内进一步核查。*
