<!-- doc-audit:skip 历史台账，引用为历史事实 -->
> ⛔ 过期标注（2026-11-28）：本清单所列清理已于 2026-11-18 收口执行完毕（_debug/、blender/、legacy/ 已物理删除，见 tests/test_archive_layout.py），仅作历史档案保留。

# CLEANUP_LIST · 人工删除 / 归档清单（2026-11-10 审计）

> **2026-11-20 执行结果**：`legacy/` 已清空。40 个有真实引用的工具迁到 `ue/`、`pipelines/`、`qa/`、`tools/`；其余 628 个一次性探针/修复脚本/历史数据删除（git 可恢复）。下表为当时的审计记录，保留作历史参考，路径不再有效。

> **工程规则（AGENTS.md）**：代理禁止删除/移动/重命名任何文件。本清单仅供**人工**清理时参考，逐行核对后再删。
> 分类只有三档：
> - **死代码**：功能已并入正式脚本或实验已终结，无保留价值；
> - **归档候选**：无人引用的一次性探针 / 修复脚本，若怕以后翻旧账，可移入 `vendor/archive/` 类目录而非删除；
> - **历史数据**：日志 / blend 备份 / 缓存，可整目录清理。
>
> 本清单由只读审计生成，所有文件均经 glob 核实存在；引用关系已核对（如 `init_unreal.py`、`Docs/`、`verify_mv_pipeline.py`）。

---

## 保留勿删总表（人工删除时先对照本节）

以下为现役 / 被引用文件，**不要删**：

| 文件 | 引用方 |
|---|---|
| `_debug/_mv_editor_tools.py` | `Content/Python/init_unreal.py:21` 启动挂载（编辑器菜单栏 MV 工具） |
| `_debug/_fix_sections_in_editor.py`、`_verify_sections_in_editor.py` | 编辑器会话内段落修复 / 验收 |
| `tools/_optimize_stage_headless.py` | 菜单 / 无头舞台优化（非 headless 版 `_optimize_stage.py` 是死代码） |
| `tools/_camera_shots_editor.py`、`_bind_song_characters.py`、`_flow_consistency_check.py`、`_preview_range_driver.py` | 现役编辑器工具 / 驱动 |
| `_debug/_probe_master_view.py`、`_probe_divine_context.py`、`_probe_divine_cut_plugin.py` | `Docs/DivineCut换装验证清单.md` 点名引用 |
| `_debug/_mem_probe_src.py`、`_syspath_probe.py`、`mcp_client_test.py`、`test_mcp_pcg_full.ps1` | `_debug/README.md`「环境级探针」节（后者另见 `Scripts/MV/README.md:176`） |
| `_debug/_bind_char_to_masters.py`、`_mv_polish_driver.py`、`_render_preview_driver.py`、`_stage_lighting.py`、`_stage_lighting_driver.py`、`editor_run_bind_songs.bat` | 未列入审计删除结论，保守起见暂不处理（见文末存疑项） |
| `workflow/s02_model/mpfb/trial/`（整个目录） | `Scripts/MV/README.md:146/:179` 声明为当前试作产物 |
| `log/20261106/DivineCutFit_pre_203357.json`、`log/20261106/ChuyingSplit_manifest.json` | `Docs/` 引用为「不要删」基线 |
| `_debug/divine_trial/` 中：`role_divine_final.blend`、`role_divine_physics.blend`、`role_divine_trial.blend`、`role_wardrobe_v4*.blend`（v4 系）及 `DivineCut.py.orig`、`DivineCut.py.pre_bindfix` | `Docs/DivineCut换装验证清单.md` 引用 v4 产物与备份 |
| `sequence/debug/_verify_sections_not_empty.py` | `verify_mv_pipeline.py:277-278` 消费其 `*_verify_sections_not_empty_*.txt` 报告 |
| `retarget/debug/_chain_full_retarget.ps1` | 两层全量重定向编排脚本（现役） |
| `blender/debug/_verify_chuying_fbx.py` | Chuying FBX 产物验收偶用 |
| `humgen/import_humgen.py` | 见「建议标 PoC」节，不定性删除 |

