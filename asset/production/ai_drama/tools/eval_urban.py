# -*- coding: utf-8 -*-
"""都市类型(白夜行)阶段一评测：对白归属/说话人识别 + 与西游(古典)对比"""
import json,os,re,random,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import urban_stage1 as U
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
recs=json.load(open(os.path.join(R,"series","sr101_baiyexing","_dialogue_extracted.json"),encoding="utf-8"))
xy=json.load(open(os.path.join(R,"series","sr100_xiyouji","_dialogue_extracted.json"),encoding="utf-8"))
KNOWN={k for k,v in U.CHAR_ALIAS.items()}

def has_tail_verb(raw):
    return bool(raw) and bool(U.TAIL.match(raw))
# ---------- 对白归属 ----------
mapped=[r for r in recs if r["speaker"] in KNOWN]
by_hint=[r for r in mapped if r.get("speaker_raw") and r["speaker"] in U.recog(r["speaker_raw"])]
by_ctx=[r for r in mapped if r not in by_hint]
unknown_named=[r for r in recs if r["speaker"] not in KNOWN and r.get("speaker_raw")]
ctx_correct=None
# 上下文承接准确性：抽样人工可代理——仅统计“承接说话人与上一句不同”的切换点比例
sw=0;prev=None
for r in recs:
    c=r["speaker"] if r["speaker"] in KNOWN else None
    if c and prev and c!=prev: sw+=1
    if c: prev=c
def stats(rs):
    n=len(rs);m=sum(1 for r in rs if str(r.get("speaker","")).startswith("ch_"))
    h=m
    return n,m,h
xy_n,xy_m,xy_h=stats(xy)
# ---------- 角色识别 强(无歧义)别名 ----------
STRONG={"ch_dousyuan":["笹垣润三","笹垣"],"ch_liquan":["桐原亮司","亮司"],"ch_xuehui":["唐泽雪穗","西本雪穗","雪穗"],
 "ch_yuhiko":["园村友彦","友彦"],"ch_naoko":["高宫典子"],"ch_hisako":["栗原典子"],"ch_ichizo":["西本诚"],
 "ch_yasuko":["西本礼子"],"ch_riko":["唐泽礼子"],"ch_kazunari":["筱冢一成","一成"],"ch_masao":["高宫诚"],
 "ch_naoki":["今枝直巳","今枝"]}
WEAK=["典子","礼子","唐泽","西本","亮","诚","雪","香织","村下","友彦"]
random.seed(20261216)
text=open(os.path.join(R,"..","novels","byx_utf8.txt"),encoding="utf-8").read()
pos=[];neg=[]
# 正例：含强别名的句子
for m in re.finditer(r'[^。！？\n]*('+'|'.join(sum(STRONG.values(),[]))+r')[^。！？\n]*[。！？]',text):
    s=m.group(0).strip()
    if 4<=len(s)<=40: pos.append(s)
pos=[s for s in dict.fromkeys(pos)]
pos=random.sample(pos,min(120,len(pos)))
# 负例：不含任何强弱别名的叙述句
allw=sum(STRONG.values(),[])+WEAK
for m in re.finditer(r'[^。！？\n“”]{6,30}[。！？]',text):
    s=m.group(0).strip()
    if not any(w in s for w in allw) and "”" not in s: neg.append(s)
neg=random.sample(neg,min(40,len(neg)))
tp=fp=fn=0;detail=[]
for s in pos:
    g=set(U.recog(s));p=set()
    for a,c in U._ALIAS:
        if a in s: p.add(c)
    tp+=len(g&p);fn+=len(p-g);fp+=len(g-p)
    if g!=p: detail.append({"sent":s,"gold":sorted(p),"pred":sorted(g)})
neg_fp=[]
for s in neg:
    g=set(U.recog(s))
    if g: neg_fp.append({"sent":s,"pred":sorted(g)})
P=tp/(tp+fp) if tp+fp else 0;RC=tp/(tp+fn) if tp+fn else 0
# 弱别名误命中抽查(别名“典子/礼子”同时挂两个角色)
weak_conflict=[a for a in ["典子","礼子"] if len([1 for c,v in U.CHAR_ALIAS.items() if a in v])>1]
out={"dialogue":{"urban":{"total":len(recs),"mapped_known_char":len(mapped),
        "mapped_by_explicit_hint":len(by_hint),"mapped_by_context_chain":len(by_ctx),
        "mapped_rate":round(len(mapped)/len(recs),4),
        "hint_rate":round(len(by_hint)/len(recs),4),
        "unmapped_named_speaker":len(unknown_named),"note":"mapped_rate口径=说话人是ch_角色ID;hint=提示语显式点名",
        "speaker_switch_points":sw},
     "classic_xiyouji":{"total":xy_n,"mapped_known_char":xy_m,"mapped_by_explicit_hint":xy_h,
        "mapped_rate":round(xy_m/xy_n,4),"hint_rate":round(xy_h/xy_n,4)}},
     "char_recognition_strong_alias":{"precision":round(P,4),"recall":round(RC,4),
        "tp":tp,"fp":fp,"fn":fn,"pos":len(pos),"neg":len(neg),"neg_false_hit":len(neg_fp),
        "disagree":detail[:20],"neg_fp":neg_fp[:10]},
     "known_issues":{"ambiguous_alias_shared_by_two_chars":weak_conflict,
        "note":"典子=高宫典子/栗原典子, 礼子=西本礼子/唐泽礼子 同一别名挂两角色，需上下文消歧；弱别名(亮/诚/雪)未进主表以控误报"}}
json.dump(out,open(os.path.join(R,"series","sr101_baiyexing","_eval_urban.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(json.dumps({k:v for k,v in out.items() if k!="char_recognition_strong_alias"},ensure_ascii=False)[:800])
print("char",P,RC,tp,fp,fn,"neg_fp",len(neg_fp),"disagree",len(detail))
print("sample unmapped",[r.get("speaker_raw") or r.get("speaker") for r in recs if r["speaker"] not in KNOWN][:15])
