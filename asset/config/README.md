# 歌曲配置唯一事实源

`Scripts/MV/asset/config/<song_id>/` 是 MV 制作管线的**唯一配置事实源**。制作入口、段落装配、渲染和验收只允许从这里读取歌曲参数。

## 目录约定

- 每个 `song_id` 一个子目录，目录名与配置中的 `song_id` 一致。
- 目录内 JSON 描述时长、帧率、段落、机位、灯光、角色包、音乐与渲染预设。
- `character_presets/<歌名>.json` 存放歌曲 → 角色预设数据（`config/character_presets/`）。
- `layout.json` 的 `stage_base` 声明官方 Virtual Studio Kit 基底，`stage_map_path` 声明生产副本；二者共同决定装配和渲染使用的舞台。
- 不允许把同一份配置复制到 `Content/MV/Config/` 后从那里读取生产参数。

## 废弃 / 只读来源

- `Content/MV/Config/*.json` 平铺模板：全部 `placeholder: true`，仅作字段参考。
- `Content/MV/Config/mv_001_neon/`：过期快照（2026-11-29），含失效资产引用，不得作为生产输入。
- 关卡和 UI 中的数值只能是参数快照，不得反向成为事实源。

## 修改规则

1. 修改歌曲配置时只改 `Scripts/MV/asset/config/<song_id>/`。
2. 修改后必须重跑 handoff 校验、主序列装配冒烟和短预览验收。
3. 配置变更需保留可追溯记录；不得删除历史配置文件，废弃文件只在说明中标注。

**关联契约**：`.specify/specs/001-music-mv-workflow/contracts/cli.md`、`data-model.md` 的 `SongConfig` 实体。