---

## 一、`Scripts/MV/_debug/`（根级脚本）

### 死代码（12）

| 文件 | 分类 | 理由 |
|---|---|---|
| `verify_focal_restore.py` | 死代码 | 与 `_verify_focal_restore.py` 重复，全仓零引用 |
| `_verify_focal_restore.py` | 死代码 | 999mm 焦距恢复实验已终结 |
| `_optimize_stage.py` | 死代码 | 与 `_optimize_stage_headless.py` 重复，菜单只挂 headless 版 |
| `_probe_txtchk.py` | 死代码 | 15 行临时片段 |
| `_write_bind_bat.py` | 死代码 | 一次性 bat 生成器，产物已落盘 |
| `_write_xandra_bat.py` | 死代码 | 一次性 bat 生成器，产物已落盘 |
| `_rollback_chuying_cams.py` | 死代码 | 回滚已定案实验 |
| `_mv_sections_driver.py` | 死代码 | 旧 sections 驱动族，统一入口已被 `mv_pipeline.py` 取代 |
| `_sections_driver_v2.py` | 死代码 | 同上 |
| `_run_sections_for_songs.py` | 死代码 | 同上 |
| `_run_sections_one.py` | 死代码 | 同上 |
| `_fill_driver.py` | 死代码 | 同上 |

### 归档候选（一次性探针 / 修复，61 个）

| 文件 | 分类 | 理由 |
|---|---|---|
| `_probe_binding_id.py`、`_probe_binding_paths.py`、`_probe_blender_png_io.py`、`_probe_chuying_4500.py`、`_probe_chuying_actors.py`、`_probe_chuying_material_graph.py`、`_probe_chuying_newmaterial.py`、`_probe_chuying_pbr_state.py`、`_probe_chuying_render_black.py`、`_probe_cutchk_api.py`、`_probe_eval_focal.py`、`_probe_float_channel.py`、`_probe_focal_brush.py`、`_probe_guid_hex.py`、`_probe_guid_match.py`、`_probe_hidden_game.py`、`_probe_import_text.py`、`_probe_master_render.py`、`_probe_ptrack_dump.py`、`_probe_qw_sec.py`、`_probe_qw_stage.py`、`_probe_qw_state.py`、`_probe_transform_channels.py` | 归档候选 | `_probe_*` 一次性探针（22 个），结论已沉淀 |
| `_diag_chuying_mat.py`、`_diag_chuying_mat2.py`、`_diag_master_cuts.py`、`_diag_preview_static.py` | 归档候选 | `_diag_*` 一次性诊断（4 个） |
| `_test_chuying_ambient.py`、`_test_chuying_fill_light.py`、`_test_chuying_key.py`、`_test_chuying_light_and_materials.py`、`_test_chuying_slots_save.py` | 归档候选 | `_test_chuying_*` 灯光/材质一次性测试（5 个） |
| `_fix_chuying_camkeys.py`、`_fix_chuying_cutids.py`、`_fix_fritia_final.py`、`_fix_master_bindings.py`、`_fix_master_cuts.py`、`_fix_focal_active.py`、`_fix_focal_comp_track.py` | 归档候选 | `_fix_*` 一次性修复族（7 个），问题已定案 |
| `_master_cam_fix.py`、`_master_cam_verify.py` | 归档候选 | 切轨修复/验证，已定案 |
| `_audio_driver_cmd.py`、`_audio_driver_editor.py` | 归档候选 | 旧音频驱动实验（cmd/editor 两版） |
| `_calib_chuying_lights.py`、`_exp_static_focal.py`、`_build_focal_cams.py` | 归档候选 | 焦距轨实验链 |
| `_spawn_bind_fritia.py`、`_move_fritia.py`、`_unhide_fritia.py` | 归档候选 | Fritia 一次性修复 |
| `_audit_mv_stage.py`、`_stage_audit.py`、`_cam_diag.py` | 归档候选 | 舞台/相机一次性审计 |
| `_e2e_verify.py`、`_cc5_import_diag.py`、`_cc5_visibility_test.py`、`_tifa_visibility_test.py` | 归档候选 | 一次性端到端/可见性验证 |

