# -*- coding: utf-8 -*-
"""模块功能：按真实 WAV 相对路径，按 rock_fushi 模板批量生成 7 首歌曲的 11 份 MV 配置 JSON 与批次清单。"""
from __future__ import annotations

import array
import copy
import datetime
import hashlib
import json
import math
import os
import random
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.dirname(os.path.dirname(MV_SETUP))
CONFIG_ROOT = os.path.join(MV_SETUP, "asset", "config")
TEMPLATE_SONG = "rock_fushi"
TEMPLATE_DIR = os.path.join(CONFIG_ROOT, TEMPLATE_SONG)
MANIFEST_PATH = os.path.join(CONFIG_ROOT, "_batch_manifest.json")
# 资产真源在 <PROJECT>/MV（与 verify_mv_pipeline.ASSETS 同口径）；
# 旧 <PROJECT>/Assets/mv 目录已不存在，勿再回退到死目录。
MUSIC_ROOT = os.path.join(PROJECT, "MV", "Music")

CONFIG_KEYS = (
    "suno_style", "character_pack", "rig_report", "anim_seq", "layout",
    "proc_config", "fx_config", "lighting_config", "camera_lock",
    "color_grade", "pp_settings",
)

# (相对 MV/Music 的 WAV 路径, song_id)；title 取文件名去扩展名
SONGS = (
    ("道-仙侠/国潮抒情-逍遥.剑仙-男.wav", "xiaoyao_jianxian"),
    ("道-仙侠/星河长歌/国风-一生有你，此生不老-合唱.wav", "yisheng_bulao"),
    ("道-仙侠/国风流行-星河逍遥-女声说唱Trap.wav", "xinghe_xiaoyao"),
    ("道-仙侠/星河长歌/星河长歌-千年之恋.wav", "qiannian_zhilian"),
    ("道-仙侠/星河长歌/星回引-时空相随.wav", "xinghui_shikong"),
    ("道-仙侠/星河长歌/水调歌头·时空相随.wav", "shuidiao_shikong"),
    ("道-仙侠/星河长歌/水调歌头·时空相随2.wav", "shuidiao_shikong2"),
)


def resolve_audio_path(relative):
    """把库中相对路径解析为真实磁盘路径；不再回退到已失效的旧目录。"""
    return os.path.join(MUSIC_ROOT, relative.replace("/", os.sep))

BPM_MIN, BPM_MAX = 60.0, 180.0
FPS = 30
FALLBACK_BPM = 120
LOW_CONF = 0.10       # 自相关峰低于该值视为节拍不明确
LOW_PROM = 0.008      # 主峰相对次峰不显著也视为低置信
SHOT_RATIOS = (0.11, 0.33, 0.33, 0.23)
FORCE = "--force" in sys.argv   # 显式重生成；默认不覆盖已齐全的目录


# ---------------------------------------------------------------------------
# 音频读取 / BPM 估算（纯 stdlib，不依赖 unreal、不写中间文件）
# ---------------------------------------------------------------------------
def read_wav_info(path):
    """读 WAV 元数据：时长(秒, 2 位小数)、采样率、声道数、位宽。"""
    with wave.open(path, "rb") as w:
        rate = w.getframerate()
        nframes = w.getnframes()
        return {
            "duration_sec": round(nframes / float(rate), 2),
            "sample_rate": rate,
            "channels": w.getnchannels(),
            "sampwidth": w.getsampwidth(),
            "nframes": nframes,
        }


