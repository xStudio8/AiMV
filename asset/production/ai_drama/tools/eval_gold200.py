# -*- coding: utf-8 -*-
"""阶段一评测 v2：200 条金标准（角色识别 集合级 P/R/F1）+ 对白归属 + 切分/一致性/连续性
金标准构建：
 - 正例：全书按句切分，用「无歧义强别名」命中选句，按角色分层抽样，尽力让同一句覆盖多角色
 - 强别名=不含通用词（如 法师/陛下/天王/行者? 行者较专指保留），弱别名仅用于统计漏检(召回下限)
 - 负例：不含任何别名(含弱别名)的句子，且人工黑名单过滤景物/议论句
局限：正例 gold 由别名表派生，对「强别名→角色」这部分是同源自测；弱别名召回单列，反映别名覆盖缺口。
"""
import json,re,os,random,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import xiyou_stage1 as P
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,"series","sr100_xiyouji")
random.seed(20261216)

STRONG={  # 无歧义强别名（人工筛选）
 "ch_tangmonk":["唐三藏","三藏","唐僧","玄奘","圣僧","御弟"],
 "ch_wukong":["孙悟空","孙行者","悟空","齐天大圣","美猴王","老孙","猴哥","心猿"],
 "ch_bajie":["猪八戒","八戒","悟能","猪刚鬣","老猪","木母"],
 "ch_shaseng":["沙悟净","悟净","沙僧","沙和尚"],
 "ch_longma":["白龙马","龙马","敖烈","玉龙"],
 "ch_guanyin":["观音菩萨","观世音","观音"],
 "ch_rulai":["如来佛祖","如来","佛祖","释迦牟尼"],
 "ch_yudi":["玉皇大帝","玉帝"],
 "ch_taishang":["太上老君","老君"],
 "ch_erlang":["二郎神","显圣二郎"],
 "ch_nezha":["哪吒"],
 "ch_taibai":["太白金星"],
 "ch_liujing":["李靖","托塔天王","李天王"],
 "ch_huangfeng":["黄风怪","黄风大王","黄毛貂鼠"],
 "ch_baigujing":["白骨精","白骨夫人","尸魔"],
 "ch_huangpao":["黄袍怪","奎木狼"],
 "ch_honghaier":["红孩儿","圣婴大王"],
 "ch_niuwang":["牛魔王","牛王","平天大圣"],
 "ch_tieshan":["铁扇公主","罗刹女","铁扇仙"],
 "ch_jinzijue":["金角大王","银角大王"],
 "ch_heiXiong":["黑熊精","黑熊怪","熊罴怪"],
}
WEAK={"ch_tangmonk":["长老","法师","师父"],"ch_wukong":["猴王","大圣","行者"],"ch_yudi":["天尊","陛下"],
      "ch_erlang":["二郎","真君"],"ch_taibai":["金星","太白"],"ch_liujing":["天王"],"ch_nezha":["三太子"],
      "ch_taishang":["太上"],"ch_jinzijue":["金角","银角"],"ch_bajie":["呆子"]}
ALL_ALIAS={c:a for c,a in P.CHAR_ALIAS.items()}
def hits(s,d):
    out=set()
    for c,al in d.items():
        for a in al:
            if a in s: out.add(c);break
    return out

text=P.load_text()
chs=P.split_chapters(text)
# 句切分（保留回号）
sents=[]
for n,_,body in chs:
    for s in re.split(r'[。！？\n]',body):
        s=s.strip()
        if 8<=len(s)<=60: sents.append((n,s))
# 正例：按角色分层
byc={c:[] for c in STRONG}
for n,s in sents:
    g=hits(s,STRONG)
    if g:
        for c in g: byc[c].append((n,s,g))
gold_items=[];used=set()
# 多角色句优先
multi=[(n,s,g) for n,s in sents if len(hits(s,STRONG))>=2]
random.shuffle(multi)
for n,s,g in multi[:40]:
    if s not in used: gold_items.append({"ep":n,"text":s,"gold":sorted(g),"type":"multi"});used.add(s)