### 归档候选（启动器等根级文件）

| 文件 | 分类 | 理由 |
|---|---|---|
| `editor_run_SourMiku_ARP.bat` | 归档候选 | 一次性编辑器启动器 |
| `editor_run_xandra_verify.bat` | 归档候选 | 一次性编辑器启动器 |
| `_run_preview_render.cmd` | 归档候选 | 一次性预览渲染启动器 |
| `mpfb_trial_build.log` ~ `mpfb_verify2.log`（8 个 `mpfb_*.log`） | 历史数据 | mpfb 试作历史日志 |

### 历史数据（目录）

| 位置 | 分类 | 理由 |
|---|---|---|
| `log/20261101/`、`log/20261102/`、`log/20261103/` | 历史数据 | 旧日期日志，可整目录删 |
| `log/20261104/`、`log/20261105/` | 历史数据 | 含 mp4/wav 大件与当日运行日志，也可整目录清 |
| `log/20261106/` | 历史数据 | **其中 `DivineCutFit_pre_203357.json` 与 `ChuyingSplit_manifest.json` 勿删**（Docs 基线）；其余可清 |
| `_debug/divine_trial/` 中 v1–v3 `.blend`（`role_divine_cli.blend`、`role_wardrobe.blend`、`role_wardrobe_v2*.blend`、`role_wardrobe_v3*.blend`） | 历史数据 | 历史对照产物，v4 已定案；`.blend1` 备份 4 个同删 |
| `_debug/divine_trial/` 中 `build_v4*.log`、`sw_v4*.log`、`plugin_probe*.log/err`、`post_selftest.*`、`pre_check.*`（约 26 个） | 历史数据 | build/插件探针日志可清；**v4 blend 与 `DivineCut.py.orig/.pre_bindfix` 勿删** |
| 各模块 `__pycache__/` | 历史数据 | 过期 `.pyc`（cpython-311/314 混存），可整目录删 |

### 归档候选（建议移出 `_debug` 的非常规内容）

| 文件 | 分类 | 理由 |
|---|---|---|
| `_debug/fmodel/`（`FModel.exe`、`FModel.zip`、`stdout.txt`、`stderr.txt`） | 归档候选 | 二进制工具与调试区性质不符，建议移入独立 tools/ 目录而非删除（可能还要用） |
| `_debug/fix/` | 历史数据 | 空目录，可删（`_debug/README.md` 措辞需相应修正） |

---

## 二、`Scripts/MV/blender/`

### 归档候选（根级探针，结论已被正式脚本吸收）

| 文件 | 分类 | 理由 |
|---|---|---|
| `bl_probe_mmd.py` | 归档候选 | 结论已沉淀进 `bl_fritia_driver.py` |
| `_probe_chuying_color_nodes.py` | 归档候选 | 结论已被正式脚本吸收 |
| `_probe_chuying_modules.py` | 归档候选 | 同上 |
| `_probe_chuying_outfit.py` | 归档候选 | 同上 |

### `blender/debug/`（10 个）

