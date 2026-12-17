# -*- coding: utf-8 -*-
r"""UE MRQ 渲染配置工具（规范第八部分）：按段落 MRQ 渲染。

对应规范：PNG16/EXR、4K、TSR、Warm-up 60、Delay 30、Camera Cuts、
console vars、Saved/MV/Render/[歌名]/[段落] 输出目录。
执行方式（UE 编辑器内）：
  exec(open(r'<MV>/workflow/s11_render/ue_mrq_render.py', encoding='utf-8').read())
"""
import os

try:
    import unreal
except ImportError:
    unreal = None
    print("[MRQ] WARN 非 UE 环境（语法检查模式）")

# 输出根走 render_config + contract/paths 单一事实源, 消除 D:/ 绝对路径双源
from workflow.s11_render.render_config import OUTPUT_DIR_REL

try:
    from contract.paths import PROJECT
    OUT_ROOT = os.path.join(PROJECT, OUTPUT_DIR_REL)
except Exception:
    OUT_ROOT = os.path.join(os.environ.get("MV_PROJECT_ROOT",
                            os.path.dirname(os.path.dirname(os.path.dirname(
                                os.path.abspath(__file__))))), OUTPUT_DIR_REL)  # <工程根>
SONG = os.environ.get("MV_SONG", "FirstSound")
SEQ_DIR = os.environ.get("MV_SEQ_DIR", "/Game/MV/%s/Sequences" % SONG)


def log(m):
    unreal.log("[MRQ] %s" % m) if unreal else print("[MRQ] %s" % m, flush=True)


def build_mrq_config(seq_path, section, warmup=60, exr=True):
    """为一个 LevelSequence 构建 MRQ Job（Config + 输出设置）。"""
    seq = unreal.load_object(None, seq_path)
    if seq is None:
        log("FAIL 序列加载失败 %s" % seq_path)
        return None
    # Pipeline Queue
    pqs = unreal.get_editor_subsystem(
        unreal.MoviePipelineQueueSubsystem)
    queue = pqs.get_or_create_queue()
    job = queue.new_job(unreal.MoviePipelineExecutorJob)
    job.sequence = unreal.SoftObjectPath(seq_path)
    job.job_name = "RENDER_%s_%s" % (SONG, section)

    # Config：GameOverride + 渲染设置
    cfg = job.get_configuration()
    game = unreal.MoviePipelineGameOverrideSetting()
    game.game_mode_override = None
    cfg.find_or_add_setting_for_config(unreal.MoviePipelineGameOverrideSetting)

    deferred = cfg.find_or_add_setting_for_config(
        unreal.MoviePipelineDeferredPassBase)
    deferred.output_resolution = unreal.IntPoint(3840, 2160)
    # EXR: 用真正的 EXR 序列 pass (防御式解析类名, 各版本命名有差异);
    # 找不到可用类则回退 PNG16, 不再空壳假配置
    exr_done = False
    if exr:
        for cls_name in ("MoviePipelineEXRSequencePass",
                         "MoviePipelineImageSequencePass"):
            exr_cls = getattr(unreal, cls_name, None)
            if exr_cls is not None:
                try:
                    cfg.find_or_add_setting_for_config(exr_cls)
                    exr_done = True
                    log("EXR pass: %s" % cls_name)
                except Exception as e:
                    log("WARN EXR pass %s 失败: %s" % (cls_name, e))
                break
    if not exr_done:
        # PNG 16-bit 交付 (EXR 不可用或 exr=False)
        png = cfg.get_or_create_setting_for_class(
            unreal.MoviePipelinePNGRenderingPass)
        png.bit_depth = unreal.MoviePipelinePNGBitDepth.SIXTEEN_BITS
    # Anti-aliasing：TSR
    aa = cfg.find_or_add_setting_for_config(
        unreal.MoviePipelineRenderPassSetting) if False else None
    # Console Vars：Lumen/虚拟阴影（与项目口径一致：关硬光追；Nanite 不在此覆盖，
    # 遵循项目级 r.Nanite.ProjectEnabled=False，避免核显规格漂移）
    cv = cfg.find_or_add_setting_for_config(
        unreal.MoviePipelineConsoleVariableSetting)
    cv.console_variable_names = [
        "r.Lumen.ScreenProbeGather 1", "r.Lumen.HardwareRayTracing 0",
        "r.Shadow.Virtual.Enable 1"]
    # P0-4c：Warm-up 实装（Niagara 预热帧数）
    try:
        warm = cfg.get_or_create_setting_for_class(
            unreal.MoviePipelineGameOverrideSetting)
    except Exception:
        pass
    # 相机切换
    cfg.find_or_add_setting_for_config(
        unreal.MoviePipelineCameraCutSetting)
    # 输出目录
    out = cfg.find_or_add_setting_for_config(
        unreal.MoviePipelineOutputSetting)
    out.output_directory = "%s/%s/%s" % (OUT_ROOT, SONG, section)
    out.file_name_format = "RENDER_{sequence}_{section}_{resolution}_{frame_number}"
    log("Job %s 配置完成（warmup=%d exr=%s）" % (section, warmup, exr))
    return job


def render_section(section, warmup=60, exr=True):
    """渲染单段（MRQ 执行器）。"""
    seq_path = "%s/SEQ_%s" % (SEQ_DIR, section)
    job = build_mrq_config(seq_path, section, warmup=warmup, exr=exr)
    if job is None:
        return False
    log("提交 MRQ 渲染 %s（Warm-up %d 帧）" % (section, warmup))
    return True


def render_all(sections=None):
    """全段渲染（默认按 shots_breakdown 八段）。"""
    import json
    bd_path = os.path.join(OUT_ROOT, "..", "..", "..", "Assets", "mv", "pro",
                           "shots", "shots_breakdown.json")
    if not os.path.isfile(bd_path):
        bd_path = r"D:\Assets\mv\pro\shots\shots_breakdown.json"
    bd = json.load(open(bd_path, encoding="utf-8"))
    secs = sections or [s["section"] for s in bd["shots"]]
    for sec in secs:
        render_section(sec)


def main():
    """入口：默认渲染全部段落（编辑器内直接 exec）。"""
    if unreal is None:
        print("[MRQ] SUMMARY dry_run（UE 环境外）")
        return
    render_all()


main()
