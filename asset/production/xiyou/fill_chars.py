# -*- coding: utf-8 -*-
"""填充 novel-characters seed 骨架：画像 persona + 形象提示词 image + 音色 voice。"""
import json

SEED = "/data/workspace/xiyou/characters/seed.json"
OUT = "/data/workspace/xiyou/characters/cast.json"

EN = {"孙悟空":"Sun Wukong","唐僧":"Tang Sanzang","猪八戒":"Zhu Bajie","沙僧":"Sha Wujing","白龙马":"White Dragon Horse","观音菩萨":"Guanyin Bodhisattva","观音":"Guanyin","如来佛祖":"Buddha Tathagata","如来":"Buddha","玉皇大帝":"Jade Emperor","太白金星":"Tai Bai Jinxing","菩提祖师":"Bodhi Patriarch","牛魔王":"Bull Demon King","铁扇公主":"Princess Iron Fan","红孩儿":"Red Boy","白骨精":"White Bone Demoness","黄风怪":"Yellow Wind Demon","金角银角":"Golden and Silver Horned Demons","车迟三妖":"Three Animal Demons","女儿国国王":"Queen of Womens Kingdom","蝎子精":"Scorpion Spirit","六耳猕猴":"Six-Eared Macaque","二郎神":"Erlang Shen","太上老君":"Taishang Laojun","镇元子":"Zhenyuanzi","玉兔精":"Jade Rabbit Spirit"}
VOICE_EN = {"白龙马":"gentle low whinny, no human speech","玉皇大帝":"solemn authoritative middle-aged male, slow","太白金星":"old mellow crafty male, moderate","菩提祖师":"deep resonant ancient sage voice, slow","牛魔王":"rough booming brute male bass","铁扇公主":"cool restrained angry female, mid-low","红孩儿":"childish yet arrogant treble, energetic","白骨精":"soft then shrill eerie female","黄风怪":"hoarse sandy rumbling monster voice","金角银角":"one coarse one thin dual demon voices","车迟三妖":"shrill theatrical sly voices","女儿国国王":"soft tender affectionate female, mid","蝎子精":"seductive venomous female, mid-low","六耳猕猴":"bright youthful male nearly identical to Sun Wukong","二郎神":"cool aloof proud young male, mid","太上老君":"ancient calm Daoist voice, slow","镇元子":"steady lofty immortal elder voice, slow","玉兔精":"sweet coy sly young female, mid-high"}

