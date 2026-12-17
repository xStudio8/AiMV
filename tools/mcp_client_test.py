# -*- coding: utf-8 -*-
"""独立 MCP 客户端: 走 HTTP 对 Unreal MCP 服务器做 initialize + tools/list,
检查 PCG 工具/工具集是否可用. 不依赖 unreal 模块."""
# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

import json
import os
import urllib.request

URL = "http://127.0.0.1:8000/mcp"
from mv_log import report_path

OUT = report_path("mcp_test_result.txt")


def post(payload, session_id=None):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(URL, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json, text/event-stream")
    if session_id:
        req.add_header("Mcp-Session-Id", session_id)
    try:
        resp = urllib.request.urlopen(req, timeout=20)
    except Exception as e:
        return {"__error__": str(e)}, None
    sid = resp.headers.get("Mcp-Session-Id")
    body = resp.read().decode("utf-8", "ignore")
    ct = resp.headers.get("Content-Type", "")
    return parse_body(body, ct), sid


def parse_body(body, ct):
    body = body.strip()
    if not body:
        return None
    if "text/event-stream" in ct or body.startswith("data:"):
        out = None
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                chunk = line[len("data:"):].strip()
                if chunk and chunk != "[DONE]":
                    try:
                        out = json.loads(chunk)
                    except Exception:
                        pass
        return out
    try:
        return json.loads(body)
    except Exception:
        return {"__raw__": body}


def call_tool(name, args=None):
    payload = {
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}},
    }
    res, _ = post(payload, SESSION)
    if not res or "result" not in res:
        return None
    content = res["result"].get("content", [])
    texts = []
    for c in content:
        if isinstance(c, dict) and c.get("type") == "text":
            texts.append(c.get("text", ""))
    return "\n".join(texts)


lines = []
try:
    # 1. initialize
    init = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "cb-test-client", "version": "1.0"},
        },
    }
    res, SESSION = post(init)
    lines.append("INIT ok=%s err=%s" % (res is not None and "error" not in res,
                                        res.get("error") if isinstance(res, dict) else res))
    # 2. initialized notification
    post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, SESSION)
    # 3. tools/list
    tl, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, SESSION)
    tools = []
    if isinstance(tl, dict) and "result" in tl:
        tools = tl["result"].get("tools", [])
    names = [t.get("name", "") for t in tools]
    pcg = [n for n in names if "pcg" in n.lower()]
    lines.append("TOOLS total=%d pcg_in_tools=%d" % (len(names), len(pcg)))
    lines.append("PCG_TOOLS_SAMPLE=%s" % json.dumps(pcg[:40], ensure_ascii=False))
    # 4. 若工具列表里没有直接 PCG 工具, 尝试用 list_toolsets 元工具确认 PCG 工具集存在
    if len(pcg) == 0:
        txt = call_tool("list_toolsets")
        if txt is not None:
            has_pcg = "pcg" in txt.lower()
            lines.append("LIST_TOOLSETS has_pcg_toolset=%s (len=%d)" % (has_pcg, len(txt)))
            # 找到 PCG 工具集那一行, 提取名并 describe
            for line in txt.splitlines():
                if "pcg" in line.lower():
                    lines.append("PCG_TOOLSET_LINE=%s" % line.strip())
                    name = line.split(":")[0].strip().lstrip("- ").strip()
                    desc = call_tool("describe_toolset", {"toolset_name": name})
                    if not desc:
                        desc = call_tool("describe_toolset", {"toolset_name": "PCGToolset.PCGToolset"})
                    lines.append("DESCRIBE_PCG_OK=%s" % (desc is not None))
                    lines.append("DESCRIBE_PCG=%s" % (desc[:1800] if desc else "None"))
                    break
        else:
            lines.append("LIST_TOOLSETS unavailable")
    lines.append("ALL_TOOL_NAMES=%s" % json.dumps(names, ensure_ascii=False))
except Exception as e:
    lines.append("FATAL %s" % e)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("\n".join(lines))
