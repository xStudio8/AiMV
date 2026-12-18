# -*- coding: utf-8 -*-
"""阶段一·解析层 基线解析器 v2（规则版，不依赖LLM）
用《西游记》全文验证：小说全文 -> 两阶段契约(series/season/episode)
v2 相对 v1 修复：
  1. 源文本缺第2-13回 -> 使用 xiyouji_full.txt(100回合并版)，引号『』归一为“”
  2. 对白被按句切断导致丢失(7666->6) -> 先在整段场景文本上抽对白span，再映射回镜头
  3. 过切分(3万+镜头) -> 引号内标点不切句、叙述按60~140字聚合并优先句边界
映射口径：一回=一集；sr100；style=sp_xiayao；status=parsed
"""
import re,os,json,hashlib,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from xiyou_lexicon import CHAR_ALIAS,CHAR_NAME,MAIN_CAST,SAY_VERBS,PLACE_KW

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_CANDIDATES=[os.path.join(ROOT,"..","xiyouji_full.txt"),os.path.join(ROOT,"..","xiyouji.txt"),
                os.path.join(ROOT,"xiyouji_full.txt"),os.path.join(ROOT,"xiyouji.txt")]
OUT=os.path.join(ROOT,"series","sr100_xiyouji")
LIB=os.path.join(ROOT,"library","characters")
CN="零一二三四五六七八九十百两"
HUI_RE=re.compile(r'^第['+CN+r']+回')

def load_text():
    for f in SRC_CANDIDATES:
        p=os.path.join(ROOT,f)
        if os.path.exists(p):
            t=open(p,'rb').read().decode('utf-8',errors='replace')
            if f=="xiyouji_full.txt":
                t=t.replace('『','“').replace('』','”')
                t=re.sub(r'^#.*$','',t,flags=re.M)  # 去掉md标题行
            return t
    raise SystemExit("无源文本")

def cn2int(s):
    if "百" in s:
        a,_,b=s.partition("百")
        return (CND.get(a,1) if a else 1)*100+(cn2int(b) if b else 0)
    if s in TWO: return TWO[s]
    if s=="十": return 10
    if s.startswith("十"): return 10+CND[s[1]]
    if s.endswith("十"): return CND[s[0]]*10
    if "十" in s:
        a,b=s.split("十"); return CND[a]*10+CND[b]
    return CND.get(s,0)
CND={c:i for i,c in enumerate(CN) if c}
TWO={f"十{i}":10+i for i in range(1,10)}
TWO.update({"二十":20,"三十":30,"四十":40,"五十":50,"六十":60,"七十":70,"八十":80,"九十":90})

def split_chapters(text):
    lines=text.splitlines()
    idxs=[i for i,l in enumerate(lines) if HUI_RE.match(l.strip())]
    chs=[]
    for k,i in enumerate(idxs):
        j=idxs[k+1] if k+1<len(idxs) else len(lines)
        title_line=lines[i].strip()
        body="\n".join(lines[i+1:j])
        no=cn2int(title_line[1:-1])  # 第X回
        # 标题副题：合并版主文本中标题在下一行
        sub=body.strip().splitlines()[0].strip() if body.strip() else ""
        sub=sub if (len(sub)<=30 and "。" not in sub) else ""
        chs.append((no,(title_line+" "+sub).strip(),body))
    # 同一回号出现多次(合并残留)时保留最长
    best={}
    for no,title,body in chs:
        if no not in best or len(body)>len(best[no][2]): best[no]=(no,title,body)
    return [best[k] for k in sorted(best)]

# ---------- 角色识别 ----------
_ALIAS=[]
for cid,al in CHAR_ALIAS.items():
    for a in al: _ALIAS.append((a,cid))
_ALIAS.sort(key=lambda x:-len(x[0]))
def recognize_chars(seg):
    out=[];consumed=[False]*len(seg)
    for a,cid in _ALIAS:
        st=0
        while True:
            i=seg.find(a,st)
            if i<0: break
            if not any(consumed[i:i+len(a)]):
                for k in range(i,i+len(a)): consumed[k]=True
                if cid not in out: out.append(cid)
            st=i+len(a)
    return out

# ---------- 对白：先在整段场景文本上抽span ----------
VERB_RE="|".join(SAY_VERBS)
DLG_RE=re.compile(r'([^\s，。！？、“”]{1,10}?)('+VERB_RE+r')[：:，,]?\s*[“]([^”]{2,200})[”]')
def extract_dialogue_spans(text):
    """返回[(start,end,who,verb,quote)]，who为空则表示叙述未点名(承接上文说话人)"""
    out=[]
    for m in DLG_RE.finditer(text):
        who=m.group(1); verb=m.group(2); quote=m.group(3)
        if who and not recognize_chars(who) and len(who)<=3 and verb in ("笑道","道","叫道"):
            who=who  # 保留原文称呼，评测时统计未登录说话人
        out.append((m.start(),m.end(),who,verb,quote))
    return out

