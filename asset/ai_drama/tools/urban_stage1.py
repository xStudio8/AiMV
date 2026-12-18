# -*- coding: utf-8 -*-
"""阶段一·解析层 都市小说适配器（规则版）
用东野圭吾《白夜行》验证现代都市对白格式：章=集；sr101；style=city_realistic
与西游(古典)的关键差异：
  - 对白多不带“X道：”提示语（《白夜行》约6600个引号 vs 28个“道：”）
  - 无“第X回”，按“第X章”切分（白夜行13章），章内数字空行分节→做场切分
  - 说话人常需靠“后附提示语”(“……”XX说)或上下文承接
"""
import re,os,json,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import xiyou_stage1 as X  # 复用镜头聚合/角色识别框架

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC=os.path.join(ROOT,"..","novels","byx_utf8.txt")
OUT=os.path.join(ROOT,"series","sr101_baiyexing")
SERIES_ID="sr101"

CHAR_NAME={
 "ch_dousyuan":"笹垣润三","ch_liquan":"桐原亮司","ch_xuehui":"唐泽雪穗","ch_yuhiko":"园村友彦",
 "ch_naoko":"高宫典子","ch_hisako":"栗原典子","ch_kaoru":"筱冢香织","ch_ichizo":"西本诚",
 "ch_yasuko":"西本礼子","ch_riko":"唐泽礼子","ch_murayama":"村下","ch_kazunari":"筱冢一成",
 "ch_masao":"高宫诚","ch_naoki":"今枝直巳","ch_tomohiko":"友彦",
}
CHAR_ALIAS={
 "ch_dousyuan":["笹垣润三","笹垣","老笹"],
 "ch_liquan":["桐原亮司","桐原","亮司","小亮","亮","桐原康雄"],
 "ch_xuehui":["唐泽雪穗","西本雪穗","雪穗","雪"],
 "ch_yuhiko":["园村友彦","园村","友彦"],
 "ch_naoko":["高宫典子","典子"],
 "ch_hisako":["栗原典子","典子"],
 "ch_kaoru":["筱冢香织","香织"],
 "ch_ichizo":["西本诚","西本"],
 "ch_yasuko":["西本礼子","礼子"],
 "ch_riko":["唐泽礼子","唐泽"],
 "ch_kazunari":["筱冢一成","筱冢","一成"],
 "ch_masao":["高宫诚","高宫","诚"],
 "ch_naoki":["今枝直巳","今枝"],
}
# 弱别名(易误命中)不进主表：如“亮”“诚”“礼子”“典子”“雪”在评测中单列
MAIN_CAST=["ch_liquan","ch_xuehui","ch_dousyuan","ch_yuhiko","ch_naoki","ch_kazunari","ch_masao"]
SAY=["说","道","问","答","叫","喊","嘟囔","嘀咕","开口","继续","补充","解释","反问","强调","低声说","说道"]

_ALIAS=[]
for cid,al in CHAR_ALIAS.items():
    for a in al: _ALIAS.append((a,cid))
_ALIAS.sort(key=lambda x:-len(x[0]))
def recog(seg):
    out=[];used=[False]*len(seg)
    for a,cid in _ALIAS:
        st=0
        while True:
            i=seg.find(a,st)
            if i<0: break
            if not any(used[i:i+len(a)]):
                for k in range(i,i+len(a)): used[k]=True
                out.append(cid)
            st=i+len(a)
    return out

CH_RE=re.compile(r'^第[一二三四五六七八九十]+章')
DLG=re.compile(r'“([^”]*)”\s*([^。！？“”\n]{0,20})?(?=[\n。！？”])')
# 后附提示语：“……”笹垣说 / 桐原问
TAIL=re.compile(r'^\s*([\u4e00-\u9fa5]{2,4})('+'|'.join(SAY)+r')')
# 前置提示语：笹垣说：“……”
HEAD=re.compile(r'([\u4e00-\u9fa5]{2,4})('+'|'.join(SAY)+r')[：:]\s*$')

