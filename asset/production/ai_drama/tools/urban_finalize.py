# -*- coding: utf-8 -*-
"""白夜行(都市)整书阶段一收尾：
1) 用"都市向"动作规则回填 shot.action_id（原解析器全为 null）
2) 注册到 library/actions（source=urban，不与仙侠动作混淆）
3) 填充跨集 continuity_state（inherited<-上集outgoing，outgoing=本集末世界状态）
4) 输出整书验证报告 _eval_full.json
"""
import os,json,glob,collections,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE=os.path.join(ROOT,"series","sr101_baiyexing")
ALIB=os.path.join(ROOT,"library","actions")

# 都市向动作规则（顺序=优先级）
URBAN_RULES=[
    ("act_call",   ["打电话","电话","拨号","听筒","手机响","接起","挂断","留言机","公用电话"]),
    ("act_drive",  ["开车","驾驶","车子","轿车","方向盘","驶","停车","下车","上车","引擎"]),
    ("act_read",   ["看报","报纸","阅读","翻阅","文件","资料","剪报","笔记本","记录","写着","读到"]),
    ("act_surveil",["跟踪","监视","盯","调查","侦查","尾随","窥探","观察","取证","拍摄","相机","镜头"]),
    ("act_eat",    ["吃","餐","咖啡","喝茶","饮酒","喝酒","点菜","餐厅","食堂"]),
    ("act_speak",  ["道","说","叫","喊","问","答","告诉","说道","回答","招呼","寒暄"]),
    ("act_see",    ["看","见","望","注视","盯着","抬头","环视","目光","视线"]),
    ("act_move",   ["走","行","进","来到","奔","赶","退","转","回","出","入","至","站起","坐下","推开"]),
    ("act_think",  ["想","回忆","想起","思索","考虑","记得","觉得","认为","自问"]),
]
ACTION_NAME={"act_call":"打电话","act_drive":"驾车","act_read":"阅读查阅","act_surveil":"跟踪调查",
    "act_eat":"饮食","act_speak":"说话","act_see":"观看","act_move":"移动走位","act_think":"思忖回忆",
    "act_idle":"静止/陈述"}

def classify(text):
    if not text: return "act_idle"
    for aid,kws in URBAN_RULES:
        for k in kws:
            if k in text: return aid
    return "act_idle"

def main():
    eps=sorted(glob.glob(os.path.join(BASE,"episodes","ep*","episode.json")))
    actc=collections.Counter(); tot_sh=0; dl=0
    prev_out={}
    chain=[]; cast_union=set()
    for f in eps:
        ep=json.load(open(f,encoding="utf-8"))
        # 继承上一集 outgoing
        inh={"inherited_from":ep.get("continuity_from"),
             "cast_carryover":prev_out.get("active_cast",[]),
             "last_location":prev_out.get("last_location")}
        active=set(); loc=None
        for sc in ep.get("scenes",[]):
            if sc.get("location"): loc=sc.get("location")
            for sh in sc.get("shots",[]):
                tot_sh+=1
                a=classify(sh.get("_text"))
                sh["action_id"]=a; actc[a]+=1
                if sh.get("dialogue_id"): dl+=1
                for c in (sh.get("characters") or []):
                    active.add(c if isinstance(c,str) else c.get("char_id"))
        active.discard(None); cast_union|=active
        outgoing={"active_cast":sorted([c for c in active if c]),"last_location":loc}
        ep["continuity_state"]={"inherited":{k:v for k,v in inh.items() if v},"outgoing":outgoing}
        json.dump(ep,open(f,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        chain.append((ep.get("episode_id"),ep.get("continuity_from"),len(inh.get("cast_carryover",[])),len(outgoing["active_cast"])))
        prev_out=outgoing
    # 注册动作库（都市）
    os.makedirs(ALIB,exist_ok=True)
    for aid,cnt in actc.most_common():
        p=os.path.join(ALIB,f"{aid}.json")
        rec={"action_id":aid,"name":ACTION_NAME.get(aid,aid),"count":cnt,
             "source":"urban_baiyexing","note":"都市对照剧动作(白夜行整书归类)"}
        json.dump(rec,open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    idxp=os.path.join(ALIB,"_index.json")
    idx=json.load(open(idxp,encoding="utf-8")) if os.path.exists(idxp) else {}
    cur=idx.get("entries",[]) if isinstance(idx,dict) else (idx if isinstance(idx,list) else [])
    have={e.get("action_id") for e in cur}
    for aid,cnt in actc.most_common():
        if aid not in have:
            cur.append({"action_id":aid,"name":ACTION_NAME.get(aid,aid),"ref_count":cnt,"source":"urban_baiyexing"})
    if isinstance(idx,dict): idx["entries"]=cur
    json.dump(idx if isinstance(idx,dict) else cur,open(idxp,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    rep={"book":"白夜行","episodes":len(eps),"shots":tot_sh,"dialogue_refs":dl,
         "action_dist":dict(actc.most_common()),"action_names":ACTION_NAME,
         "cast_union":sorted([c for c in cast_union if c]),
         "continuity_chain":[{"ep":c[0],"from":c[1],"carryover":c[2],"active_cast":c[3]} for c in chain],
         "continuity_broken":[c[0] for c in chain if c[1] is None and c[0]!="sr101_ep01"]}
    json.dump(rep,open(os.path.join(BASE,"_eval_full.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    print(json.dumps(rep,ensure_ascii=False,indent=1))

if __name__=="__main__":
    main()