# ---------- 场景/镜头 ----------
def split_scenes(body,max_lines=6):
    paras=[p.strip() for p in body.splitlines() if p.strip()]
    scenes=[];cur=[]
    for p in paras:
        cur.append(p)
        if len(cur)>=3 and (any(k in p for k in PLACE_KW) and len("".join(cur))>120) or len(cur)>=max_lines:
            scenes.append(cur);cur=[]
    if cur: scenes.append(cur)
    return scenes

SENT_END="。！？"
ACT_KW=["打","战","斗","杀","挥","劈","踢","棍","棒","驾云","腾云","举"]
MIN_SHOT=55;MAX_SHOT=140

def scenes_to_shots(scene_lines,ep_id,sc_idx):
    text="".join(scene_lines)
    spans=extract_dialogue_spans(text)
    # 切分点：不在引号内部的句末标点后
    in_q=False;cuts=set()
    for i,ch in enumerate(text):
        if ch=='“': in_q=True
        elif ch=='”': in_q=False
        elif ch in SENT_END and not in_q:
            cuts.add(i+1)
    sents=[];st=0
    for i in range(len(text)):
        if i+1 in cuts:
            sents.append((st,i+1));st=i+1
    if st<len(text): sents.append((st,len(text)))
    # 每句归属：若与对白span重叠则并入该对白(对白单独成镜)；否则叙述
    def overlap_dlg(a,b):
        for s,e,*_ in spans:
            if a<e and b>s: return (s,e)
        return None
    units=[]  # (kind, start, end, span)
    i=0
    while i<len(sents):
        a,b=sents[i]
        d=overlap_dlg(a,b)
        if d:
            # 把同一条对白的连续句子合并
            s,e=d; j=i
            while j<len(sents) and sents[j][0]<e:
                e=max(e,sents[j][1]); j+=1
            # 对白前的引导句(如“三藏道：”所在句前半)自然包含在s..e
            units.append(("dlg",s,e,next(x for x in spans if x[0]==d[0]))); i=j
        else:
            units.append(("nar",a,b,None)); i+=1
    # 叙述单元聚合成镜头
    shots=[];sh_i=0;buf=[]
    def flush_narr():
        nonlocal sh_i,buf
        if not buf: return
        seg="".join(text[a:b] for a,b in buf); buf=[]
        if not seg.strip(): return
        sh_i+=1
        chars=recognize_chars(seg)
        ctype,move=(("远景","tracking") if any(k in seg for k in ACT_KW) else ("全景","slowpan"))
        shots.append({"shot_id":f"{ep_id}_sc{sc_idx:02d}_sh{sh_i:02d}",
            "camera":{"type":ctype,"move":move},"characters":chars[:4],
            "action_id":None,"dialogue_id":None,"_text":seg[:100]})
    last_speaker=[None]
    for kind,a,b,sp in units:
        if kind=="nar":
            buf.append((a,b))
            if len(text[buf[0][0]:b])>=MIN_SHOT or len(buf)>=3: flush_narr()
        else:
            flush_narr()
            s,e=sp[:2]
            who,verb,quote=sp[2],sp[3],sp[4]
            sh_i+=1
            cid=(recognize_chars(who) or [None])[0] if who else None
            if cid: last_speaker[0]=cid
            else: cid=last_speaker[0]
            shots.append({"shot_id":f"{ep_id}_sc{sc_idx:sc_idx and 2d or 0:02d}_sh{sh_i:02d}".replace("sc0","sc") if False else f"{ep_id}_sc{sc_idx:02d}_sh{sh_i:02d}",
                "camera":{"type":"中景","move":"static"},
                "characters":([cid] if cid else [])[:4],"action_id":None,
                "dialogue_id":f"dl_{ep_id}_{sh_i:02d}",
                "_dialogue":[{"speaker":cid or (who or "未知"),"speaker_raw":who,"verb":verb,"line":quote}],
                "_text":text[s:e][:100]})
            if len(text[s:e])>MAX_SHOT+60: 
                pass
    flush_narr()
    return shots

