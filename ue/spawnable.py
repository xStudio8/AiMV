# -*- coding: utf-8 -*-
"""角色/相机/灯光绑定：唯一 spawnable 封装。

模块功能：创建 spawnable 绑定并提供稳定的 binding key；禁止 possessable 回退。
"""
try:
    import unreal
except ImportError:  # 纯数据/静态测试可导入本模块；实际创建绑定必须回到 UE 环境
    unreal = None

try:
    from ue.common import log
except ImportError:  # 纯数据测试可导入；UE 生产环境 ue.common 一定可用
    def log(msg):
        print("[spawnable] %s" % msg)

SEQX = getattr(unreal, "MovieSceneSequenceExtensions", None) if unreal else None


def _require_seqx():
    if SEQX is None:
        raise RuntimeError("spawnable 绑定必须在 UE Python 环境执行")
    return SEQX


def spawn_actor_binding(seq, actor, name=None):
    """创建 spawnable 绑定；失败立即抛错，不回退 possessable。"""
    binding = _require_seqx().add_spawnable_from_instance(seq, actor)
    if binding is None:
        actor_name = getattr(actor, "get_name", lambda: str(actor))()
        raise RuntimeError("spawnable binding failed: %s" % actor_name)
    if name:
        try:
            binding.set_name(name)
        except Exception:
            pass
    log("spawnable binding ready: %s" % (name or getattr(actor, "get_name", lambda: str(actor))()))
    return binding


def add_actor_binding(seq, actor, name=None):
    """兼容旧调用名；行为与 spawn_actor_binding 一致。"""
    return spawn_actor_binding(seq, actor, name)


def binding_key(binding):
    """用 Guid.to_string() 生成稳定键，避免 Guid 实例比较不可靠。"""
    guid = binding.get_editor_property("binding_id")
    if guid is None:
        raise RuntimeError("binding has no binding_id")
    if hasattr(guid, "to_string"):
        return guid.to_string()
    return str(guid)


def binding_id(seq, binding):
    """绑定 → MovieSceneObjectBindingID（CameraCut 用）。"""
    seqx = _require_seqx()
    guid = binding.get_editor_property("binding_id")
    if guid is None:
        return seqx.get_binding_id(seq, binding)
    if unreal is None:
        raise RuntimeError("MovieSceneObjectBindingID 需要 UE Python 环境")
    oid = unreal.MovieSceneObjectBindingID()
    oid.set_editor_property("guid", guid)
    return oid