def split_chapters(text):
    lines=text.splitlines()
    idx=[i for i,l in enumerate(lines) if CH_RE.match(l.strip())]
    # 去掉导读区(第一章之前的===分隔)
    idx=[i for i in idx if i>(next((j for j,l in enumerate(lines) if l.startswith('=====')),0))]
    out=[]
    for k,i in enumerate(idx):
        j=idx[k+1] if k+1<len(idx) else len(lines)
        title=lines[i].strip()
        out.append((X.cn2int(title[1:-1]),title,"\n".join(lines[i+1:j])))
    best={}
    for no,t,b in out:
        if no not in best or len(b)>len(best[no][2]): best[no]=(no,t,b)
    return [best[k] for k in sorted(best)]

def split_scenes(body):
    """章内按空行分节，每节内按段落聚合为场"""
    paras=[p.strip('\u3000 \t') for p in body.splitlines() if p.strip('\u3000 \t')]
    scenes=[];cur=[]
    for p in paras:
        if re.fullmatch(r'\d+',p) and cur:   # 节号→切场
            if len(cur)>=1: scenes.append(cur);cur=[]
            continue
        cur.append(p)
        if len(cur)>=6: scenes.append(cur);cur=[]
    if cur: scenes.append(cur)
    return scenes

MIN_SHOT=50;MAX_SHOT=150
def scenes_to_shots(lines,ep_id,sc):
    text="".join(lines)
    spans=[]
    for m in DLG.finditer(text):
        quote=m.group(1); tail=m.group(2) or ""
        who=None;verb=None
        mm=TAIL.match(tail)
        if mm:
            who,verb=mm.group(1),mm.group(2)
        else:
            mh=HEAD.search(text[max(0,m.start()-12):m.start()])
            if mh: who,verb=mh.group(1),mh.group(2)
        spans.append([m.start(),m.end(),who,verb,quote])
    inq=False;cuts=set()
    for i,ch in enumerate(text):
        if ch=='“': inq=True
        elif ch=='”': inq=False
        elif ch in "。！？" and not inq: cuts.add(i+1)
    sents=[];st=0
    for i in range(len(text)):
        if i+1 in cuts: sents.append((st,i+1));st=i+1
    if st<len(text): sents.append((st,len(text)))
    units=[];i=0
    while i<len(sents):
        a,b=sents[i]
        d=next((s for s in spans if s[0]<b and a<s[1]),None)
        if d:
            s,e=d[0],d[1];j=i
            while j<len(sents) and sents[j][0]<e: e=max(e,sents[j][1]);j+=1
            units.append(("dlg",s,e,d));i=j
        else:
            units.append(("nar",a,b,None));i+=1
    shots=[];sh=0;buf=[];last=[None]
    def flush():
        nonlocal sh,buf
        if not buf: return
        seg="".join(text[a:b] for a,b in buf);buf=[]
        if not seg.strip(): return
        sh+=1
        shots.append({"shot_id":f"{ep_id}_sc{sc:02d}_sh{sh:02d}",
            "camera":{"type":"远景" if sh%5==0 else "全景","move":"slowpan"},
            "characters":recog(seg)[:4],"action_id":None,"dialogue_id":None,"_text":seg[:100]})
    for kind,a,b,d in units:
        if kind=="nar":
            buf.append((a,b))
            if len(text[buf[0][0]:b])>=MIN_SHOT or len(buf)>=3: flush()
        else:
            flush();sh+=1
            cid=(recog(d[2]) or [None])[0] if d[2] else None
            if cid: last[0]=cid
            else: cid=last[0]
            shots.append({"shot_id":f"{ep_id}_sc{sc:02d}_sh{sh:02d}",
                "camera":{"type":"中景","move":"static"},
                "characters":([cid] if cid else [])[:4],"action_id":None,
                "dialogue_id":f"dl_{ep_id}_{sh:02d}",
                "_dialogue":[{"speaker":cid or d[2] or "未知","speaker_raw":d[2],"verb":d[3],"line":d[4]}],
                "_text":text[d[0]:d[1]][:100]})
    flush()
    return shots

