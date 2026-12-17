# MetaHuman 全功能验证验收总表

> 生成日期：2026-11-19 ｜ 引擎：UE 5.8 ｜ 工程：VirtualStudio
> 命令行验证报告：`Saved/MV/Log/20261119/`（mh_tc_suite / mh_merge_verify / mh_full_test / mh_deep_test / mh_mutable_showcase / mh_audio_feasibility）
> 测试脚本：`Scripts/MV/workflow/s02_model/metahuman/`（mh_full_test / mh_deep_test / mh_showcase_level_test / mh_mutable_showcase_test / mh_merge_verify / mh_audio_feasibility）

## 验收总表

| 模块 | 用例 | 结果 | 备注 |
|---|---|---|---|
| 捏脸 | TC-01 预设创建 | □ 通过 □ 失败 | 需编辑器 GUI（MetaHuman Creator 面板）；gen4 无 mesh morph，走 ControlRig/DNA |
| 捏脸 | TC-02 Mesh to MetaHuman | □ 通过 □ 失败 | 需编辑器（Mesh to MetaHuman 向导） |
| 捏脸 | TC-03 身体形态 | □ 通过 □ 失败 | 需编辑器（Creator 体型滑杆） |
| 换装 | TC-04 Mutable 基础 | □ 通过 □ 失败 | 关卡可加载，16 个 CustomizableSkeletalMeshComponent 已枚举，绑定 CO 清单齐；参数切换需 Details 面板 |
| 换装 | TC-05 体型协同变形 | □ 通过 □ 失败 | commandlet 下参数面不暴露；参数 ID 需在 Details 面板确认 |
| 换装 | TC-06 新增服装 | □ 通过 □ 失败 | dataless 流程需编辑器 |
| 换装 | TC-07 服装自适应 | □ 通过 □ 失败 | 需编辑器（UE 5.6+ 服装资产系统） |
| Groom | TC-08 基础显示 | □ 通过 □ 失败 | CO_Groom_Hair_{Aoi,Nasim,Zhen} 资产已确认存在；显示/LOD 需编辑器 |
| Groom | TC-09 高级 Groom | □ 通过 □ 失败 | 可选；需 Houdini 插件 |
| 音频驱动 | TC-10 离线 | ✅ 前置就绪 | `MetaHumanPerformance` 类可用、测试 WAV 已导入为 `/Game/MV/Music/AT_MHTest_Audio`（SoundWave 类已验证）；Performance 资产需新建 |
| 音频驱动 | TC-11 实时 | □ 通过 □ 失败 | 需编辑器 + Live Link + 麦克风 |
| 音频驱动 | TC-12 混合动画 | □ 通过 □ 失败 | 需编辑器（Sequencer 叠加） |
| 捕捉 | TC-13 Live Link Face | □ 通过 □ 失败 | 可选；需 iOS/Android 设备 |
| 捕捉 | TC-14 HMC | □ 通过 □ 失败 | 可选；需立体头戴摄像机 |
| 性能 | LOD/打包/性能 | □ 通过 □ 失败 | 3 个 LODSettings 资产已确认（Face/Clothing/MH） |
| MV | Sequencer 合成 | □ 通过 □ 失败 | 需编辑器 |

## 命令行已确认的环境事实

1. MetaHuman/插件链完整：示例包 4.1.0 + 引擎内置 9 个 MetaHuman 插件 + Mutable 全家桶启用
2. SkinCache 已开启（`r.SkinCache.CompileShaders=True`）
3. gen4 角色网格 **无 morph targets**（Ada/Taro Face/Body 实测 0 个）——捏脸 = ControlRig/DNA，morph 播放需 MorphsPlayer（版本已修 5.8.0）
4. Showcase 关卡 16 个 `CustomizableSkeletalMeshComponent` 绑定 CO 清单：
   CO_SkinTone / CO_EditMaterial / CO_Morphs / CO_Projectors / CO_Basic / CO_ColorPatterns / CO_Character×2 / CO_BlendShapes / CO_Macros / CO_MH_Female×2 / CO_DataTables / CO_MatMerging_Merged / CO_MatMerging_NotMerged
5. **commandlet 边界**：BP 构造脚本不执行（spawn 只出 BillboardComponent）；CustomizableSkeletalComponent 无参数选择 API（142 个方法中无 param 接口）——参数切换必须走编辑器 Details 面板

## 待用户编辑器内执行的步骤

1. 重启编辑器（让 MorphsPlayer 5.8.0 生效）
2. 打开 `Content/Showcase/Maps/Showcase` → 选中角色 → Details 面板记录参数 ID（或截图）
3. 按上方总表逐模块勾选 TC-01~14
4. 全部完成后把结果填回本表，形成可复用的回归基线

---

## 追加结论：commandlet 参数面探测终验（2026-11-19）

在 `UnrealEditor-Cmd -run=pythonscript`（完整编辑器二进制）内，用
`mh_param_probe.py` 对 Showcase 关卡的 16 个
CustomizableSkeletalMeshComponent 做了最终探测：

| 探测项 | 结果 |
|---|---|
| 组件枚举 + 实例对象访问 | 16/16 全部为 `CustomizableObjectInstance` |
| 52 候选名 × 8 参数类型 `contains_*_parameter` | 全部 False（参数面在 commandlet 不暴露） |
| float 参数 set/get 0.0 档回读 | 机制可用（默认值往返一致） |
| 0.5/1.0 档位设置后回读 | 不生效（参数未在 Mutable 运行时编译） |
| `MetaHumanCharacterEditorSubsystem` | unreal 模块无此属性（MetaHuman Creator 子系统仅在 GUI 会话可用） |

**最终结论**：Mutable 参数的切换与生成（TC-04/05）属于编辑器会话期行为，
commandlet 只能验证到资产存在性与实例绑定完整性（均已 PASS）。
TC-04/05 的运行时验证请在打开 Showcase 关卡的编辑器 Details 面板中完成。

---

## 追加结论：零引用资产逐个加载验证（2026-11-19）

对 2329 个零引用 `_N` 资产逐个 `load_asset` 加载验证
（脚本 `mh_load_verify.py`，报告 `mh_load_verify_result.json`）：

- **全部 2329 个加载成功，0 个损坏**（`load_failed=0, exception=0`）
- 文件级魔数完整性检查同样 2329/2329 通过
- **结论**：这批 `_N` 迁移副本全部是**有效资产**，不是损坏文件——只是反复
  迁移产生的重复内容。清理属磁盘空间优化，无数据安全风险；
  真正的损坏仅存在于 `Content/MMDCameraImporter/`（6 个包，
  `PACKAGE_FILE_TAG` 无效，引擎日志已确认）

**最终结论**：Mutable 参数的切换与生成（TC-04/05）属于编辑器会话期行为，
commandlet 只能验证到资产存在性与实例绑定完整性（均已 PASS）。
TC-04/05 的运行时验证请在打开 Showcase 关卡的编辑器 Details 面板中完成。