# 精写卡：核心角色
DETAIL = {
    "C01": {  # 孙悟空
        "aliases": ["齐天大圣", "美猴王", "孙行者", "斗战胜佛"],
        "oneLiner": "无法无天的石猴，被取经之局收编，在八十一难里把桀骜磨成担当",
        "persona": {"gender": "男", "ageRange": "青年（外貌）", "identity": "花果山仙石所化，取经大弟子",
                     "appearance": "毛脸雷公嘴，金睛火眼，身高不满四尺，身穿锁子黄金甲、头戴凤翅紫金冠、虎皮裙，手持如意金箍棒",
                     "personality": ["机敏", "桀骜", "重情义", "好胜", "不服管"], "temperament": "急躁灵动，遇强则强",
                     "motivation": "护送唐僧取经、求脱生死束缚，最终证道成佛",
                     "relationships": [["唐僧", "师父，受紧箍约束"], ["猪八戒", "师弟，常斗嘴互补"], ["观音", "护法恩主"]],
                     "evidence": ["大闹天宫", "三打白骨精", "真假美猴王"]},
        "image": {"prompt": "Chinese mythical hero Sun Wukong the Monkey King, full body heroic low-angle, Monkey King with golden fiery eyes (huoyan jinjing), peach-shaped face with red-gold fur, wearing phoenix-feather purple-gold cap, golden chainmail armor and tiger-skin kilt, holding glowing golden Ruyi Jingu Bang staff, Hair on fur ruffled by wind, misty celestial cloud background, epic cinematic realism, Chinese mythology × dark fantasy, dramatic rim light, highly detailed fur and armor texture, 8k",
                   "promptLocal": "孙悟空，毛脸雷公嘴，火眼金睛，紫金冠黄金甲虎皮裙，持金箍棒，云雾天界背景，电影写实",
                   "negativePrompt": "cartoon, chibi, western monkey, extra limbs, human face without fur, low detail, watermark",
                   "tags": ["神话", "主角", "动作", "猴王"]},
        "sheet": "images/孙悟空-sheet.png",
        "voice": {"timbre": "清亮带颗粒感的少年音，尾音上扬", "pitch": "偏高", "pace": "快，急时连珠", "accent": "略带猴王顽劣腔",
                   "emotion": "机灵跳脱，急怒时高亢，动情时收敛", "prompt": "少年感清亮男声，语速快，机灵跳脱，急时高亢带顽劣腔", "referenceHint": "孙悟空 配音 少年音"},
    },
    "C02": {  # 唐僧
        "aliases": ["玄奘", "唐三藏", "金蝉子转世", "江流儿"],
        "oneLiner": "肉眼凡胎的取经人，信念不损，屡遭磨难而不改西行志",
        "persona": {"gender": "男", "ageRange": "壮年", "identity": "金蝉子转世，大唐御弟，取经人",
                     "appearance": "面如满月，眉清目秀，身披锦襕袈裟，头戴毗卢帽，手持九环锡杖，端庄慈悲",
                     "personality": ["慈悲", "坚毅", "迂执", "肉眼凡胎"], "temperament": "温和坚定，遇险不乱",
                     "motivation": "求取真经、普度众生", "relationships": [["孙悟空", "大徒弟，既倚重又常误解"], ["观音", "点化引路人"]],
                     "evidence": ["奉旨西行", "误逐悟空", "女儿国拒婚"]},
        "image": {"prompt": "Tang Sanzang the Buddhist monk Xuanzang, medium shot, serene handsome face like full moon, wearing ornate brocade kasaya robe with golden embroidery and Vairocana hat, holding nine-ring tin staff, compassionate calm expression, soft temple light, pilgrimage mountain path background, cinematic realism, East-Asian Buddhist aesthetic, detailed fabric, 8k",
                   "promptLocal": "唐僧玄奘，面如满月，锦襕袈裟毗卢帽，持九环锡杖，慈悲庄严，西行山路，电影写实",
                   "negativePrompt": "monkey, warrior armor, angry, cartoon, low detail, watermark",
                   "tags": ["神话", "主角", "僧人", "慈悲"]},
        "voice": {"timbre": "温润醇厚的青年男声", "pitch": "中", "pace": "舒缓沉稳", "accent": "文雅官话",
                   "emotion": "慈悲平和，坚定处字字清晰", "prompt": "温润醇厚男声，舒缓沉稳，慈悲而坚定，文雅官话", "referenceHint": "唐僧 配音 温润"},
    },
    "C03": {  # 猪八戒
        "aliases": ["猪悟能", "天蓬元帅", "呆子"],
        "oneLiner": "被贬下凡的天蓬元帅，贪吃好色屡生退意，却也在关头出力护师",
        "persona": {"gender": "男", "ageRange": "壮年", "identity": "天蓬元帅转世，取经二弟子",
                     "appearance": "长嘴大耳，猪首人身，黑毛胖肚，穿青不青的僧衣，持九齿钉耙",
                     "personality": ["贪吃", "好色", "憨直", "爱耍小聪明", "恋家"], "temperament": "慵懒怕难，遇事想散伙",
                     "motivation": "混取经之功，实则贪图安逸", "relationships": [["孙悟空", "师兄，常斗嘴又依赖"], ["高老庄", "眷恋的俗家"]],
                     "evidence": ["高老庄招亲", "四圣试禅心", "屡劝散伙"]},
        "image": {"prompt": "Zhu Bajie the pig demon monk, medium shot, humanoid pig with long snout and big floppy ears, chubby belly, black bristly fur, wearing patched dark monk's robe, holding nine-tooth rake (dingpa), comical but weary expression, warm rustic tavern light, earthen village background, cinematic realism, Chinese mythology, detailed fur and worn fabric, 8k",
                   "promptLocal": "猪八戒，长嘴大耳猪首人身，黑毛胖肚， patched僧衣，持九齿钉耙，憨态，村舍暖光，电影写实",
                   "negativePrompt": "cute cartoon pig, realistic pig animal, heroic, low detail, watermark",
                   "tags": ["神话", "主角", "喜剧", "妖"]},
        "voice": {"timbre": "憨厚略带鼻音的中低音", "pitch": "中偏低", "pace": "不紧不慢，馋时发黏", "accent": "市井土腔",
                   "emotion": "憨直贪懒，抱怨时嘟囔，急时破音", "prompt": "憨厚带鼻音中低音，慵懒市井腔，抱怨嘟囔", "referenceHint": "猪八戒 配音 憨厚"},
    },
    "C04": {  # 沙僧
        "aliases": ["沙悟净", "卷帘大将", "沙和尚"],
        "oneLiner": "被贬流沙河的卷帘大将，皈依后挑担随行、任劳任怨",
        "persona": {"gender": "男", "ageRange": "壮年", "identity": "卷帘大将转世，取经三弟子",
                     "appearance": "红发蓬松，晦气脸，颈挂九个骷髅，虎皮裙，持降妖宝杖，肩挑行李",
                     "personality": ["忠厚", "寡言", "任劳任怨", "稳重"], "temperament": "沉稳本分，少言",
                     "motivation": "赎罪修行，护师西行", "relationships": [["唐僧", "师父"], ["悟空八戒", "师兄，常做调和"]],
                     "evidence": ["流沙河为妖", "挑担随行", "调和师兄弟"]},
        "image": {"prompt": "Sha Wujing the river ogre monk, medium shot, fierce but loyal face, wild red hair and beard, dark ruddy complexion, necklace of nine skulls, tiger-skin kilt, holding crescent spade staff (xiangyao zhang), carrying shoulder yoke with luggage, stoic expression, dim riverside mist light, sandy riverbank background, cinematic realism, Chinese mythology, 8k",
                   "promptLocal": "沙僧沙悟净，红发晦气脸，颈挂九骷髅，虎皮裙，持降妖宝杖，肩挑行李，沉稳，河畔雾光，电影写实",
                   "negativePrompt": "cartoon, cute, angry shouting, low detail, watermark",
                   "tags": ["神话", "主角", "忠厚", "妖"]},
        "voice": {"timbre": "低沉厚实的男声", "pitch": "偏低", "pace": "缓慢稳重", "accent": "朴直口音",
                   "emotion": "沉稳忠厚，少起伏", "prompt": "低沉厚实男声，缓慢稳重，朴直少言", "referenceHint": "沙僧 配音 低沉"},
    },
    "C06": {  # 观音
        "aliases": ["观世音菩萨", "观音大士"],
        "oneLiner": "取经工程的总设计与护法，一路点化收服、救苦救难",
        "persona": {"gender": "女（法相自在）", "ageRange": "不详", "identity": "观音菩萨",
                     "appearance": "庄严慈悲，白衣飘飘，手持净瓶杨柳，坐莲台或踏祥云，眉间有白毫",
                     "personality": ["慈悲", "智慧", "威严", "从容"], "temperament": "从容不迫，慈悲中藏威",
                     "motivation": "奉佛旨渡化众生、成就取经", "relationships": [["如来", "领旨行事"], ["唐僧师徒", "护法引路"]],
                     "evidence": ["东寻取经人", "收红孩儿", "医活人参果树"]},
        "image": {"prompt": "Guanyin Bodhisattva the Goddess of Mercy, serene medium shot, graceful androgynous divine face with urna forehead mark, flowing white silk robes, holding willow branch and pure water vase, standing on lotus throne amid auspicious clouds, soft golden halo, ethereal backlight, celestial palace background, cinematic realism, East-Asian Buddhist iconography, sacred atmosphere, 8k",
                   "promptLocal": "观音菩萨，慈悲庄严法相，白衣飘飘，持净瓶杨柳，踏祥云莲台，白毫金光，电影写实",
                   "negativePrompt": "western angel, sexy, cartoon, dark, low detail, watermark",
                   "tags": ["神话", "配角", "菩萨", "慈悲"]},
        "voice": {"timbre": "清远空灵的中性声", "pitch": "中", "pace": "从容舒缓", "accent": "无",
                   "emotion": "慈悲从容，威严时字字沉静", "prompt": "清远空灵中性声，从容舒缓，慈悲藏威", "referenceHint": "观音 配音 空灵"},
    },
    "C07": {  # 如来
        "aliases": ["如来佛祖", "释迦牟尼佛"],
        "oneLiner": "秩序与因果的终极裁定者，设取经之局、五行山镇猴",
        "persona": {"gender": "男（法相）", "ageRange": "不详", "identity": "佛祖", "appearance": "丈六金身，螺发金身，庄严端坐莲台，身后圆光",
                     "personality": ["至高", "慈悲", "洞悉", "不动"], "temperament": "威而不怒，洞察一切",
                     "motivation": "渡化众生、成就因果", "relationships": [["观音", "授命执行"], ["悟空", "镇压又点化"]],
                     "evidence": ["五行山镇悟空", "赌斗翻掌", "灵山封佛"]},
        "image": {"prompt": "Buddha Tathagata the Enlightenment One, low-angle majestic shot, golden sixteen-foot divine body, curly snail-shell hair, serene all-seeing face, seated on great lotus throne, radiant halo and mandorla behind, golden temple interior, volumetric god-rays, cinematic realism, sacred Buddhist grandeur, 8k",
                   "promptLocal": "如来佛祖，丈六金身，螺发，端坐莲台，身后圆光，灵山金殿，神圣庄严，电影写实",
                   "negativePrompt": "angry, old weak, cartoon, western, low detail, watermark",
                   "tags": ["神话", "配角", "佛", "至高"]},
        "voice": {"timbre": "浑厚低沉、带回响的佛音", "pitch": "低", "pace": "极缓", "accent": "无",
                   "emotion": "不动如山，慈悲而威", "prompt": "浑厚低沉带回响佛音，极缓，不动威严", "referenceHint": "如来 配音 佛音"},
    },
}

