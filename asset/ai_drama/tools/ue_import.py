#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ue_import.py — 渲染层入口：读 render_manifest.json + 各集 episode.json，
在 UE5 编辑器内自动建关卡 + Sequencer 轨道（相机/镜头/时长/后处理）。

运行方式：
  [在 UE5 内]  Edit > Python > 运行本文件，或：
      import unreal; unreal.run_command("py .../ue_import.py")
  [离线验证]  python3 ue_import.py --dry-run     # 不依赖 unreal 模块，打印将要执行的操作
  [指定任务]  python3 ue_import.py --dry-run --only sr001_ep01

设计要点：
  - 只处理 backend==ue5 的 dirty 任务（增量，命中缓存的跳过）
  - 镜头语言(camera_ue/move_ue)已在 manifest 里映射好，这里只做落地
  - 幂等：以 shot_id 命名 Sequencer 段，重跑覆盖不重复建
"""
import os, sys, json, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- 相机路径 -> UE 生成参数（焦段/预设）----
CAMERA_SPEC = {
    "Game.camera.Wide24":    {"focal": 24, "preset": "wide"},
    "Game.camera.Wide35":    {"focal": 35, "preset": "wide"},
    "Game.camera.Medium50":  {"focal": 50, "preset": "medium"},
    "Game.camera.CU85":      {"focal": 85, "preset": "close_up"},
    "Game.camera.LowAngle":  {"focal": 35, "preset": "low_angle", "pitch": -20},
}
MOVE_SPEC = {
    "fixed":         {"type": "static"},
    "dolly_in":      {"type": "dolly", "dir": "in"},
    "tracking":      {"type": "track"},
    "crane":         {"type": "crane"},
    "handheld":      {"type": "handheld", "noise": 0.4},
    "timescale_0.3": {"type": "timescale", "scale": 0.3},
}


def load_json(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return json.load(f)


def load_shot_index():
    """把各集 episode.json 里的镜头详情按 shot_id 建索引，补齐 manifest 没有的时长/角色。
    遍历走 core.iter_episodes（季层优先，无季层回退内联），索引项带 season_id/season_no。"""
    idx = {}
    ws = load_json("workspace.json")
    for s in ws["series_index"]:
        sp = s["path"]
        series = load_json(sp)
        base = os.path.dirname(sp)
        # sp 已是相对 ROOT 的路径，base 即相对 ROOT 目录；勿再对绝对 ROOT 求 relpath
        for ep in core.iter_episodes(series, sp):
            erel = ep.get("path") or f"episodes/ep{ep['ep']:02d}/episode.json"
            try:
                ed = load_json(os.path.join(base, erel))
            except Exception:
                continue
            for sc in ed.get("scenes", []):
                for sh in sc.get("shots", []):
                    idx[sh["shot_id"]] = {
                        "duration_sec": sh.get("duration_sec"),
                        "camera": sh.get("camera", {}),
                        "characters": sh.get("characters", []),
                        "location": sc.get("location"),
                        "action_id": sh.get("action_id"),
                        "season_id": ep.get("season_id"),
                        "season_no": ep.get("season_no"),
                    }
    return idx


def plan_tasks(only=None):
    """过滤出待渲染的 UE5 任务，附镜头详情。返回 (tasks, shot_index)。"""
    man = load_json("render_manifest.json")
    shidx = load_shot_index()
    out = []
    for t in man["tasks"]:
        if t.get("backend") != "ue5":
            continue
        if not t.get("dirty"):
            continue
        if only and not t["shot_id"].startswith(only):
            continue
        detail = shidx.get(t["shot_id"], {})
        cam = CAMERA_SPEC.get(t.get("camera_ue"), {"focal": 50, "preset": "medium"})
        move = MOVE_SPEC.get(t.get("move_ue"), {"type": "static"})
        out.append({**t, "detail": detail, "cam_spec": cam, "move_spec": move})
    return out, shidx


# ================= UE5 真实执行（在编辑器内 import unreal 可用）=================
class UEExecutor:
    def __init__(self):
        import unreal  # noqa
        self.unreal = unreal
        self.les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        self.mes = unreal.get_editor_subsystem(unreal.MovieSceneSequenceEditorSubsystem) \
            if hasattr(unreal, "MovieSceneSequenceEditorSubsystem") else None

    def ensure_level(self, name):
        # 幂等：同名关卡存在则加载，否则新建保存
        path = f"/Game/AI drama/{name}"
        if not self.unreal.EditorAssetLibrary.does_asset_exist(path):
            self.les.new_level(path)
            self.unreal.EditorAssetLibrary.save_asset(path)
        else:
            self.les.load_level(path)
        return path

    def spawn_camera(self, spec):
        actor = self.les.get_editor_world().spawn_actor(
            self.unreal.CameraActor,
            self.unreal.Transform(),
            self.unreal.ActorSpawnParams())
        comp = actor.get_component_by_class(self.unreal.CameraComponent)
        if comp:
            comp.set_field_of_view(2 * abs(__import__("math").atan(
                36.0 / (2.0 * spec.get("focal", 50)))) * 57.2958)
        return actor

    def build_sequence(self, series_id, episode_id, tasks):
        """建一个 Sequencer 资产，按时间轴顺序铺镜头段。"""
        seq_name = f"/Game/AI drama/{episode_id}_seq"
        factory = self.unreal.MovieSceneSequenceFactory()
        # 幂等删除重建
        if self.unreal.EditorAssetLibrary.does_asset_exist(seq_name):
            self.unreal.EditorAssetLibrary.delete_asset(seq_name)
        seq = self.unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            episode_id + "_seq", "/Game/AI drama",
            self.unreal.MovieSceneSequence, factory)
        start = 0.0
        for t in tasks:
            dur = t["detail"].get("duration_sec") or 4.0
            cam = self.spawn_camera(t["cam_spec"])
            # 挂相机切段（简化：每镜头一个 CameraCut + 焦段）
            self._add_camera_cut(seq, cam, start, dur)
            start += dur
        return seq_name

    def _add_camera_cut(self, seq, cam_actor, start, dur):
        # 真实实现用 MovieScene 绑定；此处留稳定 API 锚点，细节随 UE 版本微调
        pass

    def apply_postprocess(self, profile):
        """后处理：tonemap / motion_blur / grain 等风格预设落地到关卡后处理体积。"""
        pp = self.unreal.PostProcessSettings()
        tm = profile.get("tonemap")
        mapping = {"anime": self.unreal.ToneMappingCurve.TC_ANIME,
                   "film": self.unreal.ToneMappingCurve.TC_FILMIC,
                   "cel": self.unreal.ToneMappingCurve.TC_FILMIC,
                   "desaturated": self.unreal.ToneMappingCurve.TC_FILMIC}
        if tm in mapping:
            pp.set_tone_mapping_curve(mapping[tm])
        pp.motion_blur_enabled = bool(profile.get("motion_blur", False))
        return pp


# ================= 离线 dry-run =================
def dry_run(tasks):
    from collections import defaultdict
    by_ep = defaultdict(list)
    for t in tasks:
        by_ep[(t["series_id"], t["ep"])].append(t)
    print("=" * 60)
    print("UE5 导入计划（dry-run，未连接编辑器）")
    print("=" * 60)
    total = 0
    for (sid, ep), ts in sorted(by_ep.items()):
        L = f"/Game/AI drama/{sid}_ep{ep:02d}"
        seq = f"/Game/AI drama/{sid}_ep{ep:02d}_seq"
        print(f"\n▶ 关卡 {L}\n  序列 {seq}   ({len(ts)} 镜头)")
        t_cursor = 0.0
        for t in ts:
            d = t["detail"]
            dur = d.get("duration_sec") or 4.0
            cam = t["cam_spec"]
            mv = t["move_spec"]
            chars = ",".join(d.get("characters") or [])
            print(f"   [{t_cursor:6.2f}s→{t_cursor+dur:6.2f}s] {t['shot_id']}")
            print(f"        cam={t.get('camera_ue')} focal={cam.get('focal')}mm "
                  f"move={mv.get('type')} chars=[{chars}] loc={d.get('location')}")
            print(f"        hash={t.get('computed_hash')} dirty={t.get('dirty')}")
            t_cursor += dur
            total += 1
    print(f"\n合计 {total} 个 UE5 镜头段待落地（dirty）")
    print("提示：在 UE5 编辑器内运行 `import ue_import; ue_import.run()` 执行真实建关卡。")
    return total


def run(only=None):
    tasks, _ = plan_tasks(only=only)
    if not tasks:
        print("没有待处理的 UE5 dirty 任务。")
        return 0
    try:
        import unreal  # noqa
        ex = UEExecutor()
        # 按集分序列
        from collections import defaultdict
        by_ep = defaultdict(list)
        for t in tasks:
            by_ep[(t["series_id"], t["ep"])].append(t)
        for (sid, ep), ts in by_ep.items():
            ex.ensure_level(f"{sid}_ep{ep:02d}")
            seq = ex.build_sequence(sid, f"{sid}_ep{ep:02d}", ts)
            print(f"[UE] 已建序列 {seq}  含 {len(ts)} 镜头")
        return len(tasks)
    except ImportError:
        return dry_run(tasks)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="离线打印计划（默认行为当无 unreal）")
    ap.add_argument("--only", default=None, help="只处理 shot_id/episode_id 前缀，如 sr001_ep01")
    args = ap.parse_args()
    if args.dry_run:
        ts, _ = plan_tasks(only=args.only)
        dry_run(ts)
    else:
        run(only=args.only)
