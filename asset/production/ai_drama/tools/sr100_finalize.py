# -*- coding: utf-8 -*-
"""sr100 资产落地后处理：
1) 回写每个镜头的 action_id(对动作库的有效引用，可多镜头复用)
2) 建对白库 library/dialogue + 动作库 library/actions
3) 合并角色索引(修复覆盖bug)
4) 把 sr100 纳入 workspace.series_index，使其真正进入校验
幂等：可重复运行。
"""
import os,json,glob,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import asset_library as A
ROOT=A.ROOT
SD=os.path.join(ROOT,"series","sr100_xiyouji")

def main():
    eps=sorted(glob.glob(os.path.join(SD,"episodes","ep*","episode.json")))
    # 1) 回写 action_id
    touched=0
    for epf in eps:
        ep=json.load(open(epf,encoding="utf-8"))
        for sc in ep.get("scenes",[]):
            for sh in sc.get("shots",[]):
                txt=sh.get("_text","") or "".join(d.get("line","") for d in (sh.get("_dialogue") or []))
                sh["action_id"]=A.classify_action(txt)
                touched+=1
        json.dump(ep,open(epf,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    # 2) 建库
    ndl=A.build_dialogue_library(SD,eps)
    used=A.build_action_library(SD,eps)
    # 3) 合并角色索引
    nm=A.merge_character_index()
    # 4) 纳入 workspace
    wp=os.path.join(ROOT,"workspace.json")
    ws=json.load(open(wp,encoding="utf-8"))
    ids={s["series_id"] for s in ws["series_index"]}
    if "sr100" not in ids:
        ws["series_index"].append({"series_id":"sr100","path":"series/sr100_xiyouji/series.json",
            "style_profile":"xianxia_anime","genre":"仙侠神魔","status":"parsed"})
        json.dump(ws,open(wp,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
        added=True
    else:
        added=False
    # 汇总动作引用分布
    dist={}
    for aid,shots in used.items(): dist[aid]=len(shots)
    print(f"回写action_id镜头数:{touched}")
    print(f"对白资产:{ndl}条  动作类型:{len(used)}种  角色索引合并:{nm}个")
    print(f"动作引用分布:{dist}")
    print(f"sr100纳入workspace:{'已新增' if added else '已在'}")
    # style_profile sp_xiayao 是否存在
    print("sp_xiayao在style_profiles:", "sp_xiayao" in ws.get("style_profiles",{}))

if __name__=="__main__":
    main()