# 配角默认画像（按 tier/identity 给合理占位，避免 validate 报缺字段）
GENERIC = {
    "C05": ("白龙马", "西海龙王三太子所化的白马，沉默驮僧、关键时显身救主", "white dragon horse, elegant white stallion with faint dragon scales and flowing mane, dignified", "温顺低鸣，无台词为主"),
    "C08": ("玉皇大帝", "天庭之主，先受猴王搅乱后请如来镇伏", "Jade Emperor, majestic middle-aged Chinese emperor in golden dragon robe and flat-top crown, seated on heavenly throne, solemn", "威严庄重的中年男声"),
    "C09": ("太白金星", "天庭招安使，圆滑周旋的老好人", "old man with long white beard, kind crafty face, pale gold immortal robe, holding horsetail whisk", "苍老圆滑的忠厚男声"),
    "C10": ("菩提祖师", "悟空授业恩师，灵台方寸山的隐世高人", "ancient Taoist sage with long white beard, flowing grey robe, serene knowing eyes, mountain grotto", "苍劲悠远的仙长音"),
    "C11": ("牛魔王", "七大圣之首，悟空结义兄长，后反目大战", "giant white ox demon in human warrior form, bull horns, muscular, fierce, wearing dark demon armor", "粗犷浑厚的猛将音"),
    "C12": ("铁扇公主", "罗刹女，芭蕉扇主，因红孩儿之仇拒借扇", "beautiful but stern demoness, phoenix hairpin, flowing red-green robes, holding large banana fan, proud", "清冷带愠的女声"),
    "C13": ("红孩儿", "牛魔王之子，三昧真火重创悟空", "child demon with fire-red hair, fierce eyes, red fire-forged armor, wreathed in flames, riding fire", "稚嫩却骄狂的童声"),
    "C14": ("白骨精", "尸魔，三变人形欲食唐僧", "seductive pale skeleton demoness in white flowing dress, cold beauty, subtle bone texture, eerie", "时柔时厉的妖异女声"),
    "C15": ("黄风怪", "黄风岭妖王，以三昧神风伤悟空眼", "yellow-furred wind monster, fierce bloated face, swirling sandstorm aura, beastly", "粗哑带风声的妖怪音"),
    "C16": ("金角银角", "平顶山二魔，持五件法宝困悟空", "two demon brothers, one golden-horned one silver-horned, lavish demon robes, holding magic gourd", "一粗一细的双妖声"),
    "C17": ("车迟三妖", "虎鹿羊三仙，欺君灭僧斗法", "three animal demons tiger deer goat in Taoist priest robes, sly faces, tall hats", "尖酸做作的三怪声"),
    "C18": ("女儿国国王", "西梁女国之主，倾心唐僧欲留为夫", "beautiful young queen in ornate phoenix coronet and flowing royal dress, tender longing eyes", "柔婉多情的女声"),
    "C19": ("蝎子精", "琵琶洞妖，掳唐僧逼婚，倒马毒桩厉害", "alluring scorpion demoness, dark elegant dress, scorpion tail, venomous beauty,琵琶 prop", "妖媚带毒的女声"),
    "C20": ("六耳猕猴", "假悟空，假冒打伤唐僧夺关文", "perfect copy of Sun Wukong but with six ears, identical monkey king appearance, cunning eyes", "与悟空极似的少年音"),
    "C22": ("二郎神", "清源妙道真君，奉诏擒悟空，赌变化", "handsome stern warrior god with third eye, golden armor, holding three-pointed double-edged spear, hunting hawk", "清冷高傲的青年男声"),
    "C23": ("太上老君", "道祖，炼丹炉炼成火眼金睛", "elderly Taoist patriarch with long white beard, purple-gold robe, holding fly-whisk, alchemy furnace", "苍老淡然的道音"),
    "C24": ("镇元子", "五庄观地仙之祖，人参果之主", "dignified immortal elder in Taoist crown and robe, wise serene face, heavenly aura", "沉稳清高的仙长音"),
    "C25": ("玉兔精", "广寒宫捣药兔下界，假冒公主招亲", "beautiful jade-white rabbit spirit in princess dress, rabbit ears hidden, pestle motif, sly cute", "娇俏带狡的女声"),
}

