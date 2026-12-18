# -*- coding: utf-8 -*-
"""对 cast.json 做喂模型字段的英文化清洗（不动 fill_chars.py）。"""
import json
P = "/data/workspace/xiyou/characters/cast.json"
d = json.load(open(P, encoding="utf-8"))

d["summary"] = ("石猴出世称王，学艺得金箍棒，大闹天宫被压五行山；观音点化，唐僧西行收悟空、八戒、沙僧与白龙马。"
                "师徒历经八十一难，降妖伏魔、屡遭误解而终不改变志，真假美猴王后心性归一，抵灵山取得真经，五圣成真。")

TAGMAP = {
    "神话": "mythology", "主角": "lead", "配角": "supporting", "动作": "action",
    "猴王": "monkey-king", "僧人": "monk", "慈悲": "compassionate", "喜剧": "comedy",
    "妖": "demon", "忠厚": "loyal", "菩萨": "bodhisattva", "佛": "buddha", "至高": "supreme",
}
# promptLocal 去人名（含人名的开头整段替换为不含人名的描述）
LOC = {
    "孙悟空": "毛脸雷公嘴，火眼金睛，紫金冠黄金甲虎皮裙，持金箍棒，云雾天界背景，电影写实",
    "唐僧": "面如满月，锦襕袈裟毗卢帽，持九环锡杖，慈悲庄严，西行山路，电影写实",
    "猪八戒": "长嘴大耳猪首人身，黑毛胖肚，僧衣，持九齿钉耙，憨态，村舍暖光，电影写实",
    "沙僧": "红发晦气脸，颈挂九骷髅，虎皮裙，持降妖宝杖，肩挑行李，沉稳，河畔雾光，电影写实",
    "观音菩萨": "慈悲庄严法相，白衣飘飘，持净瓶杨柳，踏祥云莲台，白毫金光，电影写实",
    "如来佛祖": "丈六金身，螺发，端坐莲台，身后圆光，灵山金殿，神圣庄严，电影写实",
}
VOICE = {
    "孙悟空": "bright youthful clear male voice, fast pace, nimble and cheeky, shrill when angry",
    "唐僧": "warm mellow young male voice, slow steady, compassionate and firm, refined mandarin",
    "猪八戒": "simple nasal mid-low male voice, lazy folksy tone, mumbling complaints",
    "沙僧": "deep thick male voice, slow steady, plain and terse",
    "观音菩萨": "ethereal clear neutral voice, calm and slow, compassionate with hidden authority",
    "如来佛祖": "deep resonant reverberant Buddha voice, very slow, immovable and majestic",
}
for c in d["characters"]:
    n = c.get("name")
    img = c.get("image", {})
    if n in LOC:
        img["promptLocal"] = LOC[n]
    img["tags"] = [TAGMAP.get(t, t) for t in img.get("tags", [])]
    tags = img["tags"]
    if n in ("孙悟空",):
        tags[:] = ["mythology", "lead", "action", "monkey-king"]
    elif n == "唐僧":
        tags[:] = ["mythology", "lead", "monk", "compassionate"]
    v = c.get("voice", {})
    if n in VOICE:
        v["prompt"] = VOICE[n]
    # voice.prompt 里残留中文 -> 用 timbre 的英文兜底（配角已英文，主角上面覆盖）
    for k in ("prompt",):
        if isinstance(v.get(k), str) and any('\u4e00' <= ch <= '\u9fff' for ch in v[k]):
            v[k] = v.get("timbre", "neutral expressive voice")
    # prompt(英文生图) 不能含中日韩：主角已是英文
json.dump(d, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("cleaned", len(d["characters"]), "chars; summary set")