quota=160-len(gold_items)
order=sorted(byc,key=lambda c:-len(byc[c]))
i=0
while quota>0 and i<3:
    for c in order:
        if quota<=0:break
        random.shuffle(byc[c])
        for n,s,g in byc[c]:
            if s not in used:
                gold_items.append({"ep":n,"text":s,"gold":sorted(g),"type":"single"});used.add(s);quota-=1;break
    i+=1
# 负例：无强别名且无弱别名
NEG_KW=["山中无甲子","寒尽不知年"]
neg=[(n,s) for n,s in sents if not hits(s,STRONG) and not hits(s,WEAK)]
random.shuffle(neg)
neg_items=[]
for n,s in neg:
    if s not in used and not re.search(r'[道喝叫笑骂问道]：',s):
        neg_items.append({"ep":n,"text":s,"gold":[],"type":"neg"});used.add(s)
    if len(neg_items)>=40:break
GOLD=gold_items+neg_items
# ---- 评估 ----
tp=fp=fn=0;detail=[]
weak_miss=0
for it in GOLD:
    g=set(it["gold"]); p=set(P.recognize_chars(it["text"]))
    tp+=len(g&p);fp+=len(p-g);fn+=len(g-p)
    w=hits(it["text"],WEAK)
    if w and not (w&p): weak_miss+=1
    detail.append({**it,"got":sorted(p),"tp":sorted(g&p),"fp":sorted(p-g),"fn":sorted(g-p)})
P_=tp/max(1,tp+fp);R=tp/max(1,tp+fn);F=2*P_*R/max(1e-9,P_+R)
sent_acc=sum(1 for d in detail if not d["fp"] and not d["fn"])/len(GOLD)
neg_fp=sum(1 for d in detail if d["type"]=="neg" and d["got"])
char_rec={"precision":round(P_,4),"recall":round(R,4),"f1":round(F,4),
 "tp":tp,"fp":fp,"fn":fn,"n":len(GOLD),"pos":len(gold_items),"neg":len(neg_items),
 "sentence_exact_acc":round(sent_acc,4),"weak_alias_miss_sentences":weak_miss}
# 按角色召回
per={}
for c in STRONG:
    t=sum(1 for d in detail if c in d["gold"]); h=sum(1 for d in detail if c in d["got"] and c in d["gold"])
    if t: per[c]={"gold":t,"hit":h,"recall":round(h/t,2)}
# 对白归属
dlg=json.load(open(os.path.join(OUT,"_dialogue_extracted.json"),encoding="utf-8"))
known=set(P.CHAR_ALIAS)
mapped=[d for d in dlg if d["speaker"] in known]
spk_ok=sum(1 for d in mapped if d["speaker"] in (d.get("characters") or [d["speaker"]]))
dl={d["dialogue_id"] for d in json.load(open(os.path.join(ROOT,"library","dialogue","_index.json"),encoding="utf-8"))["entries"]}
sh_with_dlg=0;dlg_id_ok=0
for fnm in os.listdir(os.path.join(OUT,"episodes")):
    pass
dialogue={"total":len(dlg),"mapped":len(mapped),"map_rate":round(len(mapped)/max(1,len(dlg)),3),
 "speaker_in_shot_chars":round(spk_ok/max(1,len(mapped)),3),
 "library_entries":len(dl),"sample_lines":[d["line"][:40] for d in dlg[:3]]}
# 镜头 dialogue_id 是否都在库
miss=set()
for epd in sorted(os.listdir(os.path.join(OUT,"episodes"))):
    p=os.path.join(OUT,"episodes",epd,"episode.json")
    if os.path.exists(p):
        for sc in json.load(open(p,encoding="utf-8"))["scenes"]:
            for sh in sc["shots"]:
                if sh.get("dialogue_id") and sh["dialogue_id"] not in dl: miss.add(sh["dialogue_id"])
dialogue["shot_dialogue_id_missing"]=len(miss)
rep={"gold200_char_recognition":char_rec,"per_char_recall":per,"dialogue":dialogue,
     "detail":detail}
json.dump(rep,open(os.path.join(OUT,"_eval_gold200.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(json.dumps({k:v for k,v in rep.items() if k!="detail"},ensure_ascii=False,indent=1)[:2600])
print("\n样例FP/FN:",json.dumps([d for d in detail if (d['fp'] or d['fn'])][:8],ensure_ascii=False,indent=1)[:1500])
