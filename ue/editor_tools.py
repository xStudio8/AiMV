# -*- coding: utf-8 -*-
"""MV 编辑器工具菜单: 编辑器菜单栏注册 "MV 工具" 子菜单, 点击即执行对应脚本。

模块功能：在 UE 编辑器菜单栏注册 "MV 工具" 子菜单，点击时 exec 磁盘脚本的最新内容。
特点: 菜单项执行时 exec 磁盘上脚本的【当前内容】—— 改完脚本文件直接点菜单即生效,
无需 reload / 重启编辑器 / 敲命令。

注册方式:
  1. 随编辑器启动自动注册 (init_unreal.py 已 import 本模块)
  2. 手动补注册: import sys; sys.path.append(r"<工程根>\Scripts\MV")
                  import ue.editor_tools as t; t.register()
"""
import os
import unreal

_MV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ue/ -> MV

SCRIPTS = {
    "修复 SEC_* 绑定/相机/灯光": os.path.join(_MV, "tools", "_fix_sections_in_editor.py"),
    "验收 SEC_* 解析 (编辑器标准)": os.path.join(_MV, "tools", "_verify_sections_in_editor.py"),
    "场景优化 (隐藏遗留/空白 Actor)": os.path.join(_MV, "tools", "_optimize_stage_headless.py"),
    "渲染 MV 出片 (render_mv)": os.path.join(_MV, "ue", "render_mv.py"),
}


def _exec_script(path):
    """点击菜单时读取磁盘上的最新内容执行 (改脚本即生效)。"""
    unreal.log("[MVTool] 执行: %s" % path)
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    try:
        exec(compile(code, path, "exec"), {"__name__": "__mvtool__"})
        unreal.log("[MVTool] 完成: %s" % path)
    except Exception:
        import traceback
        unreal.log_error("[MVTool] 执行失败: %s\n%s" % (path, traceback.format_exc()))


def register(force=False):
    menus = unreal.ToolMenus.get()
    owner = menus.find_menu("LevelEditor.MainMenu")
    if owner is None:
        unreal.log_warning("[MVTool] 未找到 LevelEditor.MainMenu")
        return
    # 已注册则跳过 (除非 force)
    if not force and menus.find_menu("LevelEditor.MainMenu.MVTools"):
        unreal.log("[MVTool] 菜单已存在")
        return

    sub = owner.add_sub_menu(owner.get_name(), "MVTools", "MVTools", "MV 工具", "音乐 MV 管线工具")
    for i, (label, path) in enumerate(SCRIPTS.items()):
        entry = unreal.ToolMenuEntry(
            name="MVTool_%d" % i,
            type=unreal.MultiBlockType.MENU_ENTRY,
            insert_position=unreal.ToolMenuInsert("", unreal.ToolMenuInsertType.FIRST),
        )
        entry.set_label(label)
        entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON,
                                 "python",
                                  string='import ue.editor_tools as t; t._exec_script(r"%s")' % path)
        sub.add_menu_entry("MVTools", entry)
    menus.refresh_all_widgets()
    unreal.log("[MVTool] 菜单注册完成: 菜单栏 -> MV 工具")


# 编辑器启动时自动注册 (init_unreal.py import 本模块时触发)
register()
