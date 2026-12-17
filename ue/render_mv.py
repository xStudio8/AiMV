# -*- coding: utf-8 -*-
"""
音乐 MV 渲染脚本（UE 5.8 API）

模块功能：读取 render_config 与最高画质 CVars，创建并提交 MRQ 渲染 Job 出片。
UE 5.8 API：settings 挂在 job.get_configuration() 上（find_or_add_setting_for_config /
get_or_create_setting_for_class）；队列用 get_or_create_queue()/new_job()。
属性赋值统一走 set_props——5.8 属性名有变更，缺失项降级为告警不阻断渲染。

用法（命令行）：
  UnrealEditor-Cmd.exe Project.uproject \
    "-ExecutePythonScript=<abs>/ue/render_mv.py --song-id rainbow --mode preview --frames 0-59" \
    -unattended -nopause -nosplash

注意：MRQ 的 InProcessExecutor 需要 Game/PIE world；`-run=pythonscript` commandlet
只有 Editor world，不能作为渲染入口。本脚本在 commandlet 下立即失败，渲染必须走
完整编辑器会话的 -ExecutePythonScript + PIE Executor。
多歌切换：--song-id <song_id> 或环境变量 MV_SONG_ID。
试片帧范围：--frames START-END 或环境变量 MV_FRAMES。
"""

import json
import os
import sys
import time
import unreal

# 让编辑器控制台 / 命令行两种方式都能 import render_config
_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(_HERE)
_S11 = os.path.join(_MV, "workflow", "s11_render")
for _p in (_MV, _S11):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _bootstrap_song_env():
    """--song-id 必须在 import render_config 前写入环境，否则 Master/地图解析错歌。"""
    args = list(sys.argv[1:])
    if "--song-id" in args:
        i = args.index("--song-id")
        if i + 1 < len(args):
            os.environ["MV_SONG_ID"] = args[i + 1]


_bootstrap_song_env()

from render_config import (
    CVARS_FILE_REL, OUTPUT_DIR_REL, SEQUENCER_PATH, MAP_PATH,
    OUTPUT_FORMAT, SPATIAL_SAMPLE_COUNT, TEMPORAL_SAMPLE_COUNT,
    OUTPUT_WIDTH, OUTPUT_HEIGHT, FRAME_RATE_NUM, FRAME_RATE_DEN,
    WARMUP_FRAMES,
)
from verify_render_frames import (
    collect_frames, render_gate_decision, verify_frames,
)
from ue.log import report_path
from ue.report import emit_step_results, verify_report

DEFAULT_BATCH_SIZE = 60
DEFAULT_PREVIEW_FRAMES = "0-299"
DEFAULT_FULL_FRAMES = "0-6426"

# ============ 派生路径 ============

# 项目路径（自动推导）
PROJECT_DIR = unreal.Paths.project_dir()

# CVars 配置文件路径
CVARS_FILE = os.path.join(PROJECT_DIR, CVARS_FILE_REL)

# 渲染输出根目录
OUTPUT_DIR = os.path.join(PROJECT_DIR, OUTPUT_DIR_REL)

FRAME_RATE = unreal.FrameRate(FRAME_RATE_NUM, FRAME_RATE_DEN)

# ============ CLI / 门禁纯函数 ============

def parse_cli(argv=None):
    """解析 UE commandlet 参数；未知引擎参数一律忽略。"""
    args = list(sys.argv[1:] if argv is None else argv)
    opts = {
        "song_id": os.environ.get("MV_SONG_ID") or os.environ.get("MV_SONG") or "mv",
        "mode": os.environ.get("MV_MODE") or "preview",
        "frames": os.environ.get("MV_FRAMES") or DEFAULT_PREVIEW_FRAMES,
        "batch_size": os.environ.get("MV_BATCH_SIZE") or DEFAULT_BATCH_SIZE,
    }
    keys = {"--song-id": "song_id", "--mode": "mode", "--frames": "frames",
            "--batch-size": "batch_size"}
    for flag, key in keys.items():
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                opts[key] = args[i + 1]
    try:
        opts["batch_size"] = max(1, int(opts["batch_size"]))
    except (TypeError, ValueError):
        raise SystemExit("--batch-size 必须是正整数")
    if opts["mode"] not in ("preview", "full"):
        raise SystemExit("--mode 只接受 preview 或 full")
    return opts