# ---------- 构建契约 ----------
def build_contract(src=None):
    global SRC_CANDIDATES
    if src: SRC_CANDIDATES=[src]
    text=load_text()
    chapters=split_chapters(text)
    os.makedirs(OUT,exist_ok=True)
    os.makedirs(os.path.join(OUT,"seasons","s01"),exist_ok=True)
    write_character_library(chapters)
    eps=[];total_shots=0;total_dlg=0;all_chars=set();prev=None
    dlg_records=[]
    for no,title,body in chapters:
        ep_id=f"sr100_ep{no:02d}"
        scenes=[];ep_chars=set();dlg_n=0
        for sci,sl in enumerate(split_scenes(body),1):
            shs=scenes_to_shots(sl,ep_id,sci)
            clean=[]
            for sh in shs:
                for c in sh["characters"]: ep_chars.add(c);all_chars.add(c)
                for d in sh.get("_dialogue",[]) or []:
                    dlg_n+=1;d["ep"]=no;d["shot_id"]=sh["shot_id"];dlg_records.append(d)
                c={k:sh[k] for k in ("shot_id","camera","characters","action_id","dialogue_id")}
                # 保留下划线元数据(供资产库落地/评测消费；下划线字段不进hash不影响渲染)
                if sh.get("_text"): c["_text"]=sh["_text"]
                if sh.get("_dialogue"): c["_dialogue"]=sh["_dialogue"]
                clean.append(c)
            if clean: scenes.append({"scene_id":f"{ep_id}_sc{sci:02d}","location":guess_location(sl),"shots":clean})
        ep={"series_id":"sr100","ep":no,"episode_id":ep_id,"title":title or f"第{no}回",
            "duration_sec":None,"fps":24,"continuity_from":prev,
            "continuity_state":{"inherited":{},"outgoing":{}},
            "cast_in_episode":[{"char_id":c,"variant":"base"} for c in (sorted(ep_chars) or ["ch_wukong"])],
            "scenes":scenes,"status":"parsed",
            "_stats":{"scene_count":len(scenes),"shot_count":sum(len(s['shots']) for s in scenes),
                      "char_count":len(ep_chars),"dialogue_count":dlg_n}}
        os.makedirs(os.path.join(OUT,f"ep{no:02d}"),exist_ok=True) if False else None
        os.makedirs(os.path.join(OUT,"episodes",f"ep{no:02d}"),exist_ok=True)
        json.dump(ep,open(os.path.join(OUT,"episodes",f"ep{no:02d}","episode.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        eps.append({"ep":no,"episode_id":ep_id,"title":title or f"第{no}回","path":f"episodes/ep{no:02d}/episode.json","status":"parsed"})
        total_shots+=ep["_stats"]["shot_count"];total_dlg+=dlg_n;prev=ep_id
    json.dump({"series_id":"sr100","title":"西游记","genre":"仙侠神魔",
               "source":"吴承恩《西游记》100回(主文本+补齐2-13回)","cast":MAIN_CAST,
               "style_profile":"sp_xiayao","episodes":eps},
              open(os.path.join(OUT,"series.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump(dlg_records,open(os.path.join(OUT,"_dialogue_extracted.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    return {"chapters":len(chapters),"episodes":len(eps),"total_shots":total_shots,
            "total_dialogue":total_dlg,"chars_identified":sorted(all_chars)}

def guess_location(slines):
    text="".join(slines);best="";bc=0
    for k in PLACE_KW:
        for m in re.finditer(r'([^\s，。！？、]{1,6}'+k+r')',text):
            w=m.group(1);c=text.count(w)
            if c>bc: bc=c;best=w
    return best or "未明确"

def write_character_library(chapters):
    os.makedirs(LIB,exist_ok=True)
    seed={"ch_tangmonk":101,"ch_wukong":102,"ch_bajie":103,"ch_shaseng":104,"ch_longma":105}
    for cid in MAIN_CAST:
        json.dump({"char_id":cid,"name":CHAR_NAME.get(cid,cid),"role":"main",
                   "appearance_seed":seed.get(cid,200),"aliases":CHAR_ALIAS.get(cid,[]),
                   "note":"阶段一基线：外观描述待人工/多模态补全，seed锁定一致性"},
                  open(os.path.join(LIB,f"{cid}.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    for cid in CHAR_ALIAS:
        if cid in MAIN_CAST: continue
        p=f"{LIB}/{cid}.json"
        if not os.path.exists(p):
            json.dump({"char_id":cid,"name":CHAR_NAME.get(cid,cid),"role":"supporting",
                       "appearance_seed":abs(hash(cid))%100000,"aliases":CHAR_ALIAS.get(cid,[]),
                       "note":"阶段一基线：妖怪/配角，按需出现"},
                      open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    # 合并写：保留5部剧既有角色，避免覆盖(曾把ch_xuehu等冲掉致37错)
    p=os.path.join(LIB,"_index.json"); old={}
    if os.path.exists(p):
        try: old={e["char_id"]:e for e in json.load(open(p,encoding="utf-8"))["entries"]}
        except Exception: old={}
    merged=dict(old)
    for c in CHAR_ALIAS:
        merged[c]={"char_id":c,"master":f"{c}.json","name":CHAR_NAME.get(c,c)}
    json.dump({"entries":[merged[k] for k in sorted(merged)]},
              open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)

if __name__=="__main__":
    s=build_contract()
    for k,v in s.items():
        print(f"  {k}: {len(v) if k=='chars_identified' else v}")
