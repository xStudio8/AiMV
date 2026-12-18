# -*- coding: utf-8 -*-
"""阶段一·资产库落地：把解析出的对白/动作从"内联_字段"升级为正式资产库引用。
- library/dialogue/dlg_<id>.json   每条对白一个资产(说话人/原文/所属镜头/集)
- library/actions/act_<id>.json    动作资产(由镜头文本里的动作动词归一得到)
- library/dialogue/_index.json 、 library/actions/_index.json
- 角色索引 _index.json 改为"合并写"，不再覆盖5部剧既有角色(修xiyou解析器覆盖bug)
镜头里保留 dialogue_id；action_id 从 null 升级为对动作库的有效引用(可多镜头复用同一动作)。
"""
import os,json,re,hashlib

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB=os.path.join(ROOT,"library")
DLIB=os.path.join(LIB,"dialogue")
ALIB=os.path.join(LIB,"actions")
CLIB=os.path.join(LIB,"characters")

# ---- 动作动词归一：把叙述里的动作映射到可复用的动作资产 ----
ACTION_RULES=[
    ("act_fight",   ["打","战","斗","杀","挥","劈","刺","棍","棒","举棒","相持","交锋","厮杀"]),
    ("act_cloud",   ["驾云","腾云","驾起云","纵云","云雾","筋斗云"]),
    ("act_move",    ["走","行","进","来到","径到","奔","赶","退","转","回","出","入","至"]),
    ("act_speak",   ["道","说","叫","喊","问","答","笑道","喝道"]),
    ("act_see",     ["看","见","观","望","睁眼","举目","抬头"]),
    ("act_eat",     ["吃","饭","斋","饮酒","喝茶"]),
    ("act_kowtow",  ["拜","跪","叩","行礼","参拜","合掌"]),
    ("act_transform",["变","摇身一变","现出本相","现原身","变化"]),
]
ACTION_NAME={"act_fight":"打斗","act_cloud":"腾云驾雾","act_move":"移动走位","act_speak":"说话",
    "act_see":"观看","act_eat":"饮食","act_kowtow":"行礼拜见","act_transform":"变化法术","act_idle":"静止/陈述"}

def classify_action(text):
    if not text: return "act_idle"
    for aid,kws in ACTION_RULES:
        for k in kws:
            if k in text: return aid
    return "act_idle"

def _stable_id(prefix,raw):
    h=hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}_{h}"

# ---------- 对白资产 ----------
def build_dialogue_library(series_dir,episode_files):
    """读 _dialogue_extracted.json + 各集镜头，落成 library/dialogue/*.json 与 index。"""
    os.makedirs(DLIB,exist_ok=True)
    recs=[]
    for epf in episode_files:
        ep=json.load(open(epf,encoding="utf-8"))
        for sc in ep.get("scenes",[]):
            for sh in sc.get("shots",[]):
                for d in sh.get("_dialogue",[]) or []:
                    line=d.get("line","")
                    did=sh.get("dialogue_id") or _stable_id("dl",line)
                    recs.append({"dialogue_id":did,"ep":ep.get("ep"),
                        "shot_id":sh.get("shot_id"),"speaker":d.get("speaker"),
                        "speaker_raw":d.get("speaker_raw"),"verb":d.get("verb"),"line":line})
    # 去重(同did保留首条)
    seen={};uniq=[]
    for r in recs:
        if r["dialogue_id"] in seen: continue
        seen[r["dialogue_id"]]=True;uniq.append(r)
    for r in uniq:
        p=os.path.join(DLIB,f"{r['dialogue_id']}.json")
        json.dump({"dialogue_id":r["dialogue_id"],"line":r["line"],
                   "speaker":r["speaker"],"speaker_raw":r["speaker_raw"],
                   "verb":r["verb"],"ep":r["ep"],"shot_id":r["shot_id"],
                   "status":"parsed"},open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump({"count":len(uniq),"entries":[{"dialogue_id":r["dialogue_id"],
               "speaker":r["speaker"],"ep":r["ep"],"shot_id":r["shot_id"]} for r in uniq]},
              open(os.path.join(DLIB,"_index.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    return len(uniq)

# ---------- 动作资产(按归一类型去重复用) ----------
def build_action_library(series_dir,episode_files):
    os.makedirs(ALIB,exist_ok=True)
    # 统计每种动作类型被引用的镜头
    used={}
    for epf in episode_files:
        ep=json.load(open(epf,encoding="utf-8"))
        for sc in ep.get("scenes",[]):
            for sh in sc.get("shots",[]):
                txt=sh.get("_text","") or "".join(d.get("line","") for d in (sh.get("_dialogue") or []))
                aid=classify_action(txt)
                used.setdefault(aid,[]).append(sh.get("shot_id"))
    entries=[]
    for aid,shots in used.items():
        json.dump({"action_id":aid,"name":ACTION_NAME.get(aid,aid),
                   "ref_count":len(shots),"sample_shots":shots[:5],"status":"parsed"},
                  open(os.path.join(ALIB,f"{aid}.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        entries.append({"action_id":aid,"name":ACTION_NAME.get(aid,aid),"ref_count":len(shots)})
    json.dump({"count":len(entries),"entries":entries},
              open(os.path.join(ALIB,"_index.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    return used  # shot级映射留给调用方回写action_id

# ---------- 角色索引：合并写(不覆盖既有) ----------
def merge_character_index():
    """扫描磁盘所有 ch_*.json，合并进 _index.json；保留既有name，缺失补默认。"""
    disk=[f[:-5] for f in os.listdir(CLIB) if f.startswith("ch_") and f.endswith(".json")]
    old={}
    p=os.path.join(CLIB,"_index.json")
    if os.path.exists(p):
        try: old={e["char_id"]:e for e in json.load(open(p,encoding="utf-8"))["entries"]}
        except Exception: old={}
    entries=[]
    for cid in sorted(disk):
        name=old.get(cid,{}).get("name")
        if not name:
            try: name=json.load(open(os.path.join(CLIB,f"{cid}.json"),encoding="utf-8")).get("name",cid)
            except Exception: name=cid
        entries.append({"char_id":cid,"master":f"{cid}.json","name":name})
    json.dump({"entries":entries},open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    return len(entries)

if __name__=="__main__":
    import glob
    sd=os.path.join(ROOT,"series","sr100_xiyouji")
    eps=sorted(glob.glob(os.path.join(sd,"episodes","ep*","episode.json")))
    n=build_dialogue_library(sd,eps)
    used=build_action_library(sd,eps)
    m=merge_character_index()
    print(f"对白资产:{n}  动作类型:{len(used)}  角色索引合并后:{m}")
