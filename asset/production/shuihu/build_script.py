import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ART = json.loads((ROOT / "art" / "art.json").read_text(encoding="utf-8"))
OUTLINE = json.loads((ROOT / "outline" / "outline.json").read_text(encoding="utf-8"))

EPISODES = [
    {
        "ep": 1,
        "targetSeconds": 120,
        "hook": "伏魔殿铁锁锈断",
        "cliff": "魔星散落四方，乱世将起",
        "beatsClaimed": ["破封"],
        "hookBeat": [1, 1],
        "scenes": [
            {
                "sceneId": "S16",
                "lighting": "阴云压山",
                "characters": ["C25"],
                "props": [],
                "flow": [
                    {"action": "洪太尉抓住伏魔殿石门上的锈锁，双手一扯，铁锁断开，锈屑簌簌落下。"},
                    {"action": "住持真人带着几名道士追到石阶下，扑通跪倒，连连磕头。"},
                    {"speaker": "C25", "line": "本官奉旨上龙虎山祈禳，你们跪着拦路？", "delivery": "端着钦差架子，声音发沉"},
                    {"action": "住持真人抬手指向石门上的褪色符纸，又重重摇头。"},
                    {"speaker": "C25", "line": "一张旧符纸，也配挡钦差的路？", "delivery": "冷笑，抬脚就往门前走"},
                    {"action": "住持真人从怀里捧出一卷黄绸，双手举过头顶，不肯起身。"},
                    {"speaker": "C25", "line": "圣旨在身，谁敢抗旨？", "delivery": "猛地提高嗓门"},
                    {"action": "洪太尉一把推开石门，门缝里的符纸被风撕成两半。"},
                    {"speaker": "C25", "line": "都退下！本官倒要看看，里面有什么见不得人的。", "delivery": "回头呵斥，迈过门槛"},
                    {"action": "殿内阴冷，青石地面蒙着厚灰，烛火被风吹得直晃。"},
                    {"action": "殿中央立着一块石碑，碑上刻满符文，碑前压着一条粗铁链。"},
                    {"speaker": "C25", "line": "一块石碑，也值得你们吓成这样？", "delivery": "绕着石碑走了半圈"},
                    {"action": "洪太尉伸手去掀石碑上的封条，封条一碰就碎。"},
                    {"speaker": "C25", "line": "这碑上刻的什么？说！", "delivery": "回头瞪向门外"},
                    {"action": "住持真人伏在地上，浑身发抖，只伸手指了指天。"},
                    {"speaker": "C25", "line": "天？本官就是天子派来的！", "delivery": "拍着胸口，满脸不屑"},
                    {"action": "洪太尉抄起香炉边的铁锤，朝石碑裂缝砸了下去。"},
                    {"speaker": "C25", "line": "本官乃朝廷钦差，你们算什么东西？", "delivery": "抡着铁锤，唾沫横飞"},
                    {"action": "住持真人扑上来抱住他的腿，被他一脚踢开。"},
                    {"speaker": "C25", "line": "再拦，连你们一起治罪！", "delivery": "瞪着眼，举起铁锤"},
                    {"action": "石碑被砸得碎石乱飞，殿内回声嗡嗡作响。"},
                    {"speaker": "C25", "line": "还不快滚开！", "delivery": "朝门口大吼"},
                    {"action": "殿外阴云压到屋檐，铜铃乱响，几声闷雷滚过山头。"},
                    {"speaker": "C25", "line": "少装神弄鬼！来人，把石碑给本官推倒！", "delivery": "挥手吆喝"},
                    {"action": "洪太尉抬脚猛踹石碑，石碑晃了晃，裂开一道黑缝。"},
                    {"speaker": "C25", "line": "用力！今天非把这祸根拔了不可！", "delivery": "咬牙发狠"},
                    {"action": "石碑轰然倒地，一股黑气从碑底冲出，直撞殿顶。"},
                    {"speaker": "C25", "line": "这……这是什么东西？", "delivery": "声音一下发颤，后退半步"},
                    {"action": "黑气在殿梁上盘成一团，殿内烛火一齐熄灭。"},
                    {"speaker": "C25", "line": "来人！护驾！快护驾！", "delivery": "扯着嗓子喊，转身就跑"},
                    {"action": "洪太尉绊在门槛上，仰面摔倒，官帽滚出去老远。"},
                    {"speaker": "C25", "line": "妖道！你们竟敢设局害本官！", "delivery": "趴在地上，色厉内荏"},
                    {"action": "住持真人闭眼摇头，伏在地上念经，不敢抬头。"},
                    {"speaker": "C25", "line": "念什么经！快把门关上！", "delivery": "手脚并用往门外爬"},
                    {"action": "黑气冲出殿门，在半空炸开，化作无数道星光四散而去。"},
                ],
            },
            {
                "sceneId": "S16",
                "lighting": "夜雷",
                "characters": ["C25"],
                "props": [],
                "flow": [
                    {"action": "洪太尉从地上爬起来，官帽歪在一边，踉跄着往山下跑。"},
                    {"action": "洪太尉跑丢了一只鞋，脚下一滑，滚下几级石阶。"},
                    {"speaker": "C25", "line": "我的鞋！我的官帽！", "delivery": "坐在地上，慌忙四处乱摸"},
                    {"action": "他顾不得捡，赤着一只脚继续往山下跑。"},
                    {"speaker": "C25", "line": "完了……本官闯下大祸了……", "delivery": "一边跑一边回头，声音发抖"},
                    {"action": "住持真人瘫坐在石阶上，望着天空长叹一声。"},
                    {"speaker": "C25", "line": "今天的事，谁也不许传出去！", "delivery": "猛地站住，指着众人"},
                    {"action": "一道闪电劈在殿前古柏上，断枝砸在石阶，火星四溅。"},
                    {"speaker": "C25", "line": "啊——！", "delivery": "抱头蹲下，浑身一哆嗦"},
                    {"speaker": "C25", "line": "快走！回京复命！", "delivery": "爬起来就朝山下狂奔"},
                    {"action": "殿门上只剩半截断锁，在风里来回摇晃。"},
                    {"action": "一百零八点星光越过山头，散向四面八方，夜色里亮成一片。"},
                ],
            },
        ],
    },
    {
        "ep": 2,
        "targetSeconds": 120,
        "hook": "王进认出高俅，连夜出逃",
        "cliff": "史进结交山寨，祸事上门",
        "beatsClaimed": [],
        "hookBeat": [1, 1],
        "scenes": [
            {
                "sceneId": "S02",
                "lighting": "清晨薄雾",
                "characters": ["C16"],
                "props": [],
                "flow": [
                    {"action": "王进抱着一摞兵书走过殿帅府廊下，抬头看见高俅穿着紫罗官袍走出正堂，脚步骤然停住。"},
                    {"speaker": "C16", "line": "这不是王教头吗？见了本官，怎么不跪？", "delivery": "笑眯眯地停步，尾音拉长"},
                    {"action": "王进抱紧兵书，低头跪下，脊背绷得笔直。"},
                    {"speaker": "VO", "line": "高俅？当年那个浮浪破落户，竟做了太尉……", "delivery": "王进心声，压着惊怒"},
                    {"speaker": "C16", "line": "当年你爹一棒打翻本官，这笔账，本官记到今天。", "delivery": "用玉笏敲着掌心，慢慢走近"},
                    {"action": "高俅绕着王进走了半圈，脸上笑意不减。"},
                    {"speaker": "C16", "line": "明日点卯，迟到一刻，军法从事。", "delivery": "声音不高，字字咬清"},
                    {"action": "王进抬头看了高俅一眼，又迅速低下头。"},
                    {"speaker": "C16", "line": "怎么？不服？", "delivery": "俯身盯着他，笑容发冷"},
                    {"speaker": "VO", "line": "小人不敢。太尉教训的是。", "delivery": "王进咬牙应下"},
                    {"speaker": "C16", "line": "滚吧。把本官的话，记牢了。", "delivery": "直起身，掸了掸袖口"},
                    {"action": "王进起身退走，转过廊角便跑了起来。"},
                    {"action": "高俅脸上的笑一收，回头叫来两名差役。"},
                    {"speaker": "C16", "line": "盯紧王进。他若敢跑，立刻拿来见我。", "delivery": "压低声音，眼里没有笑意"},
                    {"action": "差役应声退下，高俅理了理官袍，慢步走进正堂。"},
                    {"action": "天色擦黑，王进背起老母，牵马出了东京城门。"},
                    {"speaker": "VO", "line": "娘，坐稳。咱们连夜走延安府。", "delivery": "王进低声，脚步不停"},
                    {"action": "城门在身后合拢，马蹄声没入夜色。"},
                    {"action": "差役踹开王进家门，屋里只剩一盏冷茶。"},
                    {"speaker": "C16", "line": "跑了？好一个王进。", "delivery": "捏着玉笏，脸色铁青"},
                    {"speaker": "C16", "line": "跑得了和尚，跑不了庙。给我追！", "delivery": "把玉笏重重拍在桌上"},
                    {"action": "高俅转身看向门外，茶盏在桌上跳了一下。"},
                ],
            },
            {
                "sceneId": "S12",
                "lighting": "山巅冷雾",
                "characters": [],
                "props": [],
                "flow": [
                    {"action": "史进在崖边空地练棒，一棒扫落松枝，收势时却露出破绽。"},
                    {"speaker": "VO", "line": "你这棒法好看，却上不了阵。", "delivery": "王进背着行李从山道走来"},
                    {"action": "史进收棒回头，见一个风尘仆仆的汉子扶着老母站在石阶口。"},
                    {"speaker": "VO", "line": "你是何人？敢笑我的棒法！", "delivery": "史进不服，横棒挡路"},
                    {"speaker": "VO", "line": "我使一路，你看着。", "delivery": "王进放下行李，接过木棒"},
                    {"action": "王进一棒刺出，脚步一错，木棒停在史进咽喉前。"},
                    {"action": "史进愣在原地，手里的棒子啪地掉在地上。"},
                    {"speaker": "VO", "line": "请教头教我！", "delivery": "史进跪地抱拳"},
                    {"speaker": "VO", "line": "我急着赶路，只教你三日。", "delivery": "王进扶起他"},
                    {"action": "三日间，史进跟着王进在崖边练棒，起早贪黑。"},
                    {"action": "王进背起行李，扶着老母走上山道，史进追出几步。"},
                    {"speaker": "VO", "line": "师父，到了延安府，一定捎个信来！", "delivery": "史进高声喊"},
                    {"speaker": "VO", "line": "把棒练好，别惹事。", "delivery": "王进没有回头"},
                    {"action": "王进的身影没入山雾，史进握着木棒站了很久。"},
                    {"action": "当夜，少华山的三名头领提着酒坛走进史家庄。"},
                    {"speaker": "VO", "line": "史兄弟，我们借道过去，绝不动庄里一粒粮。", "delivery": "少华山头领抱拳"},
                    {"speaker": "VO", "line": "几位哥哥放心，今晚吃酒，明早赶路。", "delivery": "史进拍开酒坛"},
                    {"action": "庄里灯火通明，酒碗碰得叮当响。"},
                    {"action": "庄外草丛里，一个猎户缩回身子，转身往县衙跑。"},
                    {"speaker": "VO", "line": "史进私通少华山贼寇，这可是大功一件！", "delivery": "猎户边跑边笑"},
                    {"action": "天刚亮，庄外传来密集的马蹄声。"},
                    {"action": "史进抡起木棒打翻两个官兵，更多火把从庄外涌来，把史家庄围得水泄不通。"},
                ],
            },
        ],
    },
    {
        "ep": 3,
        "targetSeconds": 120,
        "hook": "鲁达拦下哭诉父女",
        "cliff": "出了人命，鲁达亡命天涯",
        "beatsClaimed": ["打脸"],
        "hookBeat": [1, 1],
        "scenes": [
            {
                "sceneId": "S12",
                "lighting": "山巅冷雾",
                "characters": ["C04"],
                "props": [],
                "flow": [
                    {"action": "鲁达在渭州街口拦下抱头哭诉的父女，金翠莲扶着重病的父亲跪倒在地。"},
                    {"speaker": "C04", "line": "你们哭什么？谁欺负你们了？", "delivery": "声如洪钟，弯下腰问"},
                    {"action": "金翠莲抬起头，眼泪把脸上的灰冲开两道印子。"},
                    {"speaker": "VO", "line": "小女金翠莲，被郑屠强占为妾。", "delivery": "金翠莲哭诉"},
                    {"speaker": "VO", "line": "如今又被赶出门来……", "delivery": "金翠莲声音发颤"},
                    {"speaker": "C04", "line": "郑屠？可是状元桥下卖肉的那个郑屠？", "delivery": "眉头一下拧紧"},
                    {"action": "金翠莲父亲咳得直不起腰，金翠莲赶紧替他拍背。"},
                    {"speaker": "VO", "line": "他还逼我们还三千贯典身钱，还不上，就要抓人。", "delivery": "金翠莲声音发抖"},
                    {"action": "鲁达攥紧拳头，指节捏得咯咯响。"},
                    {"speaker": "C04", "line": "岂有此理！走，我带你们找他说理！", "delivery": "怒气上涌，转身就要走"},
                    {"action": "史进从街角快步走来，一把拉住鲁达的胳膊。"},
                    {"speaker": "VO", "line": "哥哥息怒，先凑些盘缠让父女俩脱身。", "delivery": "史进低声劝"},
                    {"action": "鲁达摸了摸怀里，掏出几块碎银，又看向史进。"},
                    {"speaker": "C04", "line": "我身上只有这些，你先垫上，明日还你。", "delivery": "把碎银塞过去"},
                    {"action": "史进解下钱袋，把一锭银子塞进金翠莲手里。"},
                    {"speaker": "C04", "line": "拿着。今夜就出城，走得越远越好。", "delivery": "放轻嗓子，挥手催她"},
                    {"action": "金翠莲父女跪地磕头，鲁达侧身让开，挥手催他们快走，父女俩钻进巷子不见了。"},
                    {"speaker": "C04", "line": "史进兄弟，你在这等着，我去去就回。", "delivery": "活动了一下手腕"},
                    {"speaker": "VO", "line": "哥哥，我陪你一起去。", "delivery": "史进跟上一步"},
                    {"speaker": "C04", "line": "不用。你看着他们出城，我去会会郑屠。", "delivery": "头也不回地摆摆手"},
                ],
            },
            {
                "sceneId": "S12",
                "lighting": "山巅冷雾",
                "characters": ["C04"],
                "props": [],
                "flow": [
                    {"action": "郑屠站在肉案后，抡着剔骨刀剁肉，案板震得直响。"},
                    {"speaker": "C04", "line": "郑屠！给洒家切十斤精肉，半点肥的不要！", "delivery": "往肉案前一站，嗓门震得人回头"},
                    {"action": "郑屠抬头看了一眼，见是鲁达，脸上堆起笑。"},
                    {"speaker": "VO", "line": "提辖要肉，小人这就切。", "delivery": "郑屠赔笑"},
                    {"action": "郑屠切好精肉，用荷叶包了，双手递过去。"},
                    {"speaker": "C04", "line": "再切十斤肥肉，半点瘦的不要！", "delivery": "不接肉包，盯着他"},
                    {"action": "郑屠脸上的笑僵住，手里的刀停在半空。"},
                    {"speaker": "VO", "line": "提辖……这是消遣小人？", "delivery": "郑屠压着火"},
                    {"speaker": "C04", "line": "再切十斤软骨，半点肉星不要！", "delivery": "往前逼近一步"},
                    {"action": "郑屠把刀往案板上一拍，绕出肉案，指着鲁达鼻子骂。"},
                    {"speaker": "VO", "line": "你算什么东西，也敢来消遣我！", "delivery": "郑屠破口大骂"},
                    {"action": "鲁达一把揪住郑屠衣领，抬手就是一拳。"},
                    {"action": "第一拳打在鼻子上，郑屠仰面摔倒，鼻血喷了出来。"},
                    {"speaker": "C04", "line": "洒家倒要看看，你还敢不敢强占民女！", "delivery": "一拳接一拳，怒气冲冲"},
                    {"action": "郑屠刚撑起身，鲁达第二拳打在他眼眶上。"},
                    {"action": "郑屠捂着脸嚎叫，在地上滚了半圈。"},
                    {"speaker": "C04", "line": "你逼得人家父女走投无路，可曾想过今天？", "delivery": "揪着衣领，咬牙喝问"},
                    {"action": "郑屠张嘴求饶，鲁达第三拳砸在他面门上。"},
                    {"action": "郑屠身子一挺，倒在地上不动了。"},
                    {"action": "鲁达蹲下探了探鼻息，脸色骤变，起身就往外走。"},
                    {"speaker": "C04", "line": "装死？洒家可没空陪你！", "delivery": "嘴上强硬，脚步却快了"},
                    {"action": "鲁达一把推开肉铺门口的人，大步冲上街，一边走一边解下官袍扔在路边。"},
                    {"speaker": "C04", "line": "史进兄弟，洒家闯祸了！", "delivery": "压着嗓子，额头冒汗"},
                    {"action": "肉铺里，郑屠直挺挺躺着，血从嘴角淌到地上，一动不动。"},
                    {"action": "鲁达一头扎进山道浓雾，身后传来急促的铜锣声。"},
                ],
            },
        ],
    },
]

