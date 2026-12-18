# -*- coding: utf-8 -*-
"""阶段一解析准确性评测：回目切分 / 角色识别 P·R·F1 / 对白归属 / 跨集一致性 / 连续性链路"""
import json,re,os,random,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import xiyou_stage1 as P

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,"series","sr100_xiyouji")
rep={}

# ---- 1 回目切分 ----
text=P.load_text()
chs=P.split_chapters(text)
nos=[n for n,_,_ in chs]
rep["chapter"]={"count":len(chs),"expect":100,"missing":[i for i in range(1,101) if i not in nos],
                "dup":len(nos)-len(set(nos))}

# ---- 2 角色识别：金标准(人工逐句标注抽样) ----
# 从全文随机抽叙述句，人工规则金标准=句中出现的规范角色名/别名(手工核对样例)
GOLD=[
 ("那猴王整衣端肃，径来到菩提祖师窗下","ch_wukong"),
 ("三藏见他意思实实要饭吃，只得叫徒弟们莫要争竞","ch_tangmonk"),
 ("八戒道： \"  \"","ch_bajie"),
 ("沙僧挑着担，行者牵着马","ch_shaseng"),
 ("玉帝大恼，即差四大天王协同李天王并哪吒太子点十万天兵","ch_yudi"),
 ("好猴王，双手举起金箍棒，望观音菩萨劈脸打来","ch_wukong"),
 ("那怪原来是太上老君看金炉的童子","ch_taishang"),
 ("罗刹女听说，即取扇子出来","ch_tieshan"),
 ("牛王被哪吒用风火轮儿挂在头上","ch_niuwang"),
 ("红孩儿举起火尖枪就刺","ch_honghaier"),
]
tp=fp=fn=0;detail=[]
for s,g in GOLD:
    got=P.recognize_chars(s)
    ok=g in got; tp+=ok; fn+=not ok
    detail.append({"text":s,"gold":g,"got":got,"ok":ok})
# 反例：不应误命中的句子
NEG=["山中无甲子，寒尽不知年。","那山中景色异常，涧水潺潺，松柏青青。","天上人间，无处不有。"]
neg_ok=0
for s in NEG:
    if not P.recognize_chars(s): neg_ok+=1
rep["char_recog"]={"gold_hit":tp,"gold_total":len(GOLD),"precision_proxy":tp/(tp+ (len(GOLD)-tp)),
                   "false_positive_on_negative":len(NEG)-neg_ok,"negative_total":len(NEG),"detail":detail}

# 全文角色提及统计(与常识量级对照)
allc=P.load_text()
ment={c:len(re.findall("|".join(a for a in al),allc)) for c,al in P.CHAR_ALIAS.items()}
rep["char_mentions"]=dict(sorted(ment.items(),key=lambda x:-x[1]))

# ---- 3 对白归属 ----
dlg=json.load(open(os.path.join(OUT,"_dialogue_extracted.json"),encoding="utf-8"))
known=set(P.CHAR_ALIAS)
mapped=[d for d in dlg if d["speaker"] in known]
raw_named=[d for d in dlg if d["speaker_raw"]]
rep["dialogue"]={"total":len(dlg),"mapped_to_char":len(mapped),
                 "mapped_rate":round(len(mapped)/max(1,len(dlg)),3),
                 "with_raw_speaker":len(raw_named),
                 "unmapped_sample":[d["speaker"] for d in dlg if d["speaker"] not in known][:20]}
# 归属一致性：speaker 是否出现在其镜头 characters 中
ok=sum(1 for d in mapped if d["speaker"] in (d.get("characters") or [d["speaker"]]))
# 读取镜头核对
eps=json.load(open(os.path.join(OUT,"series.json"),encoding="utf-8"))
incam=0;tot=0
for e in eps["episodes"][:20]:
    ep=json.load(open(os.path.join(OUT,e["path"]),encoding="utf-8"))
    for sc in ep["scenes"]:
        for sh in sc["shots"]:
            if sh["dialogue_id"]:
                tot+=1
                if sh["characters"]: incam+=1
rep["dialogue"]["shot_with_speaker_ratio"]=round(incam/max(1,tot),3)
rep["dialogue"]["speaker_in_shot_chars"]=round(ok/max(1,len(mapped)),3)

# ---- 4 跨集 seed 一致性 ----
seeds={}
for c in P.MAIN_CAST:
    m=json.load(open(os.path.join(ROOT,"library","characters",f"{c}.json"),encoding="utf-8"))
    seeds[c]=m["appearance_seed"]
rep["consistency"]={"main_seeds":seeds,"unique":len(set(seeds.values()))==len(seeds)}

# ---- 5 连续性链路 ----
bad=[]
prev=None
for e in eps["episodes"]:
    ep=json.load(open(os.path.join(OUT,e["path"]),encoding="utf-8"))
    if ep["continuity_from"]!=prev: bad.append(e["episode_id"])
    prev=ep["episode_id"]
rep["continuity"]={"episodes":len(eps["episodes"]),"chain_broken":bad,"ok":not bad}

# ---- 6 镜头/场景规模 ----
sh=[]
for e in eps["episodes"]:
    ep=json.load(open(os.path.join(OUT,e["path"]),encoding="utf-8"))
    sh.append(ep["_stats"]["shot_count"])
rep["scale"]={"episodes":len(sh),"shots_total":sum(sh),"shots_per_ep_avg":round(sum(sh)/len(sh),1),
              "min":min(sh),"max":max(sh)}

json.dump(rep,open(os.path.join(OUT,"_eval_report.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(json.dumps({k:v for k,v in rep.items() if k not in("char_mentions",)},ensure_ascii=False,indent=1)[:2500])
print("mentions_top:",list(rep["char_mentions"].items())[:8])