def parse_frame_range(text, default=(0, 299)):
    """解析半开区间 0-3（帧 0,1,2）；非法输入直接失败，不允许静默渲全片。"""
    if not text:
        return default
    try:
        start_s, end_s = str(text).split("-", 1)
        start, end = int(start_s), int(end_s)
    except (ValueError, TypeError):
        raise SystemExit("帧范围格式错误: %r（期望 START-END）" % text)
    if start < 0 or end <= start:
        raise SystemExit("帧范围无效: %r" % text)
    return start, end


def build_batches(start, end, batch_size=DEFAULT_BATCH_SIZE):
    """半开区间 [start,end) 切成 60 帧一批；末批可短于 batch_size。"""
    batches = []
    cursor = int(start)
    while cursor < int(end):
        stop = min(cursor + int(batch_size), int(end))
        batches.append((cursor, stop))
        cursor = stop
    return batches


def preview_output_dir(song_id):
    ticket = os.environ.get("MV_PREVIEW_TICKET") or "preview"
    return os.path.join(PROJECT_DIR, "Content", "MV", "Output",
                        song_id, ticket)


def _load_report(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return {"verdict": "UNKNOWN", "_verify_problems": ["报告 JSON 无效: %s" % exc]}
    if not isinstance(data, dict):
        return {"verdict": "UNKNOWN", "_verify_problems": ["报告顶层不是对象"]}
    data["_verify_problems"] = verify_report(path)
    return data


def _write_render_report(name, steps, verdict, sources):
    # 总门禁按 Saved/MV/Log/<日期>/<报告名> 读取，入口报告不进 misc/ 子目录。
    out = report_path(name, stage="")
    emit_step_results(
        out, steps, generator="ue.render_mv",
        run_complete=verdict == "PASS", sources=sources)
    return out


# ============ 函数定义 ============

def set_props(obj, props):
    """按 {属性名: 值} 逐个赋值，缺失属性降级为告警（UE 5.8 API 差异兼容）"""
    for key, value in props.items():
        try:
            setattr(obj, key, value)
        except AttributeError:
            unreal.log_warning(f"[RenderMV] {type(obj).__name__}.{key} 属性不存在，跳过")
        except Exception as e:
            unreal.log_warning(f"[RenderMV] {type(obj).__name__}.{key} 赋值失败: {e}")


def load_cvars_from_file(filepath):
    """读取 CVars 配置文件，返回 (key, value) 列表"""
    cvars = []
    if not os.path.exists(filepath):
        unreal.log_warning(f"[RenderMV] CVars 文件不存在: {filepath}")
        return cvars

    with open(filepath, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith(';') or line.startswith('#'):
                continue
            if '=' not in line:
                unreal.log_warning(f"[RenderMV] 第 {line_num} 行格式错误，跳过: {line}")
                continue
            key, value = line.split('=', 1)
            cvars.append((key.strip(), value.strip()))

    unreal.log(f"[RenderMV] 加载了 {len(cvars)} 个 CVar")
    return cvars


def get_or_add_setting(job, setting_cls):
    """UE 5.8 兼容：settings 挂在 job.get_configuration() 上，
    API 命名随版本变化，按属性探测自适应。"""
    cfg = job.get_configuration()
    for name in ("find_or_add_setting_by_class",
                 "get_or_create_setting_for_class",
                 "find_or_add_setting_for_config"):
        if hasattr(cfg, name):
            return getattr(cfg, name)(setting_cls)
    raise AttributeError(
        "MoviePipeline config 无可用 setting API: %s" % type(cfg).__name__)


def setup_console_variables(job, cvars_list):
    """给 MRQ Job 注入控制台变量

    UE 5.8 兼容：console_variable_names 为字符串列表（"键 值"）。
    """
    cvar_setting = get_or_add_setting(job, unreal.MoviePipelineConsoleVariableSetting)
    try:
        cvar_setting.console_variable_names = ["%s %s" % (k, v) for k, v in cvars_list]
        unreal.log(f"[RenderMV] 注入了 {len(cvars_list)} 个 CVar 到 Job")
        return
    except Exception:
        pass

    add_fn = getattr(cvar_setting, "add_or_update_console_variable", None)
    if callable(add_fn):
        applied = 0
        for key, value in cvars_list:
            try:
                add_fn(key, float(value))
                applied += 1
            except Exception:
                unreal.log_warning(f"[RenderMV] CVar 赋值跳过: {key}={value}")
        unreal.log(f"[RenderMV] 注入了 {applied}/{len(cvars_list)} 个 CVar 到 Job")
        return

    unreal.log_warning("[RenderMV] Job CVar API 不可用，降级为全局执行")
    for key, value in cvars_list:
        unreal.SystemLibrary.execute_console_command(None, f"{key} {value}")


def find_unreal_class(*names):
    """按顺序探测 unreal 模块中存在的类（5.8 类名有变更）"""
    for n in names:
        cls = getattr(unreal, n, None)
        if cls is not None:
            return cls
    return None


def setup_output(job, force_png=False):
    """配置输出格式（mp4 类在 5.8 Python 模块缺失时回退 PNG，mux 由 bat ffmpeg 完成）"""
    fmt = "png" if force_png else OUTPUT_FORMAT.lower()
    cls_names = {
        "exr": ("MoviePipelineImageSequenceOutput_EXR",),
        "png": ("MoviePipelineImageSequenceOutput_PNG",),
        "mp4": ("MoviePipelineVideoOutput", "MoviePipelineVideoOutputBase"),
        "prores": ("MoviePipelineAppleProResOutput",),
    }
    cls = find_unreal_class(*cls_names.get(fmt, ()))
    if cls is None:
        unreal.log_warning(f"[RenderMV] 输出格式 {fmt} 在 5.8 Python 模块缺失，回退 PNG 序列")
        cls = find_unreal_class("MoviePipelineImageSequenceOutput_PNG")

    out = get_or_add_setting(job, cls)
    set_props(out, {
        "file_name_format": "{sequence_name}.mp4" if fmt == "mp4" else "{sequence_name}/{camera_name}_{frame_number}",
        "output_format": unreal.MoviePipelineEXROutputFormat.EXR if fmt == "exr" else None,
        "compression": unreal.MoviePipelineEXRCompression.UNCOMPRESSED if fmt == "exr" else None,
        "write_alpha": True if fmt == "exr" else None,
        "write_depth": True if fmt == "exr" else None,
        "write_motion_vectors": True if fmt == "exr" else None,
        "codec": unreal.AppleProResCodec.APPLE_PRORES_422_HQ if fmt == "prores" else None,
    })

    if fmt == "exr":
        unreal.log("[RenderMV] 输出格式: EXR 序列（含深度/运动矢量）")
    elif fmt == "mp4":
        unreal.log("[RenderMV] 输出格式: MP4（直接编码）")
    elif fmt == "prores":
        unreal.log("[RenderMV] 输出格式: Apple ProRes 422 HQ")
    else:
        unreal.log("[RenderMV] 输出格式: PNG 序列")


def setup_anti_aliasing(job, spatial=None, temporal=None):
    """配置抗锯齿采样（overscan 属性在 5.8 已移除，set_props 自动跳过）"""
    spatial = int(spatial or SPATIAL_SAMPLE_COUNT)
    temporal = int(temporal or TEMPORAL_SAMPLE_COUNT)
    aa = get_or_add_setting(job, unreal.MoviePipelineAntiAliasingSetting)
    set_props(aa, {
        "spatial_sample_count": spatial,
        "temporal_sample_count": temporal,
        "overscan": 0.0,
        "render_warm_up_count": 16,
    })

    unreal.log(f"[RenderMV] 抗锯齿: Spatial={spatial}, Temporal={temporal}")


def setup_resolution(job, output_dir=None, file_name_format=None, width=None, height=None):
    """配置输出分辨率/目录（5.8 属性差异由 set_props 自动跳过）"""
    res_setting = get_or_add_setting(job, unreal.MoviePipelineOutputSetting)
    target_dir = output_dir or OUTPUT_DIR
    width = int(width or OUTPUT_WIDTH)
    height = int(height or OUTPUT_HEIGHT)
    set_props(res_setting, {
        "output_resolution": unreal.IntPoint(width, height),
        "frame_rate": FRAME_RATE,
        "file_name_format": file_name_format or "{sequence_name}/{camera_name}_{frame_number}",
        "zero_pad_frame_numbers": 5,
        "handle_frame_count": 0,
    })
    # DirectoryPath 结构属性：优先整体赋值，失败则回退 .path。
    try:
        res_setting.output_directory = unreal.DirectoryPath(target_dir)
    except Exception:
        try:
            res_setting.output_directory.path = target_dir
        except Exception as e:
            unreal.log_warning(f"[RenderMV] 输出目录设置失败（用默认目录）: {e}")

    unreal.log(f"[RenderMV] 分辨率: {width}x{height} @ {FRAME_RATE.numerator}fps")
    unreal.log(f"[RenderMV] 输出目录: {target_dir}")


_MRQ_STATE = {
    "async": False,
    "mode": None,
    "opts": None,
    "submitted": False,
    "executor": None,
    "executor_done": False,
    "executor_success": False,
    "handle": None,
    "finalized": False,
    "frames_dir": None,
    "expected": 0,
    "last_frame_count": -1,
    "t0": 0.0,
    "batches": [],
    "batch_index": 0,
    "full_success": True,
}


def is_editor_commandlet():
    """MRQ 渲染禁止在 -run=pythonscript commandlet 中执行（无 Game/PIE world）。"""
    fn = getattr(unreal.SystemLibrary, "is_running_commandlet", None)
    if callable(fn):
        try:
            return bool(fn())
        except Exception:
            pass
    return any("commandlet" in str(a).lower() for a in sys.argv)


def _release_python_script():
    handle = _MRQ_STATE.get("handle")
    if handle is not None:
        try:
            unreal.unregister_slate_post_tick_callback(handle)
        except Exception:
            pass
        _MRQ_STATE["handle"] = None
    try:
        unreal.EditorPythonScripting.set_keep_python_script_alive(False)
    except Exception:
        pass


def _finish_session():
    if _MRQ_STATE.get("finalized"):
        return
    _MRQ_STATE["finalized"] = True
    # -ExecutePythonScript 运行器会在下一个 tick 检测到 keep_alive=False 后自行退出；
    # 在 Slate tick 回调里直接 quit_editor 会在 MRQ 清理阶段偶发 segfault。
    _release_python_script()


def _on_executor_finished(_executor, success):
    ok = bool(success)
    _MRQ_STATE["executor_done"] = True
    _MRQ_STATE["executor_success"] = ok
    unreal.log("[RenderMV] executor finished: %s" % ("PASS" if ok else "FAIL"))


def _install_completion_tick():
    try:
        unreal.EditorPythonScripting.set_keep_python_script_alive(True)
    except Exception as exc:
        unreal.log_warning(f"[RenderMV] 保持编辑器会话失败: {exc}")
    _MRQ_STATE["t0"] = time.time()
    _MRQ_STATE["finalized"] = False
    _MRQ_STATE["handle"] = unreal.register_slate_post_tick_callback(_completion_tick)
    unreal.log("[RenderMV] 已注册渲染完成轮询")


def _submit_next_batch():
    batches = _MRQ_STATE.get("batches") or []
    index = int(_MRQ_STATE.get("batch_index", 0))
    if index >= len(batches):
        return False
    start, end = batches[index]
    os.environ["MV_START_FRAME"] = str(start)
    os.environ["MV_END_FRAME"] = str(end)
    _MRQ_STATE["frames_dir"] = os.path.join(
        OUTPUT_DIR, _MRQ_STATE["opts"]["song_id"], "batch_%06d" % start)
    _MRQ_STATE["expected"] = end - start
    _MRQ_STATE["last_frame_count"] = -1
    _MRQ_STATE["executor_done"] = False
    _MRQ_STATE["executor_success"] = False
    os.makedirs(_MRQ_STATE["frames_dir"], exist_ok=True)
    unreal.log("[RenderMV] batch %d/%d: %d-%d" % (index + 1, len(batches), start, end))
    return bool(_render_range(start, end))


def _completion_tick(_delta_time):
    state = _MRQ_STATE
    frames_dir = state.get("frames_dir")
    try:
        count = len(collect_frames(frames_dir)) if frames_dir else 0
    except Exception:
        count = 0
    if count != state.get("last_frame_count") and count % 30 == 0:
        unreal.log("[RenderMV] frames %d/%d" % (count, state.get("expected", 0)))
        state["last_frame_count"] = count

    timed_out = time.time() - state.get("t0", 0.0) > float(
        os.environ.get("MV_RENDER_TIMEOUT", "900"))
    complete = bool(state.get("executor_done")) and count >= int(state.get("expected") or 0)

    if state.get("mode") == "preview":
        if complete or timed_out:
            ok = _finalize_preview(state["opts"], state.get("submitted")
                                   and state.get("executor_success", False))
            if not ok:
                unreal.log_error("[RenderMV] 预览像素验收 FAIL，禁止整段渲染")
            _finish_session()
        return

    if complete or timed_out:
        if not state.get("executor_success", False) or timed_out:
            state["full_success"] = False
        state["batch_index"] = int(state.get("batch_index", 0)) + 1
        if not timed_out and _submit_next_batch():
            return
        out = _write_render_report("full_render.json", [
            {"name": "batches", "status": "PASS" if state.get("full_success") else "FAIL",
             "detail": "%d batches" % len(state.get("batches") or [])}],
            "PASS" if state.get("full_success") else "FAIL", [])
        unreal.log("[RenderMV] full render -> %s" % out)
        _finish_session()


def _finalize_preview(opts, submitted):
    frames = collect_frames(preview_output_dir(opts["song_id"]))
    qa = verify_frames(frames)
    steps = [
        {"name": "frames", "status": "PASS" if len(frames) >= 3 else "FAIL",
         "detail": "%d frames" % len(frames)},
        {"name": "pixels", "status": qa["verdict"],
         "detail": "; ".join(qa["problems"]) or "角色可见且帧间有运动"},
        {"name": "mrq", "status": "PASS" if submitted else "FAIL"},
    ]
    out = _write_render_report("preview_qa.json", steps, qa["verdict"], [])
    unreal.log("[RenderMV] preview QA -> %s (%s)" % (out, qa["verdict"]))
    return bool(submitted) and qa["verdict"] == "PASS"


def get_queue_subsystem():
    """渲染入口固定使用编辑器侧队列（PIE Executor），不返回无 Game world 的核心侧。"""
    try:
        editor_cls = getattr(unreal, "MoviePipelineQueueSubsystem", None)
        editor_sub = unreal.get_editor_subsystem(editor_cls) if editor_cls else None
        if editor_sub is not None:
            return editor_sub, False
    except Exception:
        pass
    return None, True


def create_and_submit_job():
    """创建 MRQ Job 并用编辑器 PIE Executor 提交渲染。"""
    mode = _MRQ_STATE.get("mode") or "preview"
    opts = _MRQ_STATE.get("opts") or {}
    subsystem, is_engine_subsystem = get_queue_subsystem()
    if not subsystem or is_engine_subsystem:
        unreal.log_error("[RenderMV] 无法获取 MoviePipelineQueueSubsystem（编辑器会话）")
        return False

    if not unreal.load_asset(SEQUENCER_PATH):
        unreal.log_error(f"[RenderMV] 找不到 Sequencer: {SEQUENCER_PATH}")
        return False

    queue = subsystem.get_queue()
    for old_job in list(queue.get_jobs()):
        try:
            queue.delete_job(old_job)
        except Exception as exc:
            unreal.log_warning(f"[RenderMV] 清理旧 Job 失败: {exc}")

    sf = int(os.environ.get("MV_START_FRAME") or 0)
    ef = int(os.environ.get("MV_END_FRAME") or 0)
    is_preview = mode == "preview"
    output_dir = (preview_output_dir(opts.get("song_id", "mv")) if is_preview
                  else _MRQ_STATE.get("frames_dir") or OUTPUT_DIR)
    os.makedirs(output_dir, exist_ok=True)

    if hasattr(queue, "new_job"):
        job = queue.new_job(unreal.MoviePipelineExecutorJob)
    else:
        job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.sequence = unreal.SoftObjectPath(SEQUENCER_PATH)
    job.map = unreal.SoftObjectPath(MAP_PATH)
    job.job_name = "MV_%s_%d_%d" % (mode, sf, ef)

    unreal.log(f"[RenderMV] 创建 Job: {job.job_name}")
    unreal.log(f"  Sequencer: {SEQUENCER_PATH}")
    unreal.log(f"  Map: {MAP_PATH}")
    unreal.log(f"  Frames: {sf}-{ef}")

    if is_preview:
        unreal.log("[RenderMV] 预览跳过最高画质 CVars（避免 HWRT/Nanite shader  permutation 崩溃）")
    else:
        cvars = load_cvars_from_file(CVARS_FILE)
        if cvars:
            setup_console_variables(job, cvars)

    setup_output(job, force_png=True)
    get_or_add_setting(job, unreal.MoviePipelineDeferredPassBase)
    if str(os.environ.get("MV_NO_AUDIO", "")).strip().lower() in ("1", "true", "yes"):
        try:
            audio_cls = find_unreal_class("MoviePipelineAudioPass")
            cfg = job.get_configuration()
            if audio_cls is not None and hasattr(cfg, "get_all_settings"):
                for setting in list(cfg.get_all_settings()):
                    if unreal.is_instance(setting, audio_cls) and hasattr(cfg, "remove_setting"):
                        cfg.remove_setting(setting)
        except Exception as exc:
            unreal.log_warning(f"[RenderMV] 移除音频 Pass 失败: {exc}")
        unreal.log("[MVPipe] audio pass disabled (MV_NO_AUDIO)")
    if is_preview:
        setup_anti_aliasing(
            job,
            os.environ.get("MV_PREVIEW_SPATIAL", "2"),
            os.environ.get("MV_PREVIEW_TEMPORAL", "1"))
    else:
        setup_anti_aliasing(job)
    seq_name = SEQUENCER_PATH.rsplit("/", 1)[-1].split(".", 1)[0]
    if is_preview:
        width = os.environ.get("MV_PREVIEW_WIDTH", "960")
        height = os.environ.get("MV_PREVIEW_HEIGHT", "540")
    else:
        width, height = OUTPUT_WIDTH, OUTPUT_HEIGHT
    setup_resolution(job, output_dir=output_dir,
                     file_name_format="%s.{frame_number}" % seq_name,
                     width=width, height=height)

    warmup_cls = find_unreal_class("MoviePipelineWarmUpSetting")
    if warmup_cls is not None:
        warmup = get_or_add_setting(job, warmup_cls)
        set_props(warmup, {
            "warm_up_frame_count": 0 if is_preview else WARMUP_FRAMES,
            "bake_out_warm_up_frames": False,
        })

    if ef > sf:
        res_setting = get_or_add_setting(job, unreal.MoviePipelineOutputSetting)
        set_props(res_setting, {
            "use_custom_playback_range": True,
            "custom_start_frame": sf,
            "custom_end_frame": ef,
        })

    executor_cls = find_unreal_class("MoviePipelinePIEExecutor")
    if executor_cls is None:
        unreal.log_error("[RenderMV] 缺少 MoviePipelinePIEExecutor，无法在编辑器会话渲染")
        return False

    try:
        executor = unreal.new_object(executor_cls, subsystem)
    except Exception:
        executor = unreal.new_object(executor_cls)
    allow_fn = getattr(executor, "set_allow_using_unsaved_levels", None)
    if callable(allow_fn):
        try:
            allow_fn(True)
        except Exception:
            pass
    executor.on_executor_finished_delegate.add_callable(_on_executor_finished)
    _MRQ_STATE["executor"] = executor

    try:
        if hasattr(subsystem, "render_queue_with_executor_instance"):
            subsystem.render_queue_with_executor_instance(executor)
        else:
            returned = subsystem.render_queue_with_executor(executor_cls)
            if returned is not None:
                returned.on_executor_finished_delegate.add_callable(_on_executor_finished)
                _MRQ_STATE["executor"] = returned
    except Exception as exc:
        unreal.log_error(f"[RenderMV] MRQ 提交失败: {exc}")
        return False

    _MRQ_STATE["async"] = True
    _MRQ_STATE["submitted"] = True
    unreal.log(f"[RenderMV] ✅ 渲染已提交到 PIE Executor: {output_dir}")
    return True


def _render_range(start, end):
    os.environ["MV_START_FRAME"] = str(start)
    os.environ["MV_END_FRAME"] = str(end)
    return create_and_submit_job()


def _check_mrq():
    if is_editor_commandlet():
        unreal.log_error(
            "[RenderMV] -run=pythonscript commandlet 没有 Game/PIE world，禁止 MRQ 渲染；"
            "请用 -ExecutePythonScript 启动完整编辑器会话")
        return False
    subsystem, _ = get_queue_subsystem()
    if not subsystem:
        unreal.log_error("[RenderMV] Movie Render Queue 插件/子系统未启用！请启用 Movie Render Queue")
        return False
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return True


def run_preview(opts):
    """短预览：提交 PIE MRQ，逐帧轮询后写像素报告并退出编辑器会话。"""
    if not _check_mrq():
        return False
    start, end = parse_frame_range(opts["frames"], parse_frame_range(DEFAULT_PREVIEW_FRAMES))
    frames_dir = preview_output_dir(opts["song_id"])
    os.makedirs(frames_dir, exist_ok=True)
    _MRQ_STATE.update({
        "async": True, "mode": "preview", "opts": opts, "submitted": False,
        "executor": None, "executor_done": False, "executor_success": False,
        "frames_dir": frames_dir, "expected": end - start,
        "last_frame_count": -1, "batches": [], "batch_index": 0,
        "full_success": True,
    })
    if not _render_range(start, end):
        _finalize_preview(opts, False)
        _finish_session()
        return False
    _install_completion_tick()
    return True


def run_full(opts):
    """整段渲染：预览 PASS 且装配报告完整 PASS 后，按 60 帧顺序分批渲染。"""
    if not _check_mrq():
        return False
    assembly = _load_report(report_path("MVPipe_assemble.json"))
    preview = _load_report(report_path("preview_qa.json"))
    preview_qa = {
        "verdict": preview.get("verdict", "UNKNOWN"),
        "problems": preview.get("_verify_problems", []),
    }
    decision = render_gate_decision(assembly, preview_qa)
    if not decision["allowed"]:
        for problem in decision["problems"]:
            unreal.log_error("[RenderMV] 整段渲染门禁: %s" % problem)
        return False

    start, end = parse_frame_range(opts["frames"], parse_frame_range(DEFAULT_FULL_FRAMES))
    batches = build_batches(start, end, opts["batch_size"])
    _MRQ_STATE.update({
        "async": True, "mode": "full", "opts": opts, "submitted": False,
        "executor": None, "executor_done": False, "executor_success": False,
        "frames_dir": None, "expected": 0, "last_frame_count": -1,
        "batches": batches, "batch_index": 0, "full_success": True,
    })
    if not _submit_next_batch():
        out = _write_render_report("full_render.json", [
            {"name": "batch_1", "status": "FAIL", "detail": "submit failed"}],
            "FAIL", [])
        unreal.log_error("[RenderMV] 批次渲染提交失败，报告: %s" % out)
        _finish_session()
        return False
    _install_completion_tick()
    return True


def render_mv(argv=None):
    """唯一渲染入口：preview 先验收，full 必须过门禁。"""
    unreal.log("=" * 60)
    unreal.log("  音乐 MV 渲染入口（preview QA / full MRQ batches）")
    unreal.log("=" * 60)
    opts = parse_cli(argv)
    if opts["mode"] == "preview":
        return run_preview(opts)
    return run_full(opts)


# ============ 如果直接被命令行调用 ============
if __name__ == "__main__":
    raise SystemExit(0 if render_mv() else 1)
