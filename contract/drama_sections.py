# -*- coding: utf-8 -*-
"""短剧分场数据契约（纯数据，不 import unreal/bpy —— 遵守主干依赖规则）。

模块功能：定义并校验短剧分场表 `drama_sections.json`，把「秒」换算成逐镜帧区间，
供 s05 资产匹配、drama_plan 生成与后续 Sequencer 装配读取。

与主干 `contract/sections.py` 的关系：字段语义不同（场次/镜头 vs 歌曲段落），
但复用同一套「秒→帧、累计时间轴、总帧数」思想；不强行复用段表校验。
"""
from __future__ import annotations

import dataclasses
import json
import math
import os
from typing import Dict, List


class DramaError(ValueError):
    """短剧分场数据不合法。"""


def _is_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def _require_text(errors, label, value):
    if not isinstance(value, str):
        errors.append("%s 必须是字符串" % label)
    elif not value.strip():
        errors.append("%s 不能为空" % label)


def safe_shot_name(value) -> str:
    """把 shot_id 归一成文件名/资产名安全 token；TTS 与 lipsync 共用。"""
    name = str(value or "shot").replace("\\", "_").replace("/", "_")
    return "".join(ch for ch in name if ch not in '<>:"|?*').strip() or "shot"


@dataclasses.dataclass
class Shot:
    shot_id: str = ""            # SC003_C02 场-镜 唯一
    location: str = ""           # 仙山洞府/宗门大殿/凡间市集...
    time_of_day: str = "日"       # 日/夜/黄昏
    mood: str = ""               # 清冷/紧张/悲怆
    characters: List[str] = dataclasses.field(default_factory=list)
    dialogue: str = ""           # 该镜台词（进 TTS）
    camera: Dict = dataclasses.field(default_factory=lambda: {"lens_mm": 35, "move": "fixed"})
    duration_sec: float = 3.0
    vfx_hint: str = ""           # 剑气/灵光/云雾