| 文件 | 分类 | 理由 |
|---|---|---|
| `_fbx_morph_probe.py` | 死代码 | 指向已作废目录 `Assets\MMD_blender_export\` |
| `_probe_audio_mixdown.py`、`_probe_chuying_action.py`、`_probe_chuying_fbx.py`、`_probe_chuying_scene.py`、`_probe_media_type.py`、`_probe_render_readiness.py`、`_probe_render_settings.py`、`_probe_video_api.py` | 归档候选 | 一次性 bpy 探针 |
| `_verify_chuying_fbx.py` | —— | **勿删**（产物验收偶用，见总表） |

### 归档候选 / 迁移

| 文件 | 分类 | 理由 |
|---|---|---|
| `dance-of-the-sugar/` | 归档候选 | vendored 第三方项目，零耦合，建议整体移入 `vendor/` 类目录而非删除 |

### 建议标 PoC（不删，在文件头加注释标注实验性质）

`build_nikki_mv.py`、`render_nikki_preview.py`、`cli_divine_outfit.py`、`diagnose_divine_cut_state.py`、`generate_humgen_roles.py`、`import_cc5_character.py`、`mpfb_asset_lab.py`、`validate_divine_cut_fit.py`

---

## 三、`Scripts/MV/mmd/`

### `mmd/debug/`（26 个，全无现役引用）

| 文件 | 分类 | 理由 |
|---|---|---|
| `_fix_m2u_skeleton.py`、`_fix_m2u_stepA.py`、`_fix_m2u_stepB.py` | 死代码 | 一次性 M2U 骨架修复，stepB 报告路径写死 20261105 |
| `probe_lanruo_fbx.py` | 死代码 | 输出路径硬编码指向 MV 根 |
| `_legacy_probe.py` | 死代码 | 遗留探针 |
| `_bone_probe.py`、`_check_all_skeletons.py`、`_fbx_api_probe.py`、`_fbx_bonenames_probe.py`、`_fix_skeleton_bones.py`、`_fix_skeleton_bones2.py`、`_lanruo_vrm_check.py`、`_lanruo_vrm_check__fix.py`、`_lib_probe_src.py`、`_mesh_skel_fix.py`、`_mesh_skel_probe.py`、`_morph_probe.py`、`_opt_probe_src.py`、`_pipeline_probe.py`、`_probe_skel_api.py`、`_probe_skel_bone.py`、`_probe_subsystem.py`、`_pyname_probe_src.py` | 归档候选 | 一次性骨架/导入/Morph 探针与修复（18 个） |
| `import_ivp5u_lanruo.py`、`import_vrm4u_lanruo.py` | 归档候选 | 旧 VRM4U/IVP5U 导入路线，已被 Blender-FBX 路线取代 |
| `probe_fritia.py`、`probe_iva.py` | 归档候选 | 一次性模型探针 |

### `mmd/` 根级

| 文件 | 分类 | 理由 |
|---|---|---|
| `post_import_check.py` | 归档候选 | VRM4U 路线已让位 Blender-FBX 路线 |
| `import_vrm4u_auto.py` | 归档候选 | 同上 |

---

## 四、`Scripts/MV/sequence/debug/`（29 个）

| 文件 | 分类 | 理由 |
|---|---|---|
| `mv_pipeline_native.py`、`mv_pipeline_native__fix.py`、`mv_pipeline_native_v2.py`、`mv_pipeline_native_v3.py`、`mv_pipeline_native_v4.py` | 归档候选 | 旧 native 管线演进链（约 2800 行），已被 `mv_pipeline.py` 调度取代；仅 `mv_pipeline_native.py` 带 DEPRECATED 头，建议给 v2–v4 补弃用头 |
| `setup_mv_shot.py`、`setup_camera_cut.py` | 归档候选 | 被 `mv_pipeline.py` 取代的一次性搭建 |
| `fix_camera_cut.py`、`fix_camera_cuts.py`、`fix_bindings.py`、`fix_binding_v2.py` | 归档候选 | 一次性绑定/CameraCut 修复 |
| `clean_empty_bindings.py`、`clean_stale_binding.py`、`cleanup_cam_bindings.py`、`purge_lanying.py` | 归档候选 | 一次性清理 |
| `_camcut_probe.py`、`_probe_sections_empty.py`、`probe_binding2.py`、`probe_binding_v3.py`、`probe_camera_binding.py`、`probe_section.py`、`probe_transform_key.py`、`probe_mvs.py`、`probe_two_mv.py` | 归档候选 | 一次性 Sequencer 探针 |
| `introspect_api.py` | 归档候选 | API 内省探针 |
| `diag_render_missing.py` | 归档候选 | 报告路径断链 |
| `_dup_stage.py`、`_sections_verify.py` | 归档候选 | 幂等可复用，保留参考价值 |
| `_verify_sections_not_empty.py` | —— | **勿删**（`verify_mv_pipeline.py:277` 消费其报告） |

---

## 五、`Scripts/MV/animation/debug/`（24 个，全部归档候选）

围绕已归档的 ABP/RPFM 旧路线：

`fix_abp.py`、`fix_b_c.py`、`fix_dance_ik.py`、`fix_full_ik.py`、`fix_ik_tracks.py`、`fix_single_node.py`、`disable_leg_ik.py`、`probe_dance.py`、`probe_dance2.py` ~ `probe_dance7.py`、`probe_abps.py`、`probe_pose2.py`、`judge_pose.py`、`diag_pose.py`、`rebind_dance.py`、`parse_vmd.py`、`scan_abp_strings.py`、`verify_leg_ik.py`、`smoke_native_mannequin.py`、`_abp_drive_check.py`

| 分类 | 理由 |
|---|---|
| 归档候选 | 均为旧 ABP/RPFM 路线探针与修复，现行走离线重定向路线 |

---

## 六、`Scripts/MV/retarget/debug/`（27 个 `.py`）

| 文件 | 分类 | 理由 |
|---|---|---|
| `_rtg_ops_experiment.py`、`_rtg_mapping_probe.py`、`_fbx_chain_fix_probe.py`、`_ikrig_chain_probe.py`、`_overwrite_probe.py` | 归档候选 | 一次性实验/根因定位（`_overwrite_probe` 静止陷阱 API 证据有保留价值） |
| `_anim_motion_probe.py`、`_motion_scan_probe.py`、`_pose_verify_probe.py`、`_lookat_pose_probe.py`、`_lookat_probe.py`、`_lookat_tracks_probe.py`、`_raw_keys_probe.py`、`_raw_keys_probe2.py`、`_pose_final_probe.py` | 归档候选 | ≥5 份近似实现的 moving 检查，将收敛到现役脚本 |
| `_batch_inputs_probe.py`、`_bone_api_probe.py`、`_ikrig_probe.py`、`_probe_ikr_chains.py`、`_probe_ikr_iva.py`、`_probe_root_chain.py`、`_probe_root_settings.py`、`_probe_rtg_mapping.py` | 归档候选 | API 内省探针 |
| `_motion_path_probe.py`、`_final_chain_verify.py` | 归档候选 | 一次性验证（审计未单独定性，按同类归档） |
| `probe_bone_compare.py`、`probe_standard_rig.py` | 归档候选 | 配套已边缘化路线 |
| `_retarget_pose_calib.py` | 归档候选 | 幂等修正版 |
| `_chain_full_retarget.ps1` | —— | **勿删**（两层全量重定向编排，现役） |

---

## 七、`Scripts/MV/cc5/`

| 文件 | 分类 | 理由 |
|---|---|---|
| `_probe_anim_notify.py`、`_probe_anim_verify.py`、`_probe_batch.py`、`_probe_cr.py`、`_probe_floatsec.py`、`_probe_morph_cls.py`、`_probe_morph_track.py`、`_probe_skel_mesh.py`、`_probe_skeletons.py`、`_probe_sqx.py`、`_probe_subtrack.py` | 归档候选 | 一次性探针（11 个）；注意 `_probe_skel_mesh.py` 与 `_probe_skeletons.py` 写同一 `OUT_PATH` 相互覆盖 |
| `_skeleton_spotcheck.py` | 归档候选 | 骨架抽查探针（审计清单遗漏，父级核对补录；含硬编码日期目录） |

---

## 八、`Scripts/MV/humgen/`

| 文件 | 分类 | 理由 |
|---|---|---|
| `import_humgen.py` | （标 PoC，不删） | 见下节 |

### 建议标 PoC（不删）

- `humgen/import_humgen.py`

---

## 统计

| 分类 | 数量（约） |
|---|---|
| 死代码 | 23（`_debug` 12 + `blender/debug` 1 + `mmd/debug` 5 + 计入 `_fix_m2u_*` 等） |
| 归档候选 | 约 170（脚本 ~150 + 启动器/二进制工具 4 + vendored 目录 1） |
| 历史数据 | `log/20261101~20261106` 可清理部分、`divine_trial` 旧 blend/日志、8 个 `mpfb_*.log`、各 `__pycache__/`、空 `fix/` |

## 存疑项（本次未定性，人工判断）

- `_debug/_bind_char_to_masters.py`、`_mv_polish_driver.py`、`_render_preview_driver.py`、`_stage_lighting.py`、`_stage_lighting_driver.py`、`editor_run_bind_songs.bat`：审计未列入删除结论，引用情况未逐一核实，**暂保留**。
- `log/20261106/` 内其余文件：Docs 只点名 2 个基线文件勿删，其余是否清由人工定。

---

## 补登记（2026-11-12，WuWa/ARP 无头链路复核后）

**保留（ACTIVE，不可清）**：`_debug/wuwapipe.py`（共享层）、`pipelines/wuwa/wuwa_pipeline.py`（一键编排/验收）、`_debug/export_wuwa_mesh_fbx.py`、`_debug/bind_wuwa_arp_full.py`、`_debug/transfer_mmd_weights.py`、`_debug/verify_wuwa_arp_bind.py`、`_debug/retarget_paragon_to_arp.py`。路线状态单一索引在 `wuwapipe.ROUTES`，可用 `python Scripts/MV/pipelines/wuwa/wuwa_pipeline.py --routes` 打印。

**保留但已标注非 ACTIVE（禁删，默认拒绝执行）**：`_debug/make_wuwa_dance.py`（FAILED_ROUTE，零重定向已证伪）、`_debug/fix_wuwa_weights.py`（SUPERSEDED）、以及 8 个 `diag_arp_*` / `diag_mmd_*` / `probe_arp_*` / `probe_paragon_anim.py` / `diag_wuwa_arp_bind.py`（PROBE_ONLY，一次性排查）。

**人工清理候选（失败/中间产物，勿当成品）**：`Assets/blender/mv/role/WuWa/arp/` 下
- `.blend`：`WuWa_mesh_arp_bound.blend`、`WuWa_arp_full_fixed.blend`、`WuWa_arp_full_wfix_v2.blend`、`WuWa_arp_mmdsrc.blend`（未 fold 版）、各 `.blend1` 自动备份；
- `.png`：所有 `*_BAD.png`、`*_swing_diag_*.png`、旧轮 `*_rest_*.png` / `*_swing_*.png`（当前有效的是 `dance_arp_f*.png` 与 `WuWa_arp_mmdsrc_fold_*.png`）；
- 日志：`*_out.txt`（4 份，共约 700KB）；
- 已被 envelope 取代的旧格式裸 JSON 报告（现有效报告见 `wuwapipe.REPORT_*`）。

**勿清**：`WuWa_MV_dance.blend`（已验收成品）、`WuWa_mesh.fbx`（链输入）、`WuWa_arp_full.blend` / `WuWa_arp_mmdsrc_fold.blend`（链中间产物）、5 份 `wuwapipe.REPORT_*` envelope 报告、`WUWA_Pipeline_result.json`。

---

## 补登记（2026-11-12，ue5rig 标准 Rig 对照检查）

**保留（ACTIVE 工具，勿删）**：
- `_debug/inspect_ue5rig.py`：只读探查标准文件（骨架 / 网格 / 单位 / 顶点组 / 蒙皮 / 动作），默认探查 `Assets/blender/mv/role/ue5rig.blend`，可用 `-b <别的.blend>` 对比；
- `_debug/rigcheck_import.py`：以 `ue5rig.blend` 为模板导入其他角色，统一缩放 / 贴地 / 并排，渲染正面对照图，输出 `mv_report` envelope 的 Rig 结构判据。
- `_debug/inspect_blend_project.py`：只读探查任意 `.blend` 的工程组织（场景 / 集合层级 / 外链库 / 资产标记 / 序列 / 渲染配置），用于对比自制工程与官方工程结构。

**人工清理候选（检查产物，可整目录清理）**：`Assets/blender/mv/role/_rigcheck/`
- `*_rigcheck.blend`（每份约 58MB，含标准 Manny 全场景）、早期遗留的 `*.blend1` 自动备份（脚本已设 `save_version=0`，后续不再产生）；
- `*_front.png` / `*_threeq.png`（对照图，复核完可清）；
- 除最新一次结论外的历史 `*_rigcheck.json` 报告。

**勿清**：`Assets/blender/mv/role/ue5rig.blend`（标准参照源文件；脚本只读它，另存到 `_rigcheck/`，从不覆盖）。

---

## 补登记（2026-11-13，C3 捏脸 Morph Target 落地轮）

**保留（现役脚本，勿删）**：
- `chuying/fix_chuying_morph.py`：UE 5.8 Morph Target 落地（Interchange 管线 + 新资产名 + 引用迁移）；
- `stages/_runner/`（`run_stage.py` / `core.py` / `ue_helpers.py` / 每阶段 `steps.py`）：UE 阶段 7 步 × 校正/修复/校验/检查；
- `chuying/fix_chuying_camera_aim.py`：D3 相机对位标定与重建（黑帧根因修复）。

**人工清理候选（沙箱/探针产物，可整目录清理）**：`Content/MV/` 下本轮诊断用沙箱目录
- `_MorphTest/`（临时导入比对，25 文件）、`_MorphTest2/`、`_MorphTest3/`（空目录）；
- `_MorphApply/`（apply 路径沙箱，28 文件）、`_MorphFull/`（morph+动画保真度比对，28 文件）；
- `_MorphLegacy/`（morph 丢失根因对照矩阵，27 文件）、`_AnimProbe/`（逐 take 导入，2 文件）、`_AnimProbe2/`（Interchange 资产管线，22 文件）。

**勿清**：`Content/Characters/BlenderMV/初音/Morph/`（C3 正式资产：`SourMiku_Model_Morph` 129 morph + `Animations/SourMiku_Dance_0060-5516_Morph`，Master 序列与关卡角色组件均已指向它）。

**人工清理候选（本轮新增一次性探针）**：`Scripts/MV/_debug/` 下
`_probe_chuying_matpipe.py`、`_probe_chuying_matpipe2.py`、`_probe_chuying_animimp.py`、
`_probe_chuying_morphfull.py`、`_probe_chuying_curvetype.py`、`_probe_chuying_facetake.py`、
`_probe_chuying_morphcause.py`、`_probe_chuying_animfid.py`、`_probe_ue_stage_final.py`、
`_probe_ue_stage_correct.py`、`_probe_ue_stage_actions.py`、`_probe_slots_and_bindings.py`（材质槽/陈旧 binding 复核）、
`_probe_tail_frame.py`、`_probe_tail_ranges.py`、`_probe_tail_bones.py`、`_probe_tail_bones2.py`、
`_probe_tail_tracks.py`、`_probe_playback_range.py`、`_probe_pbk_end.py`、`_probe_pbk_dir.py`、`_probe_final_gate.py`（最终收口复验：sweep + 陈旧 binding 计数 + morph/材质/播放范围事实）
（末帧语义复核：定位到播放范围终点开区间 + 末帧越界，非渲染缺陷）（结论已并入
`chuying/fix_chuying_morph.py` 与 `stages/s02_model/steps.py`）。

**勿清**：`Content/Characters/BlenderMV/初音/SourMiku_Model.uasset` 与 `.../Animations/SourMiku_Dance_0060-5516.uasset`（旧资产，已被 morph 版取代但保留未删；回滚依据）。