LOC_FIX={"白龙马":"西海龙王三太子所化白马，通体雪白隐有龙鳞，电影写实","玉皇大帝":"天庭之主，金龙袍平天冠，端坐天庭龙座，威严肃穆","太白金星":"白须老者，慈和圆滑，淡金仙袍，持拂尘","菩提祖师":"隐世仙师，白须长发，灰袍，灵台方寸山洞府","牛魔王":"白牛精本体化形，牛角魁伟战将，暗色妖甲","铁扇公主":"罗刹女，凤钗红绿罗裙，手持大芭蕉扇，骄傲","红孩儿":"红发火尖枪童妖，火系战甲，身绕三昧真火","白骨精":"白衣尸魔，冷艳美人，隐现骨相，阴森","黄风怪":"黄毛风妖，凶相，卷起黄沙狂风","金角银角":"金银双角二魔王，华丽妖袍，持紫金红葫芦等法宝","车迟三妖":"虎鹿羊三妖道装，尖帽狡脸","女儿国国王":"西梁女国年轻女王，凤冠华服，温柔含情","蝎子精":"蝎子精妖媚美人，深色衣裙，蝎尾，琵琶","六耳猕猴":"与孙悟空几乎相同的猴王，六耳，狡黠眼神","二郎神":"三目清冷战神，金甲，持三尖两刃刀，臂停苍鹰","太上老君":"道祖老者，白须，紫金道袍，持拂尘，炼丹炉旁","镇元子":"地仙之祖，道冠道袍，仙风道骨，沉稳清高","玉兔精":"玉兔化形公主，娇俏狡黠，捣药杵纹样"}
VOICE_LOC={"白龙马":"温顺低鸣，无台词","玉皇大帝":"威严庄重中年男声，缓慢","太白金星":"苍老圆滑忠厚男声","菩提祖师":"苍劲悠远仙长音","牛魔王":"粗犷浑厚猛将音","铁扇公主":"清冷带愠女声","红孩儿":"稚嫩骄狂童声","白骨精":"时柔时厉妖异女声","黄风怪":"粗哑带风声妖怪音","金角银角":"一粗一细双妖声","车迟三妖":"尖酸做作三怪声","女儿国国王":"柔婉多情女声","蝎子精":"妖媚带毒女声","六耳猕猴":"与悟空极似的少年音","二郎神":"清冷高傲青年男声","太上老君":"苍老淡然道音","镇元子":"沉稳清高仙长音","玉兔精":"娇俏带狡女声"}
LOC=True

    d = json.load(open(SEED, encoding="utf-8"))
    for c in d["characters"]:
        cid = c["id"]
        if cid in DETAIL:
            det = DETAIL[cid]
            c["aliases"] = det["aliases"]
            c["oneLiner"] = det["oneLiner"]
            c["persona"].update(det["persona"])
            c["image"].update(det["image"])
            c["image"]["sheet"] = "images/%s-sheet.png" % {"孙悟空":"sun-wukong","唐僧":"tang-sanzang","猪八戒":"zhu-bajie","沙僧":"sha-wujing","观音":"guanyin","观音菩萨":"guanyin","如来":"buddha","如来佛祖":"buddha"}.get(c["name"], c["id"].lower())
            c["voice"].update(det["voice"])
        else:
            name, oneline, img, voice = GENERIC[cid]
            g = c.get("persona", {}).get("gender") or "男"
            age = c.get("persona", {}).get("ageRange") or "壮年"
            arcline = c.get("persona", {}).get("arc") or "在所在单元完成使命，推动西行主线"
            c["oneLiner"] = oneline
            c["persona"] = {
                "gender": g, "ageRange": age,
                "identity": c.get("persona", {}).get("identity") or name,
                "appearance": img,
                "personality": c.get("persona", {}).get("personality") or ["鲜明"],
                "temperament": c.get("persona", {}).get("temperament") or "稳定",
                "motivation": c.get("persona", {}).get("motivation") or "推动所在单元剧情",
                "arc": arcline,
                "relationships": c.get("persona", {}).get("relationships") or [],
                "evidence": c.get("persona", {}).get("evidence") or [],
            }
            pid = c.get("image", {}).get("prompt") or ""
            loc = c.get("image", {}).get("promptLocal") or ""
            en = EN.get(name, name)
            c["image"] = {
                "prompt": pid or f"Journey to the West mythology character {en}, cinematic realism, {img}, dramatic cinematic light, highly detailed texture, 8k",
                "promptLocal": LOC_FIX.get(name, loc or f"{img}，电影写实"),
                "negativePrompt": "cartoon, chibi, low detail, watermark, extra limbs, modern elements",
                "tags": ["mythology", "supporting"], "nameEn": EN.get(name, name),
                "sheet": "images/%s-sheet.png" % en.lower().replace(" ", "-"),
            }
            v = c.get("voice", {}) or {}
            c["voice"] = {
                "timbre": v.get("timbre") or voice,
                "pitch": v.get("pitch") or "中",
                "pace": v.get("pace") or "中速",
                "accent": v.get("accent") or "无",
                "emotion": v.get("emotion") or "随剧情起伏", "promptLoc": VOICE_LOC.get(name, voice),
                "prompt": VOICE_EN.get(name, "neutral expressive voice"),
                "referenceHint": v.get("referenceHint") or f"{name} 配音",
            }
    json.dump(d, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("written", OUT, "chars", len(d["characters"]))

fill()