@dataclasses.dataclass
class DramaScript:
    title: str
    fps: int = 24
    shots: List[Shot] = dataclasses.field(default_factory=list)

    def to_frames(self, sec: float) -> int:
        return int(round(float(sec) * int(self.fps)))

    def timeline(self) -> List[Dict]:
        """逐镜累计帧区间；shot_id 是贯穿 sections→assets→Sequencer 的唯一键。"""
        rows = []
        cursor = 0
        for shot in self.shots:
            length = self.to_frames(shot.duration_sec)
            rows.append({
                "shot_id": shot.shot_id,
                "start_frame": cursor,
                "end_frame": cursor + length,
                "duration_frames": length,
                "duration_sec": float(shot.duration_sec),
            })
            cursor += length
        return rows

    def total_frames(self) -> int:
        return sum(row["duration_frames"] for row in self.timeline())

    def validate(self) -> List[str]:
        """返回问题列表；空列表表示可交给下游。"""
        errors = []
        _require_text(errors, "title", self.title)
        fps_ok = (isinstance(self.fps, int) and not isinstance(self.fps, bool)
                  and self.fps > 0)
        if not fps_ok:
            errors.append("fps 必须是正整数")
        if not isinstance(self.shots, list) or not self.shots:
            errors.append("shots 必须是非空数组")
            return errors

        seen = set()
        seen_names = {}
        for i, shot in enumerate(self.shots):
            tag = "shots[%d]" % i
            if not isinstance(shot, Shot):
                errors.append("%s 必须是 Shot 对象" % tag)
                continue
            _require_text(errors, tag + ".shot_id", shot.shot_id)
            if isinstance(shot.shot_id, str) and shot.shot_id.strip():
                if shot.shot_id in seen:
                    errors.append("%s.shot_id 重复: %s" % (tag, shot.shot_id))
                seen.add(shot.shot_id)
                display = safe_shot_name(shot.shot_id)
                name = display.casefold()
                if name in seen_names:
                    errors.append("%s.shot_id 归一化后与 %s 冲突: %s"
                                  % (tag, seen_names[name], display))
                else:
                    seen_names[name] = shot.shot_id
            if not isinstance(shot.location, str):
                errors.append("%s.location 必须是字符串" % tag)
            if not _is_number(shot.duration_sec) or float(shot.duration_sec) <= 0:
                errors.append("%s.duration_sec 必须是有限正数" % tag)
            elif fps_ok and self.to_frames(shot.duration_sec) < 1:
                errors.append("%s.duration_sec 至少 1 帧" % tag)
            if not isinstance(shot.characters, list):
                errors.append("%s.characters 必须是字符串数组" % tag)
            else:
                for j, name in enumerate(shot.characters):
                    if not isinstance(name, str) or not name.strip():
                        errors.append("%s.characters[%d] 必须是非空字符串" % (tag, j))
            if not isinstance(shot.camera, dict):
                errors.append("%s.camera 必须是对象" % tag)
            else:
                lens = shot.camera.get("lens_mm", 35)
                if not _is_number(lens) or float(lens) <= 0:
                    errors.append("%s.camera.lens_mm 必须是有限正数" % tag)
                move = shot.camera.get("move", "fixed")
                if not isinstance(move, str) or not move.strip():
                    errors.append("%s.camera.move 必须是非空字符串" % tag)
            for field in ("time_of_day", "mood", "dialogue", "vfx_hint"):
                if not isinstance(getattr(shot, field), str):
                    errors.append("%s.%s 必须是字符串" % (tag, field))
        return errors

    def frame_table(self) -> str:
        rows = ["SHOT          START(s)  END(s)   START(f)  END(f)  DUR(f)", "-" * 62]
        for shot, frame in zip(self.shots, self.timeline()):
            start_sec = frame["start_frame"] / float(self.fps)
            end_sec = frame["end_frame"] / float(self.fps)
            rows.append("%-13s %7.2f %7.2f  %7d %7d  %5d" % (
                shot.shot_id, start_sec, end_sec,
                frame["start_frame"], frame["end_frame"], frame["duration_frames"]))
        rows.append("-" * 62)
        rows.append("TOTAL = %d frames (%d shots @%dfps)"
                    % (self.total_frames(), len(self.shots), self.fps))
        return "\n".join(rows)

    def to_dict(self) -> Dict:
        shots = []
        for shot, frame in zip(self.shots, self.timeline()):
            data = dataclasses.asdict(shot)
            data["start_frame"] = frame["start_frame"]
            data["end_frame"] = frame["end_frame"]
            shots.append(data)
        return {
            "title": self.title, "fps": self.fps,
            "total_frames": self.total_frames(),
            "shots": shots,
        }

    def dump(self, path: str) -> None:
        errors = self.validate()
        if errors:
            raise DramaError("; ".join(errors))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    @staticmethod
    def load(path: str) -> "DramaScript":
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise DramaError("drama_sections 根节点必须是对象: %s" % path)
        raw_fps = data.get("fps", 24)
        if isinstance(raw_fps, float) and raw_fps.is_integer():
            raw_fps = int(raw_fps)
        if not isinstance(raw_fps, int) or isinstance(raw_fps, bool) or raw_fps <= 0:
            raise DramaError("drama_sections.fps 必须是正整数: %r" % (raw_fps,))
        fps = int(raw_fps)
        fields = {field.name for field in dataclasses.fields(Shot)}
        shots = []
        raw_shots = data.get("shots")
        if not isinstance(raw_shots, list):
            raise DramaError("drama_sections.shots 必须是数组: %s" % path)
        for index, raw in enumerate(raw_shots):
            if not isinstance(raw, dict):
                raise DramaError("drama_sections.shots[%d] 必须是对象: %s" % (index, path))
            shots.append(Shot(**{key: value for key, value in raw.items() if key in fields}))
        script = DramaScript(title=data.get("title", ""), fps=fps, shots=shots)
        errors = script.validate()
        if errors:
            raise DramaError("%s: %s" % (path, "; ".join(errors)))
        return script


# 仙侠题材受控词表 —— 供 LLM 拆解 few-shot 约束 & 资产匹配标签锚点
XIANXIA_LOCATIONS = ["仙山云海", "洞府秘境", "宗门大殿", "论法台",
                     "凡间市集", "客栈", "王府", "荒村古刹",
                     "魔域", "妖兽林", "幽冥", "天劫雷云"]
XIANXIA_ARCHETYPE = ["剑修", "法修", "体修", "魔修", "妖族", "散仙", "凡人"]
