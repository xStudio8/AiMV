# -*- coding: utf-8 -*-
"""台词 → 配音 wav + 字幕 srt（IndexTTS / CosyVoice / Qwen3-TTS / mock）。

模块功能：按 shot 调本地 HTTP TTS 服务（或离线 mock）生成 wav，并输出
与镜头时间轴对齐的 srt。字幕起点取镜头累计起点，wav 实际时长只决定
单条字幕结束时间，避免某镜配音偏短/偏长把后续字幕整体拖偏。

服务端地址、字段名、鉴权头都可通过 --config JSON 覆盖；不把任何一家
开源项目的字段名硬编码成唯一实现。

CosyVoice 官方 FastAPI 返回 24kHz 无头 PCM（不是 WAV）；backend=cosyvoice
时默认补 WAV 头，可用 config.pcm=false / config.sample_rate 覆盖。
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import shutil
import sys
import wave

_MV = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.drama_sections import safe_shot_name  # noqa: E402

DEFAULT_ENDPOINTS = {
    "indextts": "/tts",
    "cosyvoice": "/inference_zero_shot",
    "qwen3tts": "/v1/audio/speech",
}


def _as_number(value, default=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def wav_duration(path):
    with wave.open(path, "rb") as handle:
        rate = handle.getframerate()
        if rate <= 0:
            raise ValueError("wav 采样率非法: %s" % path)
        return handle.getnframes() / float(rate)


def secs_to_srt(value):
    total_ms = int(round(max(0.0, float(value)) * 1000.0))
    hours, rest = divmod(total_ms, 3600 * 1000)
    minutes, rest = divmod(rest, 60 * 1000)
    seconds, millis = divmod(rest, 1000)
    return "%02d:%02d:%02d,%03d" % (hours, minutes, seconds, millis)


def gen_srt(cues, out_srt):
    parent = os.path.dirname(os.path.abspath(out_srt))
    os.makedirs(parent, exist_ok=True)
    with open(out_srt, "w", encoding="utf-8") as handle:
        for cue in cues:
            handle.write("%d\n%s --> %s\n%s\n\n" % (
                cue["idx"], secs_to_srt(cue["start"]),
                secs_to_srt(cue["end"]), cue["text"]))
    return out_srt


def _write_silence(path, duration):
    duration = max(0.05, float(duration or 1.5))
    frames = int(round(duration * 16000))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * frames)


def _write_audio(content, out_wav, pcm=False, sample_rate=24000):
    if pcm and content[:4] != b"RIFF":
        with wave.open(out_wav, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(int(sample_rate))
            handle.writeframes(content)
    else:
        with open(out_wav, "wb") as handle:
            handle.write(content)
    return out_wav


def _extract_audio(response, out_wav, pcm=False, sample_rate=24000):
    content_type = (response.headers.get("content-type") or "").lower()
    if "audio" in content_type or "octet-stream" in content_type:
        return _write_audio(response.content, out_wav, pcm, sample_rate)

    try:
        data = response.json()
    except Exception as exc:
        raise RuntimeError("TTS 响应既不是音频也不是 JSON: %s" % exc)
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        data = data["data"]
    if not isinstance(data, dict):
        raise RuntimeError("TTS JSON 响应必须是对象")

    path = (data.get("wav_path") or data.get("audio_path")
            or data.get("path") or data.get("output"))
    if path:
        if not os.path.isfile(path):
            raise RuntimeError("TTS 返回的 wav 不存在: %s" % path)
        shutil.copyfile(path, out_wav)
        return out_wav

    payload = data.get("audio") or data.get("audio_base64")
    if payload:
        if "," in payload[:64] and payload.strip().startswith("data:"):
            payload = payload.split(",", 1)[1]
        return _write_audio(base64.b64decode(payload), out_wav, pcm, sample_rate)
    raise RuntimeError("TTS JSON 没有 wav_path/audio 字段: %s" % sorted(data))


class TTSClient:
    def __init__(self, backend="indextts", base="http://127.0.0.1:8000",
                 config=None, session=None, mock=False):
        self.backend = backend
        self.base = base.rstrip("/")
        self.config = dict(config or {})
        self.session = session
        self.mock = bool(mock or backend == "mock")

    def _endpoint(self):
        configured = self.config.get("endpoint")
        if configured:
            if configured.startswith("http://") or configured.startswith("https://"):
                return configured
            return self.base + "/" + configured.lstrip("/")
        path = DEFAULT_ENDPOINTS.get(self.backend)
        if not path:
            raise ValueError("未知 TTS 后端: %s" % self.backend)
        return self.base + path

    def _payload(self, text, ref_wav, target_sec, emotion, ref_text):
        payload = {}
        payload[self.config.get("text_key", "text")] = text
        if ref_wav:
            payload[self.config.get("ref_key", "ref_audio")] = ref_wav
        if ref_text:
            payload[self.config.get("ref_text_key", "prompt_text")] = ref_text
        if target_sec:
            payload[self.config.get("duration_key", "duration")] = float(target_sec)
        if emotion:
            payload[self.config.get("emotion_key", "emotion")] = emotion
        payload.update(self.config.get("extra") or {})
        return payload

    def synth(self, text, out_wav, ref_wav=None, target_sec=None,
              emotion=None, ref_text=None):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("TTS 文本不能为空")
        if self.mock:
            _write_silence(out_wav, target_sec or 1.5)
            return out_wav

        headers = dict(self.config.get("headers") or {})
        api_key = self.config.get("api_key")
        if api_key:
            headers.setdefault("Authorization", "Bearer %s" % api_key)
        timeout = float(self.config.get("timeout", 300))
        payload = self._payload(text, ref_wav, target_sec, emotion, ref_text)
        if self.session is not None:
            response = self.session.post(self._endpoint(), json=payload,
                                         headers=headers, timeout=timeout)
        else:
            try:
                import requests
            except ImportError as exc:
                raise RuntimeError(
                    "未安装 requests；可加 --mock 离线生成占位 wav") from exc
            response = requests.post(self._endpoint(), json=payload,
                                     headers=headers, timeout=timeout)
        response.raise_for_status()
        pcm = bool(self.config.get("pcm", self.backend == "cosyvoice"))
        return _extract_audio(response, out_wav, pcm=pcm,
                              sample_rate=self.config.get("sample_rate", 24000))


def build_cues(script, wav_dir, synth=None, allow_missing=False):
    """逐镜生成字幕 cue；start 用镜头累计时间，end 用 wav 实际时长。"""
    shots = script.get("shots") if isinstance(script, dict) else None
    if not isinstance(shots, list):
        raise ValueError("drama sections 缺少 shots 数组")
    cues = []
    cursor = 0.0
    for index, shot in enumerate(shots, 1):
        if not isinstance(shot, dict) or not shot.get("shot_id"):
            raise ValueError("shots[%d] 缺少 shot_id" % (index - 1))
        duration = _as_number(shot.get("duration_sec", 3.0), None)
        if duration is None or duration <= 0:
            raise ValueError("%s.duration_sec 必须是正数" % shot["shot_id"])
        dialogue = shot.get("dialogue") or ""
        if not isinstance(dialogue, str):
            raise ValueError("%s.dialogue 必须是字符串" % shot["shot_id"])
        if dialogue.strip():
            wav = os.path.join(wav_dir, safe_shot_name(shot["shot_id"]) + ".wav")
            if synth is not None:
                synth(dialogue, wav, duration)
            if os.path.isfile(wav):
                cues.append({"idx": len(cues) + 1, "start": cursor,
                             "end": cursor + wav_duration(wav),
                             "text": dialogue})
            elif not allow_missing:
                raise FileNotFoundError("缺少 wav: %s" % wav)
        cursor += duration
    return cues


def _load_backend_config(path, backend):
    if not path:
        return {}
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("--config 必须是 JSON 对象")
    backends = data.get("backends")
    if isinstance(backends, dict):
        local = backends.get(backend) or {}
        if not isinstance(local, dict):
            raise ValueError("config.backends.%s 必须是对象" % backend)
        return local
    return data


def main():
    parser = argparse.ArgumentParser(description="短剧 TTS + 字幕")
    parser.add_argument("--sections", required=True)
    parser.add_argument("--backend", default="indextts",
                        help="indextts|cosyvoice|qwen3tts|mock")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--config", default="")
    parser.add_argument("--out-dir", default="Saved/Drama/Audio")
    parser.add_argument("--ref-wav", default="")
    parser.add_argument("--ref-text", default="")
    parser.add_argument("--emotion", default="")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--only-missing", action="store_true")
    parser.add_argument("--allow-missing", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    with open(args.sections, encoding="utf-8") as handle:
        script = json.load(handle)
    config = _load_backend_config(args.config, args.backend)
    client = None if args.dry_run else TTSClient(
        args.backend, base=args.base, config=config, mock=args.mock)
    os.makedirs(args.out_dir, exist_ok=True)

    def synth(text, wav, duration):
        if client is None:
            raise RuntimeError("dry-run 模式不应调用 synth")
        if os.path.isfile(wav) and args.only_missing:
            return
        print("[tts] %s <- %s" % (os.path.basename(wav), text[:24]))
        client.synth(text, wav, ref_wav=args.ref_wav or None,
                     target_sec=duration, emotion=args.emotion or None,
                     ref_text=args.ref_text or None)

    try:
        cues = build_cues(script, args.out_dir,
                          synth=None if args.dry_run else synth,
                          allow_missing=args.allow_missing or args.dry_run)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        raise SystemExit(str(exc))
    srt = os.path.join(args.out_dir, "drama.srt")
    if not args.dry_run:
        gen_srt(cues, srt)
    print("[ok] tts backend=%s cues=%d -> %s"
          % ("mock" if args.mock else args.backend, len(cues),
             args.out_dir if args.dry_run else srt))
    print("[note] 商用只用合成音色或已授权音色，禁未授权真人克隆")


if __name__ == "__main__":
    sys.exit(main())