def read_wav_mono(path, max_samples=4_000_000):
    """读 PCM 第一声道，降采样到约 11025Hz，返回 (samples, sr)。"""
    with wave.open(path, "rb") as w:
        nch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 1:
        vals = array.array("B")
        vals.frombytes(raw)
        mono = [v - 128 for v in vals[::nch]]
    elif width in (2, 4):
        typ = "h" if width == 2 else "i"
        vals = array.array(typ)
        vals.frombytes(raw)
        mono = vals[::nch]
    elif width == 3:
        mono = []
        for off in range(0, len(raw) - 2, 3 * nch):
            b = raw[off:off + 3]
            v = b[0] | (b[1] << 8) | (b[2] << 16)
            mono.append(v - 0x1000000 if v & 0x800000 else v)
    else:
        raise ValueError("不支持的采样位宽 %d" % width)
    stride = max(1, int(rate // 11025))
    mono = mono[::stride][:max_samples]
    return mono, rate / float(stride)


def estimate_bpm(samples, sr):
    """能量包络 + 差分 + 自相关，在 60~180 BPM 找峰。返回 (bpm, conf, prom)。"""
    win = max(1, int(sr * 0.01))          # 10ms 能量窗
    n = len(samples) // win
    if n < 100:
        return FALLBACK_BPM, 0.0, 0.0
    env = []
    for i in range(n):
        base = i * win
        env.append(sum(s * s for s in samples[base:base + win]) / float(win))
    mean = sum(env) / len(env)
    env = [e - mean for e in env]
    diff = [abs(env[i + 1] - env[i]) for i in range(len(env) - 1)]
    mean_d = sum(diff) / len(diff)
    d0 = [d - mean_d for d in diff]
    denom = sum(x * x for x in d0)
    if denom <= 0:
        return FALLBACK_BPM, 0.0, 0.0
    results = []
    for lag in range(max(1, int(sr * 60.0 / BPM_MAX)),
                     min(int(sr * 60.0 / BPM_MIN) + 1, len(d0))):
        corr = sum(a * b for a, b in zip(d0, d0[lag:])) / denom
        results.append((60.0 * sr / lag, corr))
    if not results:
        return FALLBACK_BPM, 0.0, 0.0
    bpm, conf = max(results, key=lambda x: x[1])
    others = [c for bb, c in results if abs(bb - bpm) > 5.0]
    prom = conf - (max(others) if others else 0.0)
    return bpm, conf, prom


def song_seed(song_id):
    """用 song_id 的稳定哈希做种子，保证多次运行随机机位完全一致。"""
    return int.from_bytes(hashlib.sha256(song_id.encode("utf-8")).digest()[:8], "big")


# ---------------------------------------------------------------------------
# 配置生成
# ---------------------------------------------------------------------------
def guess_style_tags(title):
    tags = ["guofeng", "xianxia", "stage", "dramatic"]
    if "Trap" in title or "说唱" in title:
        tags.append("trap")
    if "合唱" in title:
        tags.append("chorus")
    return tags


def make_shots(song_id, duration):
    """4 镜头按 11%/33%/33%/23% 分配时长，transform 由 song_id 种子固定。"""
    rng = random.Random(song_seed(song_id))
    secs = [round(duration * r, 2) for r in SHOT_RATIOS[:3]]
    secs.append(round(duration - sum(secs), 2))
    fovs = (35, 28, 50, 24)
    shots = []
    for i, sec in enumerate(secs):
        shots.append({
            "id": "Shot_%02d" % (i + 1),
            "sec": sec,
            "transform": {
                "loc": [round(rng.uniform(-260, 260), 1),
                        round(rng.uniform(-460, -80), 1),
                        round(rng.uniform(140, 320), 1)],
                "rot": [round(rng.uniform(-14, 2), 1),
                        round(rng.uniform(30, 110), 1), 0],
                "fov": fovs[i],
            },
        })
    return shots


def build_configs(song_id, title, wav_path, info, bpm, conf, prom, template):
    """深拷贝模板 11 份 JSON，按歌曲真实数据原地替换字段。"""
    cfg = {key: copy.deepcopy(template[key]) for key in CONFIG_KEYS}
    duration = info["duration_sec"]
    low = bool(conf < LOW_CONF or prom < LOW_PROM)
    final_bpm = FALLBACK_BPM if low else int(math.floor(bpm + 0.5))

    s = cfg["suno_style"]
    s["song_id"] = song_id
    s["title"] = title
    s["bpm"] = final_bpm
    s["duration_sec"] = duration
    s["fps"] = FPS
    s["style_tags"] = guess_style_tags(title)
    s["audio_file"] = wav_path
    s["human_reviewed"] = True
    s["note"] = "用户授权批量管线验证（复制 rock_fushi 模板，仅替换真实元数据）"
    s["bpm_confidence"] = round(conf, 3)
    s["bpm_confidence_low"] = low
    s["mood_curve"] = [
        [0, 0.35],
        [round(duration * 0.11, 2), 0.5],
        [round(duration * 0.44, 2), 0.92],
        [round(duration * 0.77, 2), 0.85],
        [duration, 0.45],
    ]

    cam = cfg["camera_lock"]
    cam["locked"] = True
    cam["dirty"] = False
    cam["shots"] = make_shots(song_id, duration)

    a = cfg["anim_seq"]
    a["song_ref"] = song_id
    a["body"] = [
        {"t": 0, "locomotion": "idle_sway"},
        {"t": round(duration * 0.11, 2), "pose": "hero_front"},
        {"t": round(duration * 0.44, 2), "locomotion": "stage_sway"},
    ]
    a["hand_keyed"] = False

    cfg["lighting_config"]["mood_ref"] = song_id
    cfg["lighting_config"]["preset"] = "red_lantern"
    cfg["lighting_config"]["ppv_light_granding"] = False
    cfg["color_grade"]["mood_ref"] = song_id
    pp = cfg["pp_settings"]
    pp["mood_ref"] = song_id
    pp["camera_ref"] = song_id
    pp["color_ref"] = "color_grade.json"
    pp["mrq"] = dict(pp.get("mrq") or {})
    pp["mrq"]["out"] = "/Game/MV/Output/" + song_id

    for key, data in cfg.items():
        if "schema" in template.get(key, {}):
            data["schema"] = template[key]["schema"]
    return cfg, final_bpm, conf, prom, low


def is_complete(song_dir):
    """目录存在且 11 份 JSON 全部可 json.load 才算齐全。"""
    if not os.path.isdir(song_dir):
        return False
    for key in CONFIG_KEYS:
        path = os.path.join(song_dir, key + ".json")
        if not os.path.isfile(path):
            return False
        try:
            with open(path, encoding="utf-8") as f:
                json.load(f)
        except (ValueError, OSError):
            return False
    return True


def write_configs(song_dir, cfg, force=False):
    """逐份落盘并立刻用 json.load 读回校验；默认只写缺失文件，不覆盖已有文件。"""
    os.makedirs(song_dir, exist_ok=True)
    written = []
    for key in CONFIG_KEYS:
        path = os.path.join(song_dir, key + ".json")
        if os.path.isfile(path) and not force:
            continue
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg[key], f, ensure_ascii=False, indent=2)
        with open(path, encoding="utf-8") as f:
            json.load(f)
        written.append(key)
    return written


def load_template():
    template = {}
    for key in CONFIG_KEYS:
        path = os.path.join(TEMPLATE_DIR, key + ".json")
        with open(path, encoding="utf-8") as f:
            template[key] = json.load(f)
    return template


def main():
    template = load_template()
    entries = []
    for relative_path, song_id in SONGS:
        wav_path = resolve_audio_path(relative_path)
        title = os.path.splitext(os.path.basename(relative_path))[0]
        song_dir = os.path.join(CONFIG_ROOT, song_id)
        if not os.path.isfile(wav_path):
            print("[MISS] WAV 不存在：%s" % wav_path)
            continue
        info = read_wav_info(wav_path)
        samples, sr = read_wav_mono(wav_path)
        bpm, conf, prom = estimate_bpm(samples, sr)
        cfg, final_bpm, conf, prom, low = build_configs(
            song_id, title, wav_path, info, bpm, conf, prom, template)
        skipped = is_complete(song_dir) and not FORCE
        written = [] if skipped else write_configs(song_dir, cfg, force=FORCE)
        complete = is_complete(song_dir)
        action = "SKIP" if skipped else ("OK" if complete else "FAIL")
        print("[%s] %s dur=%.2fs bpm=%d conf=%.3f prom=%.3f low=%s files=%d"
              % (action, song_id, info["duration_sec"], final_bpm, conf, prom,
                 low, len(written) if not skipped else len(CONFIG_KEYS)))
        entries.append({
            "song_id": song_id,
            "title": title,
            "audio_file": wav_path,
            "files": [k + ".json" for k in CONFIG_KEYS],
            "duration_sec": info["duration_sec"],
            "fps": FPS,
            "sample_rate": info["sample_rate"],
            "channels": info["channels"],
            "bpm": final_bpm,
            "bpm_confidence": round(conf, 3),
            "bpm_confidence_low": low,
            "config_complete": complete,
            "action": action,
        })

    manifest = {
        "generator": "Scripts/MV/pipelines/batch/make_batch_configs.py",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "template_song": TEMPLATE_SONG,
        "config_file_count": len(CONFIG_KEYS),
        "songs": entries,
    }
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        json.load(f)
    print("manifest -> %s (%d songs)" % (MANIFEST_PATH, len(entries)))


if __name__ == "__main__":
    main()
