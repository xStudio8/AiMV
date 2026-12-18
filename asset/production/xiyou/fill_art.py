# -*- coding: utf-8 -*-
import json
P="/data/workspace/xiyou/art/art.json"
d=json.load(open(P,encoding="utf-8"))
SC={
"花果山水帘洞":("仙石福地，瀑布遮蔽的洞天，猴群聚居","铁板桥","瀑布水帘","仙石","石锅石灶石床","青石润水，洞内幽蓝，洞口逆光水雾","白天：水帘透光斑驳；黄昏：金光穿瀑；夜：月光冷蓝"),
"灵台方寸山":("隐世仙山，斜月三星洞所在","三星洞门","古松","云梯石径","山雾","晨雾柔光青灰；日间：松影斑驳","炼丹炉","松涛雾气"),
"东海龙宫":("水晶宫，海底龙王殿","定海神铁","珊瑚灯柱","水晶穹顶","蚌珠地面","幽蓝水体光，金光反射","日：水光粼粼；警：红光涌动","气泡水流"),
"天庭凌霄殿":("天界朝会大殿，金阶玉陛","凌霄殿匾","蟠龙金柱","玉阶","仙班仪仗","顶光金辉，无影化神圣感","朝会：明亮金白；战备：乌云压顶冷光","祥云缭绕"),
"五行山":("如来化成的五指山镇压悟空处","五指山形","贴满的六字帖","山前荒草","远天一线","烈日酷光→雪寒冷光","夏：烈日；冬：雪覆；赎：春草","风雪尘土"),
"长安城":("大唐都城，取经出发与归来之地","朱雀大街","城楼","水陆道场幡旗","青瓦屋舍","暖黄日景，宫灯夜景","日：暖；夜：灯火；出发：清晨薄雾","人流车马"),
"西行山路":("荒山野岭的取经道路，八十一难的串联空间","崎岖山道","枯松怪石","涧水断崖","远山云层","高反差日光，险境低角度仰光","晴：硬光；雨：灰暗；黄昏：暖红","风沙云雾雨雪"),
"高老庄":("北方村舍庄院，猪八戒入赘处","庄院门楼","仓房","后院柴房","磨盘水井","暖黄灶光与院落日光","日：暖；夜：灯笼；乱：乌云","炊烟鸡犬"),
"火焰山":("八百里火焰，寸草不生","赤色山岩","冲天火墙","焦土裂纹","远处绿洲反差","火光自下而上橙红，烟尘遮日","火烈：橙红；扇后：青灰转晴","热浪烟灰"),
"盘丝洞":("蛛妖洞府，盘丝古洞","蛛网密布","濯垢泉","石室","茧丝吊桥","冷绿幽光，丝上高光","日：幽暗；战：火光染红","湿气丝雾"),
"狮驼岭":("妖国大岭，狮象大鹏三魔盘踞","骷髅岭路","妖洞城关","铁门","积尸荒坡","低饱和死灰，血红点缀","阴：惨白；战：火光","妖风黑雾"),
"灵山雷音寺":("西方极乐世界，取经终点","大雷音寺牌楼","金顶大殿","翡翠阶","七宝池莲台","无影柔金圣光，彩虹祥云","圣：金白；传经：霞光万道","香雾花瓣"),
}
PR={
"如意金箍棒":("悟空标志兵器，两头金箍乌铁中段，可大可小","手持级","两头金箍","乌铁身","龙纹","常态金光；变大：贯天；变小：绣花针","东海龙宫","孙悟空"),
"紧箍儿":("观音授唐僧的禁箍，咒起收紧","手持级","金环","无接口","环上云纹","松：贴合；咒：勒入肉中","五行山","唐僧,孙悟空"),
"九环锡杖":("唐僧法器，锡环九枚","手持级","九枚锡环","杖首佛像","木柄","行：环响；静：垂光","长安城","唐僧"),
"锦襕袈裟":("佛赐宝衣，引妖觊觎","人穿级","金线枝叶纹","冰蚕丝质感","偏衫形制","展：金光；穿：随行动褶皱","观音院","唐僧"),
"九齿钉耙":("八戒兵器，太上老君所炼","手持级","九齿","鎏金耙头","木柄","日：金光；筑地：火星","高老庄","猪八戒"),
"芭蕉扇":("铁扇公主宝物，一扇熄火","手持级","芭蕉叶形","青红两面","长柄","小：清风；大：霞光万道","翠云山芭蕉洞","铁扇公主"),
"紫金红葫芦":("金角银角法宝，应声装入","手持级","红葫芦","紫金口","金标签","开：金光；装人：吸力雾","平顶山莲花洞","金角银角"),
"照妖鉴":("辨识妖邪的宝镜（整合照妖镜类道具）","手持级","铜镜面","云纹背","镜架","照妖：现原形光","天庭","太白金星"),
}
for s in d["scenes"]:
    v=SC.get(s["name"])
    if v:
        s["summary"]=v[0]; s["anchors"]=[{"name":n,"desc":n} for n in v[1:5]]
        s["lighting"]=[{"state":a,"desc":b} for a,b in [x.split("：",1) for x in [v[5]]]] if False else [{"name":"主光","desc":v[5]},{"name":"变体","desc":v[6]}]
        en=s["name"]
        s["image"]={"prompt":f"Journey to the West location {en}, cinematic realism, empty scene no people no hands, {v[0]}, {v[5]}, Chinese mythology production design, highly detailed, 8k",
                    "negativePrompt":"people, hands, characters, cartoon, text, watermark, low detail",
                    "sheet":f"images/scene-{s['id'].lower()}-sheet.png","tags":["mythology","scene","empty"]}
        s.setdefault("reusePlan",None)
for p in d["props"]:
    v=PR.get(p["name"])
    if v:
        p["summary"]=v[0]; p["scale"]=v[1]
        p["anchors"]=[{"name":n,"desc":n} for n in v[2:5]]
        p["states"]=[{"name":"常态","desc":v[5]}]
        p["relatedScenes"]=[v[6]]; p["carriedBy"]=v[7].split(",")
        en={"如意金箍棒":"Ruyi Jingu Bang golden staff","紧箍儿":"golden circlet headband","九环锡杖":"nine-ring monk tin staff","锦襕袈裟":"brocade kasaya robe","九齿钉耙":"nine-tooth rake","芭蕉扇":"banana leaf fan","紫金红葫芦":"purple-gold red gourd","照妖鉴":"demon-revealing bronze mirror"}[p["name"]]
        p["image"]={"prompt":f"{en}, {v[1]} scale, pure white background, single prop centered, no people no hands, cinematic realistic texture, {v[5]}",
                    "negativePrompt":"people, hands, background clutter, cartoon, text, watermark",
                    "sheet":f"images/prop-{p['id'].lower()}-sheet.png","tags":["mythology","prop","white-background"]}
json.dump(d,open(P,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
print("art filled")