def line_chars(s):
    return len(re.sub(r"\s+", "", s))

def episode_stats(ep):
    actions = lines = chars = 0
    for sc in ep["scenes"]:
        for b in sc["flow"]:
            if "action" in b:
                actions += 1
            elif "line" in b:
                lines += 1
                chars += line_chars(b["line"])
    seconds = actions * 2.5 + chars / 4.5
    return actions, lines, chars, round(seconds, 1)

scene_ids = {s["id"] for s in ART["scenes"]}
lighting = {s["id"]: {l["state"] for l in s.get("lighting", [])} for s in ART["scenes"]}
char_ids = {c["id"] for c in OUTLINE["characters"]}
prop_ids = {p["id"] for p in ART["props"]}
quote_re = re.compile(r"[「」『』“”]")

for ep in EPISODES:
    ep_no = ep["ep"]
    assert 1 <= ep_no <= 3
    assert ep["hookBeat"] and ep["hookBeat"][0] == 1 and ep["hookBeat"][1] <= 3
    due = sorted({b["type"] for b in OUTLINE["beats"] if b["episode"] == ep_no})
    assert sorted(ep["beatsClaimed"]) == due, (ep_no, due)
    for sc in ep["scenes"]:
        assert sc["sceneId"] in scene_ids
        assert sc["lighting"] in lighting[sc["sceneId"]]
        assert all(c in char_ids for c in sc["characters"])
        assert all(p in prop_ids for p in sc["props"])
        assert any("action" in b for b in sc["flow"])
        for b in sc["flow"]:
            if "action" in b:
                assert not quote_re.search(b["action"]), b["action"]
            else:
                assert b["speaker"] == "VO" or b["speaker"] in sc["characters"]
                assert line_chars(b["line"]) <= 35, b["line"]
    a, l, c, sec = episode_stats(ep)
    assert 102 <= sec <= 138, (ep_no, sec)
    print(f"ep{ep_no}: actions={a} lines={l} chars={c} seconds={sec}")

doc = {"source": "水浒传", "lang": "zh", "episodes": EPISODES}
out = ROOT / "script" / "script.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", out, out.stat().st_size, "bytes")
