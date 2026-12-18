# -*- coding: utf-8 -*-
"""新建一首 MV 的脚手架 —— 落实规范"每首歌套同一套模板，改内容不改结构"。

用法（系统 Python，无需 UE）：
  python new_song.py <歌名> --wav <源音频路径> [--fps 30] [--seq <序列UE路径>] [--bpm 120]

做的事：
  1. 用 ffprobe 读音频时长 → 自动算总帧数
  2. 在 songs_manifest.json 注册新歌（序列/音频/帧数/BPM）
  3. 建标准目录骨架 Saved/MV/Render/<歌名>/
  4. 生成歌曲结构表模板 Docs/Video/MV/<歌名>_歌曲结构表.md（含 BPM 小节网格）
  5. 若未给 --seq，标注"待构建序列"（不阻塞，序列由 build 脚本补）

注意：本工具只写 manifest 与模板文件，不创建 UE 资产（序列/音乐导入由现有管线做）。
幂等：已存在的歌曲只更新不重复创建；已有结构表不被覆盖（除非 --force）。
"""
import os
import sys
import json
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MANIFEST = os.path.join(HERE, 'songs_manifest.json')
DOCS_MV = os.path.join(ROOT, 'Docs', 'Video', 'MV')
FFPROBE = os.path.join(ROOT, r'Plugins\ue5-mmd-toolkit\Tools\ffmpeg\ffprobe.exe')


def probe_duration(wav):
    if not os.path.exists(FFPROBE):
        print("WARN 无 ffprobe，时长需手填")
        return None
    try:
        out = subprocess.check_output(
            [FFPROBE, '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'csv=p=0', wav], stderr=subprocess.DEVNULL, timeout=60)
        return float(out.decode().strip().splitlines()[0])
    except Exception as e:
        print("WARN ffprobe 读取时长失败: %s" % e)
        return None


def make_structure_table(name, duration, fps, bpm, seqname):
    total_frames = int(duration * fps)
    bar_frames = int(4 * 60.0 / bpm * fps) if bpm else 0
    return """# {name} 歌曲结构表

> 由 new_song.py 生成模板（{fps}fps）。请填入实际段落边界后，
> 作为序列构建与卡点的"宪法"。BPM 可用 Scripts/MV/acom/analyze_audio.py 实测校验。

## 基础参数
| 项 | 值 |
|---|---|
| 时长 | {dur:.2f}s |
| 帧率 | {fps} |
| 总帧数 | {frames}（末帧 {last}）|
| BPM | {bpm} |
| 一小节帧数 | {bar}（@30fps，4/4）|
| 目标序列 | {seq} |

## 段落结构（待填）
| 段落 | 起帧 | 止帧 | 能量 | 镜头密度 | 机位 |
|---|---|---|---|---|---|
| Intro | 0 | ? | 低 | 8拍/切 | Wide |
| Verse1 | ? | ? | 中 | 4拍/切 | Close |
| Chorus | ? | ? | 高 | 2拍/切 | Wide/Side |
| Bridge | ? | ? | 低 | 8拍/切 | High |
| Outro | ? | {last} | 收 | 8拍/切 | Wide |

## 音频实测与卡点
- [ ] 跑 `analyze_audio.py <wav>` 得到能量曲线与实测 BPM
- [ ] 把段落边界填入上表
- [ ] 把卡点帧号写入 sections.json 的 beats 字段
- [ ] 短测渲染验证切镜点

## 落地状态
- [ ] 音乐导入 `/Game/MV/Music/<歌名>/`
- [ ] 序列构建（build_firstsound_mv 类比）
- [ ] 卡点应用（patch_cut_points 类比）
- [ ] 材质升级（paragon_material_pipeline）
- [ ] 体检 pipeline_doctor → PASS
- [ ] 渲染 render_song.py <歌名>
""".format(name=name, fps=fps, dur=duration, frames=total_frames,
           last=total_frames - 1, bpm=bpm or '待测', bar=bar_frames or '?',
           seq=seqname or '待构建')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', help='歌曲名')
    ap.add_argument('--wav', required=True, help='源音频路径')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--seq', default='', help='已构建的 Master 序列 UE 路径')
    ap.add_argument('--bpm', type=int, default=0)
    ap.add_argument('--music-asset', default='', help='UE 音乐资产路径')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    name = args.name
    wav = os.path.abspath(args.wav)
    if not os.path.isfile(wav):
        print("错误：音频不存在 %s" % wav)
        return

    duration = probe_duration(wav)
    if duration is None:
        try:
            duration = float(input("请输入时长(秒): "))
        except Exception:
            print("错误：无法确定时长，中止")
            return
    end_frame = int(duration * args.fps) - 1
    seqname = args.seq.rsplit('/', 1)[-1] if args.seq else None
    music_asset = args.music_asset or ('/Game/MV/Music/%s音频' % name)

    # 1) manifest 注册
    with open(MANIFEST, 'r', encoding='utf-8') as f:
        mf = json.load(f)
    if name in mf['songs'] and not args.force:
        print("歌曲 %s 已在 manifest，更新配置（不覆盖结构表）" % name)
    mf['songs'][name] = {
        'seq': args.seq or None,
        'seqname': seqname,
        'music_asset': music_asset,
        'audio_wav': wav,
        'duration_sec': round(duration, 2),
        'end_frame': end_frame,
        'bpm': args.bpm or None,
        'structure': 'Docs/Video/MV/%s_歌曲结构表.md' % name,
    }
    with open(MANIFEST, 'w', encoding='utf-8') as f:
        json.dump(mf, f, ensure_ascii=False, indent=2)
    print("✓ manifest 注册 %s: %.2fs / %d帧 @%dfps" % (name, duration, end_frame + 1, args.fps))

    # 2) 目录骨架
    outdir = os.path.join(ROOT, 'Saved', 'MV', 'Render', name + 'Full')
    os.makedirs(outdir, exist_ok=True)
    print("✓ 目录 %s" % outdir)

    # 3) 结构表模板
    os.makedirs(DOCS_MV, exist_ok=True)
    stpath = os.path.join(DOCS_MV, '%s_歌曲结构表.md' % name)
    if os.path.exists(stpath) and not args.force:
        print("· 结构表已存在，跳过（--force 覆盖）: %s" % stpath)
    else:
        with open(stpath, 'w', encoding='utf-8') as f:
            f.write(make_structure_table(name, duration, args.fps, args.bpm, seqname))
        print("✓ 结构表模板 %s" % stpath)

    print("\n下一步：")
    print("  1. 填结构表段落边界 + analyze_audio.py 实测 BPM")
    print("  2. 构建序列（无 --seq 时）→ 回填 manifest 的 seq/seqname")
    print("  3. pipeline_doctor 体检 → render_song.py %s" % name)


if __name__ == '__main__':
    main()