def build():
    text=open(SRC,encoding='utf-8').read()
    chs=split_chapters(text)
    os.makedirs(OUT,exist_ok=True);os.makedirs(os.path.join(OUT,"seasons","s01"),exist_ok=True)
    os.makedirs(os.path.join(OUT,"episodes"),exist_ok=True)
    # 角色库
    lib=os.path.join(ROOT,"library","characters")
    for i,cid in enumerate(MAIN_CAST):
        p=os.path.join(lib,f"{cid}.json")
        if not os.path.exists(p):
            json.dump({"char_id":cid,"name":CHAR_NAME[cid],"appearance_seed":300+i,
                       "aliases":CHAR_ALIAS.get(cid,[]),"source":"白夜行"},open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    eps=[];prev=None;tot=0;td=0;recs=[];allc=set()
    for no,title,body in chs:
        eid=f"{SERIES_ID}_ep{no:02d}";scenes=[];ec=set();dn=0
        for sci,sl in enumerate(split_scenes(body),1):
            shs=scenes_to_shots(sl,eid,sci);clean=[]
            for s in shs:
                for c in s["characters"]: ec.add(c);allc.add(c)
                for d in s.get("_dialogue",[]) or []:
                    dn+=1;d.update(ep=no,shot_id=s["shot_id"]);recs.append(d)
                clean.append({k:s[k] for k in ("shot_id","camera","characters","action_id","dialogue_id")
                              if k in s}|{k:s[k] for k in ("_text","_dialogue") if s.get(k)})
            if clean: scenes.append({"scene_id":f"{eid}_sc{sci:02d}","location":"未明确","shots":clean})
        ep={"series_id":SERIES_ID,"ep":no,"episode_id":eid,"title":title,"duration_sec":None,"fps":24,
            "continuity_from":prev,"continuity_state":{"inherited":{},"outgoing":{}},
            "cast_in_episode":[{"char_id":c,"variant":"base"} for c in (sorted(ec) or MAIN_CAST[:1])],
            "scenes":scenes,"status":"parsed",
            "_stats":{"scene_count":len(scenes),"shot_count":sum(len(s['shots']) for s in scenes),
                      "char_count":len(ec),"dialogue_count":dn}}
        os.makedirs(os.path.join(OUT,"episodes",f"ep{no:02d}"),exist_ok=True)
        json.dump(ep,open(os.path.join(OUT,"episodes",f"ep{no:02d}","episode.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        eps.append({"ep":no,"episode_id":eid,"title":title,"path":f"episodes/ep{no:02d}/episode.json","status":"parsed"})
        tot+=ep["_stats"]["shot_count"];td+=dn;prev=eid
    json.dump({"series_id":SERIES_ID,"title":"白夜行","genre":"都市悬疑",
               "source":"东野圭吾《白夜行》中文译本 13章","cast":MAIN_CAST,
               "style_profile":"city_realistic","episodes":eps,
               "seasons":[{"season_id":f"{SERIES_ID}_s01","season_no":1,"episode_range":[1,len(eps)],
                           "path":"seasons/s01/season.json"}]},
              open(os.path.join(OUT,"series.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump({"season_id":f"{SERIES_ID}_s01","season_no":1,"series_id":SERIES_ID,
               "episode_range":[1,len(eps)],"episodes":eps,
               "season_continuity":{"opening_state":{},"closing_state":{}}},
              open(os.path.join(OUT,"seasons","s01","season.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump(recs,open(os.path.join(OUT,"_dialogue_extracted.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    return {"chapters":len(chs),"episodes":len(eps),"total_shots":tot,"total_dialogue":td,
            "chars_identified":sorted(allc)}

if __name__=="__main__":
    print(json.dumps(build(),ensure_ascii=False))
