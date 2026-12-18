# -*- coding: utf-8 -*-
"""按 shuohao-skills novel-characters 契约构建《水浒传》角色卡。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "characters" / "cast.json"

SUMMARY = (
    "北宋末年，朝纲败坏，权臣高俅之流把持朝政，百姓在苛捐杂税与豪强欺压中求生。"
    "鲁智深、林冲、武松、宋江、李逵等人先后被逼离开故土，从郓城、阳谷、孟州、沧州一路走向梁山泊。"
    "他们以替天行道为旗，聚义梁山，在招安与抗争之间反复抉择。"
    "这是一部关于官逼民反、兄弟聚散与忠义难全的群像故事。"
)

# importance: lead->protagonist, support->major, functional->supporting
CHARS = [
    {
        "id": "C01", "name": "宋江", "aliases": ["宋公明", "及时雨", "呼保义"], "importance": "protagonist",
        "oneLiner": "他一手把散落江湖的兄弟聚成梁山，又一手把他们带向招安。",
        "gender": "男", "age": "约四十岁", "identity": "郓城县押司，梁山泊之主",
        "appearance": "中等身材，面皮微黄，眉目温和，颔下三绺黑须；常穿青灰色圆领吏服，腰束革带，外披一件半旧皂色披风，手里常握一册文书。",
        "personality": ["仗义疏财", "审时度势", "隐忍克制", "忠义执念"],
        "temperament": "见人先笑，说话不高不低；遇到大事先沉默半晌，指节在桌沿轻轻敲两下才开口。",
        "motivation": "替兄弟们谋一个忠义两全的出路，不愿终身背负反贼之名。",
        "arc": "郓城押司私放晁盖→江州题诗被逼上梁山→忠义堂排座次→力主招安→征辽平寇→御赐毒酒终局",
        "relationships": [{"name": "晁盖", "relation": "生死兄弟，梁山旧主"}, {"name": "李逵", "relation": "最忠心的追随者"}, {"name": "吴用", "relation": "军师与知己"}],
        "visual": "a lean middle-aged Chinese man with a sallow oval face, gentle upturned eyes, a thin three-strand black beard, and a calm, watchful half-smile; hair tied under a low black official's cap; wearing a faded blue-grey round-collar clerk's robe with a narrow leather belt and a worn dark wool cloak; a rolled ledger tucked into his sleeve; standing upright with one hand resting on the ledger and the other behind his back",
        "promptLocal": "北宋末年，约四十岁的中国男子，身形清瘦，微黄的椭圆脸，眉眼温和，颔下三绺细黑须，嘴角带克制的微笑；头戴低矮黑吏帽，身穿洗旧的青灰色圆领吏服，腰束窄皮带，外披半旧皂色毛边披风，袖中插一卷账册；站姿端正，一手按账册，一手负在身后。",
        "tags": ["northern song", "chinese", "clerk", "leader", "blue-grey robe", "middle-aged"],
        "voice": {
            "timbre": "温厚略带沙哑的男中音，胸腔共鸣饱满", "pitch": "中低", "pace": "不紧不慢，遇事先沉吟", "accent": "山东郓城一带口音，尾音收得稳", "emotion": "克制、恳切，偶尔露出疲惫", "referenceHint": "像常年替人写状纸、劝人和气的县衙书吏，声音有分量却不压人",
            "prompt": "40-year-old Chinese male, warm slightly husky baritone, mid-low pitch, full chest resonance, restrained dynamic range. Moderate volume, unhurried pace, steady falling phrase endings. Northern Song Shandong town accent, softened consonants. Earnest, weary, quietly persuasive."
        },
        "details": ["the rolled ledger with worn corners", "the faded blue-grey clerk's cap", "the thin three-strand beard", "the leather belt knot", "the dark wool cloak clasp"],
    },
    {
        "id": "C02", "name": "林冲", "aliases": ["林教头", "豹子头"], "importance": "protagonist",
        "oneLiner": "东京八十万禁军教头，一忍再忍，直到风雪夜提枪杀人。",
        "gender": "男", "age": "约三十五岁", "identity": "东京八十万禁军枪棒教头",
        "appearance": "身长八尺，肩背宽厚，剑眉朗目，面沉如水，颧骨微高；常穿玄青色窄袖战袍，外罩半旧铁叶甲，头戴青纱软巾，腰悬花枪。",
        "personality": ["隐忍", "刚直", "重情", "血性"],
        "temperament": "平时寡言，站姿笔直如枪；怒到极处反而声音更低，指节握得发白。",
        "motivation": "守住家业与妻子，求一个安稳日子；被逼到绝路后只求讨回公道。",
        "arc": "东京禁军教头→误入白虎堂→野猪林遇救→风雪山神庙→火并王伦→征方腊后病逝六和寺",
        "relationships": [{"name": "鲁智深", "relation": "结义兄弟，野猪林救命恩人"}, {"name": "高俅", "relation": "不共戴天的仇人"}, {"name": "王伦", "relation": "火并的梁山旧主"}],
        "visual": "a tall, broad-shouldered Chinese man in his mid-thirties with a square jaw, heavy straight eyebrows, clear dark eyes and a solemn closed mouth; black hair bound under a dark blue cloth cap; wearing a deep indigo narrow-sleeved martial robe under a worn iron-scale cuirass, a long polished spear leaning against his shoulder; feet planted wide, chin slightly lowered, one hand gripping the spear shaft",
        "promptLocal": "北宋末年，约三十五岁的中国男子，身长八尺，肩背宽厚，方颌，浓直剑眉，目光清亮，嘴唇紧抿；黑发束在深青布巾下，身穿玄青窄袖武袍，外罩半旧铁叶甲，手持一杆磨亮的长枪；双足分开站稳，下颌微收，一手紧握枪杆。",
        "tags": ["northern song", "chinese", "military instructor", "spear", "indigo robe", "iron armor"],
        "voice": {
            "timbre": "清冽沉实的男中低音，带一点金属般的硬度", "pitch": "中低", "pace": "短句多，语速稳而偏慢", "accent": "东京汴梁官话，咬字干净", "emotion": "压抑的沉郁，爆发时冷硬", "referenceHint": "像军营里口令喊惯了的人，平时惜字如金，动了杀心反而更轻",
            "prompt": "35-year-old Chinese male, clear firm baritone, low-mid pitch, hard metallic edge, moderate chest support, narrow dynamic range. Low volume, measured pace, clipped phrase endings. Standard Northern Song capital Mandarin, precise consonants. Restrained, brooding, cold when angered."
        },
        "details": ["the long spear and its red tassel", "the worn iron-scale cuirass", "the dark blue cloth cap", "the white knuckles on the spear shaft", "the straight sword brows"],
    },
    {
        "id": "C03", "name": "武松", "aliases": ["武二郎", "武都头"], "importance": "protagonist",
        "oneLiner": "景阳冈上赤手打虎，鸳鸯楼里提刀复仇，恩仇都写在明面上。",
        "gender": "男", "age": "约二十八岁", "identity": "阳谷县都头，后为行者",
        "appearance": "身高七尺有余，肩阔腰细，浓眉大眼，鼻梁挺直，面庞棱角分明；常穿赭红短打，腰系白布带，腿扎行缠，头戴一顶旧毡笠，背插双戒刀。",
        "personality": ["刚烈", "恩怨分明", "机警", "孤傲"],
        "temperament": "喝酒时话多，动手前反而安静；笑起来爽利，一旦沉下脸便目不转睛。",
        "motivation": "报兄长之仇，护住对自己有恩的人；被逼到无路可走便独自提刀上门。",
        "arc": "景阳冈打虎→阳谷都头→杀嫂祭兄→十字坡结义→醉打蒋门神→血溅鸳鸯楼→二龙山落草→征方腊断臂→六和寺归隐",
        "relationships": [{"name": "武大郎", "relation": "嫡亲兄长"}, {"name": "鲁智深", "relation": "二龙山与梁山兄弟"}, {"name": "孙二娘", "relation": "十字坡结义嫂嫂"}],
        "visual": "a powerful Chinese man in his late twenties with a broad chest, narrow waist, sharply cut cheekbones, thick black eyebrows, wide intense eyes and a straight nose; hair tied in a rough topknot under a battered felt hat; wearing a russet-red short martial tunic, a white cloth sash, wrapped forearms and travel leggings; two curved monk's knives crossed at his back; standing with feet apart, one thumb hooked in his sash, chin lifted",
        "promptLocal": "北宋末年，约二十八岁的中国男子，肩阔腰细，颧骨分明，浓眉大眼，鼻梁挺直；头发在旧毡笠下挽成粗髻，身穿赭红短打，腰系白布带，前臂缠布，腿扎行缠，背后交叉插着两把弯戒刀；双足分开站立，一手拇指勾在腰带里，微微扬起下巴。",
        "tags": ["northern song", "chinese", "martial hero", "tiger hunter", "russet tunic", "twin blades"],
        "voice": {
            "timbre": "洪亮粗粝的男中音，带一点沙哑的毛边", "pitch": "中", "pace": "快利，句子短促", "accent": "山东清河一带口音，儿化少，尾音硬", "emotion": "豪爽直率，怒时如刀出鞘", "referenceHint": "像常年走江湖、喝酒从不掺水的壮汉，笑声比说话声更响",
            "prompt": "28-year-old Chinese male, bright rough-edged baritone, middle pitch, gritty throat texture, strong chest projection, wide dynamic range. Loud volume, brisk pace, hard downward phrase endings. Northern Song Shandong country accent, blunt consonants. Bold, direct, hot-tempered, quick to laugh."
        },
        "details": ["the twin curved monk's knives", "the battered felt hat", "the white cloth sash", "the wrapped forearms", "the old scar on his left brow"],
    },
    {
        "id": "C04", "name": "鲁智深", "aliases": ["鲁达", "鲁提辖", "花和尚"], "importance": "protagonist",
        "oneLiner": "三拳打死镇关西，倒拔垂杨柳，粗豪外表下最见不得人受苦。",
        "gender": "男", "age": "约三十八岁", "identity": "渭州经略府提辖，后于五台山出家",
        "appearance": "身长八尺，腰阔十围，面圆耳大，鼻直口方，腮边一部络腮胡；常穿皂布直裰，腰系鸦青绦，头戴铁界箍，手持六十二斤水磨禅杖。",
        "personality": ["粗中有细", "嫉恶如仇", "豁达", "好酒"],
        "temperament": "声如洪钟，说动手就动手；遇弱者和孩子却会放轻嗓子，粗糙大手不知往哪放。",
        "motivation": "见不得强欺弱，能救一个是一个；出家后仍守着心里那杆秤。",
        "arc": "渭州提辖拳打镇关西→五台山出家→大闹五台山→大相国寺倒拔垂杨柳→二龙山落草→梁山聚义→征方腊→六和寺听潮坐化",
        "relationships": [{"name": "林冲", "relation": "结义兄弟，曾一路护送至沧州"}, {"name": "杨志", "relation": "二龙山同寨兄弟"}, {"name": "史进", "relation": "赤松林并肩作战的朋友"}],
        "visual": "a towering, barrel-chested Chinese man in his late thirties with a round face, large ears, a broad flat nose, thick lips and a bristling black beard; shaved scalp with a dark iron hoop circlet; wearing a loose soot-black monk's robe tied with a dark blue cord, heavy cloth boots, a massive iron monk's staff resting across one shoulder; standing like a mountain, belly forward, one big hand hanging open",
        "promptLocal": "北宋末年，约三十八岁的中国男子，身高体壮，腰阔十围，圆脸大耳，鼻直口方，腮边一圈浓密络腮胡；光头，额上箍一道铁界箍，身穿宽大的皂布直裰，腰系鸦青绦，脚蹬厚布靴，一根沉重铁禅杖横搭肩头；站如山岳，腹部微挺，一只大手自然垂着。",
        "tags": ["northern song", "chinese", "monk", "warrior", "iron staff", "black robe", "bearded"],
        "voice": {
            "timbre": "浑厚洪亮的男低音，喉音粗重", "pitch": "低", "pace": "大笑时快，说理时一字一顿", "accent": "关西渭州口音，咬字重", "emotion": "豪迈爽直，怒时像打雷", "referenceHint": "像寺庙里撞钟的粗壮和尚，开口先震屋梁，心却软",
            "prompt": "38-year-old Chinese male, deep resonant bass, heavy throaty texture, low pitch, powerful chest and belly resonance, very wide dynamic range. High volume, variable pace, emphatic stressed syllables. Northern Song Guanxi frontier accent, thick consonants. Boisterous, warm, quick to righteous anger."
        },
        "details": ["the heavy iron monk's staff", "the dark iron forehead hoop", "the soot-black monk's robe", "the thick blue waist cord", "the bristling round beard"],
    },
    {
        "id": "C05", "name": "李逵", "aliases": ["黑旋风", "铁牛"], "importance": "protagonist",
        "oneLiner": "两把板斧，一腔蛮忠，认准了哥哥便豁出命去。",
        "gender": "男", "age": "约三十岁", "identity": "沂州百丈村莽汉，梁山步军头领",
        "appearance": "身量粗壮，面皮黝黑，双眼赤红，满嘴乱髯；常穿一件破旧黑布短褐，敞着胸口，腰缠麻绳，赤脚或穿草鞋，双手各提一把板斧。",
        "personality": ["莽直", "嗜杀", "忠心", "孩子气"],
        "temperament": "嗓门大，走路带风；一不高兴就瞪眼抡斧，可听见宋江唤他便立刻收手，像条认主的大狗。",
        "motivation": "跟着宋江哥哥，有肉吃、有仗打，谁欺负哥哥就砍谁。",
        "arc": "江州牢城结识宋江→劫法场→沂岭杀四虎→梁山步军头领→扯诏骂钦差→征方腊→被宋江骗饮毒酒同死",
        "relationships": [{"name": "宋江", "relation": "唯一死心追随的哥哥"}, {"name": "张顺", "relation": "浔阳江上不打不相识的兄弟"}, {"name": "燕青", "relation": "常被捉弄的同伴"}],
        "visual": "a stocky, powerfully built Chinese man around thirty with very dark tanned skin, a broad flat face, small bloodshot eyes, a flattened nose and a wild untrimmed black beard; bare-chested under a ragged short black hemp tunic tied with a coarse rope, bare calves and straw sandals; gripping one heavy iron axe in each hand; shoulders hunched forward, glaring straight ahead",
        "promptLocal": "北宋末年，约三十岁的中国男子，体格粗壮，面皮黝黑，宽脸塌鼻，小眼充血，满脸乱蓬蓬的黑胡须；身穿破旧黑色短褐，胸口半敞，腰缠粗麻绳，小腿裸露，脚穿草鞋；双手各提一把沉重板斧；双肩前耸，直愣愣瞪着眼。",
        "tags": ["northern song", "chinese", "foot soldier", "dual axes", "dark skin", "ragged tunic", "wild beard"],
        "voice": {
            "timbre": "粗嘎炸裂的男高音，沙哑带喘", "pitch": "中高", "pace": "急冲，常常抢话", "accent": "山东沂州山野口音，土音重", "emotion": "暴躁、憨直，说哭就哭", "referenceHint": "像山里砍柴的莽汉，一开口就炸，委屈了会当场嚎啕",
            "prompt": "30-year-old Chinese male, harsh rasping high baritone, rough shouty tone, mid-high pitch, throat-driven projection, extreme dynamic range. Very loud volume, rapid impulsive pace, sentences cut short. Northern Song Shandong mountain accent, strong local vowels. Fierce, childlike, openly emotional."
        },
        "details": ["the pair of heavy iron axes", "the coarse rope belt", "the ragged black hemp tunic", "the wild untrimmed beard", "the straw sandals"],
    },
    {
        "id": "C06", "name": "晁盖", "aliases": ["晁天王", "托塔天王"], "importance": "major",
        "oneLiner": "东溪村保正，七星聚义的首领，把梁山从草寇变成了义军。",
        "gender": "男", "age": "约四十岁", "identity": "郓城东溪村保正，梁山第二任寨主",
        "appearance": "身材魁梧，面阔口方，浓眉环眼，一部短须；常穿深赭色团领袍，腰束革带，外罩一件皮甲，背插一柄朴刀。",
        "personality": ["豪爽", "仗义", "果决", "轻信"],
        "temperament": "说话敞亮，笑声震堂；待兄弟掏心掏肺，遇到不平拍案而起。",
        "motivation": "与兄弟共享富贵，替地方除害；做了寨主便要护住梁山上下。",
        "arc": "东溪村保正→七星聚义→智取生辰纲→梁山寨主→亲征曾头市→中箭身亡",
        "relationships": [{"name": "吴用", "relation": "同村军师"}, {"name": "宋江", "relation": "私放他的生死兄弟"}, {"name": "林冲", "relation": "推他坐寨的梁山兄弟"}],
        "visual": "a burly Chinese man around forty with a broad square face, thick ringed eyebrows, wide direct eyes and a short dense beard; hair under a dark brown headcloth; wearing a deep ochre round-collar robe, a wide leather belt and a worn leather cuirass, a broad back-sword strapped across his back; standing square-shouldered, one fist planted on his hip, chin raised",
        "promptLocal": "北宋末年，约四十岁的中国男子，身材魁梧，面阔口方，浓眉环眼，一部短须；头扎深褐布巾，身穿深赭色团领袍，腰束宽革带，外罩半旧皮甲，背插一柄朴刀；双肩平展，一拳叉腰，微微昂首。",
        "tags": ["northern song", "chinese", "village headman", "rebel leader", "ochre robe", "leather armor", "broad sword"],
        "voice": {
            "timbre": "宽厚洪亮的男中音，带胸腔共鸣", "pitch": "中", "pace": "爽利，不绕弯", "accent": "山东郓城口音，语气豪爽", "emotion": "坦荡热忱，怒时拍案", "referenceHint": "像村里主持公道的保正，一开口满屋人都安静",
            "prompt": "40-year-old Chinese male, broad warm baritone, middle pitch, open chest resonance, strong steady projection, wide dynamic range. High volume, brisk direct pace, rising emphatic endings. Northern Song Shandong village accent, full open vowels. Generous, bold, hot-blooded."
        },
        "details": ["the broad back-sword", "the deep ochre robe", "the worn leather cuirass", "the wide belt buckle", "the short dense beard"],
    },
    {
        "id": "C07", "name": "吴用", "aliases": ["智多星", "吴学究"], "importance": "major",
        "oneLiner": "东溪村学究，一把羽扇算尽人心，梁山每一步都踩着他的计策。",
        "gender": "男", "age": "约三十六岁", "identity": "东溪村私塾先生，梁山军师",
        "appearance": "面容清瘦，眉目细长，颔下微须；常穿一袭青布道袍，头戴纶巾，腰系丝绦，手执羽扇或铜铃。",
        "personality": ["足智多谋", "冷静", "善察人心", "略显阴柔"],
        "temperament": "说话慢条斯理，眼睛先笑；盘算时用扇柄轻敲掌心，一句废话也没有。",
        "motivation": "以智谋助明主成事，证明书生也能搅动天下。",
        "arc": "东溪村学究→七星聚义→智取生辰纲→梁山军师→智取大名府→辅佐招安→征辽平寇→自缢于宋江墓前",
        "relationships": [{"name": "晁盖", "relation": "同村旧交与第一任主公"}, {"name": "宋江", "relation": "全力辅佐的寨主"}, {"name": "卢俊义", "relation": "被他设计赚上梁山的人"}],
        "visual": "a slender Chinese man in his mid-thirties with a narrow refined face, long thin eyebrows, slightly upturned eyes, a wispy goatee and a faint knowing smile; wearing a faded blue scholar's robe with a dark sash, a black silk headscarf, a white feather fan in one hand; holding the fan handle against his palm, head tilted slightly as if listening",
        "promptLocal": "北宋末年，约三十六岁的中国男子，面容清瘦，眉目细长，目光微挑，颔下几缕微须，嘴角含着一点了然的笑；头戴黑丝巾，身穿洗旧青布道袍，腰系深色丝绦，一手执白羽扇；扇柄轻抵掌心，微微侧头，像在听人说话。",
        "tags": ["northern song", "chinese", "strategist", "scholar", "feather fan", "blue robe", "thin beard"],
        "voice": {
            "timbre": "清亮偏薄的男中音，带一点书卷气", "pitch": "中", "pace": "从容，喜欢停顿", "accent": "山东东溪村读书人口音，咬字讲究", "emotion": "平静含笑，暗藏锋芒", "referenceHint": "像私塾里讲史的先生，声音不高，每句都留半拍让人回味",
            "prompt": "36-year-old Chinese male, clear slightly thin baritone, middle pitch, light nasal resonance, controlled moderate dynamic range. Moderate-low volume, unhurried thoughtful pace, rising then falling phrase shapes. Northern Song Shandong educated accent, precise enunciation. Calm, amused, subtly calculating."
        },
        "details": ["the white feather fan", "the faded blue scholar's robe", "the black silk headscarf", "the wispy goatee", "the dark waist sash"],
    },
    {
        "id": "C08", "name": "卢俊义", "aliases": ["玉麒麟", "卢员外"], "importance": "major",
        "oneLiner": "北京大名府首富，棍棒天下无双，被一纸反诗逼上梁山。",
        "gender": "男", "age": "约四十岁", "identity": "北京大名府富豪，梁山副寨主",
        "appearance": "身长九尺，面如冠玉，目若朗星，威风凛凛；常穿一领紫绣团花锦袍，腰系玉带，头戴一顶软翅纱帽，手持一条齐眉棍。",
        "personality": ["高傲", "重义", "勇武", "固执"],
        "temperament": "腰背挺直，目光高于顶；落难后话更少，握棍的手却从不松。",
        "motivation": "守住家业与清名，不愿落草；被逼无路后便在梁山证明自己的本事。",
        "arc": "大名府富豪→被赚上梁山→活捉史文恭→梁山副寨主→征辽平寇→征方腊→被高俅等毒害",
        "relationships": [{"name": "燕青", "relation": "忠心家仆与救命恩人"}, {"name": "宋江", "relation": "梁山寨主"}, {"name": "吴用", "relation": "设计赚他上山的人"}],
        "visual": "a tall imposing Chinese man around forty with a fair refined face, bright sharp eyes, a straight nose and a neatly trimmed black beard; wearing an embroidered deep purple round-collar robe with a jade belt and a dark gauze cap; holding a long polished staff upright beside him; posture perfectly straight, chin high, expression proud and reserved",
        "promptLocal": "北宋末年，约四十岁的中国男子，身材高大，面皮白净，目若朗星，鼻梁挺直，颔下修剪整齐的黑须；头戴深色纱帽，身穿紫色团花圆领锦袍，腰系玉带，一手将一根磨亮的齐眉长棍竖在身侧；腰背笔直，下巴微抬，神情矜持。",
        "tags": ["northern song", "chinese", "wealthy noble", "staff fighter", "purple robe", "jade belt", "tall"],
        "voice": {
            "timbre": "醇厚明亮的男中音，共鸣靠上", "pitch": "中", "pace": "沉稳，带点居高临下", "accent": "北京大名府官话，字正腔圆", "emotion": "矜持克制，落魄后更冷", "referenceHint": "像大户人家发号施令的员外，声音不高却让人不敢插嘴",
            "prompt": "40-year-old Chinese male, rich bright baritone, middle pitch, forward mask resonance, polished tone, moderate dynamic range. Moderate volume, stately pace, crisp falling endings. Northern Song Damingfu standard Mandarin, formal precise consonants. Proud, reserved, quietly authoritative."
        },
        "details": ["the long polished staff", "the purple embroidered robe", "the jade belt plaques", "the dark gauze cap", "the neatly trimmed beard"],
    },
    {
        "id": "C09", "name": "燕青", "aliases": ["浪子", "小乙"], "importance": "major",
        "oneLiner": "相扑、川弩、吹箫样样精通，卢府里最清醒也最自由的人。",
        "gender": "男", "age": "约二十四岁", "identity": "卢俊义家仆，梁山步军头领",
        "appearance": "身材俊俏，面白唇红，眉清目秀，一身花绣；常穿一领白绫短衫，外罩青绢背心，腰系红罗带，背负川弩。",
        "personality": ["机灵", "多才", "忠诚", "洒脱"],
        "temperament": "爱笑，嘴甜，见人说人话；吹起箫来眼神会沉下去，像换了个人。",
        "motivation": "报答卢家养育之恩，护主人周全；事成之后便想去江湖自在。",
        "arc": "卢府家仆→救主劫法场→元夜入东京→月夜见道君→促成招安→征方腊后功成身退",
        "relationships": [{"name": "卢俊义", "relation": "主人与义父般的恩情"}, {"name": "李逵", "relation": "常被他逗得团团转的同伴"}, {"name": "宋江", "relation": "招安之事托付的寨主"}],
        "visual": "a handsome slender Chinese man in his mid-twenties with fair skin, lively bright eyes, fine arched eyebrows, a quick smile and a small braided topknot; wearing a white silk short jacket under a teal sleeveless vest, a red sash at the waist, a compact crossbow strapped to his back and a bamboo flute tucked in his belt; standing with weight on one leg, a playful tilt to his head",
        "promptLocal": "北宋末年，约二十四岁的中国男子，身材匀称，面白唇红，眉清目秀，眼里带笑，头顶一个小髻；身穿白色绫绸短衫，外罩青色无袖背心，腰系红罗带，背挎一张小巧川弩，腰间插一管竹箫；单腿承重，微微歪头，带着几分促狭。",
        "tags": ["northern song", "chinese", "attendant", "crossbow", "bamboo flute", "white jacket", "youthful"],
        "voice": {
            "timbre": "清亮干净的男高音，尾音带笑", "pitch": "中高", "pace": "轻快，爱拐弯", "accent": "北京大名府口音，带点市井俏皮", "emotion": "机敏讨喜，独处时低回", "referenceHint": "像茶楼里会吹箫会说话的小厮，开口就让人放松",
            "prompt": "24-year-old Chinese male, clear bright tenor, mid-high pitch, light agile resonance, narrow dynamic range. Moderate volume, lively quick pace, playful rising endings. Northern Song Damingfu urban accent, softened consonants. Cheerful, clever, gently teasing."
        },
        "details": ["the compact crossbow", "the bamboo flute", "the white silk jacket", "the teal sleeveless vest", "the red waist sash"],
    },
    {
        "id": "C10", "name": "花荣", "aliases": ["小李广"], "importance": "major",
        "oneLiner": "清风寨知寨，一张弓百步穿杨，为朋友敢丢官弃家。",
        "gender": "男", "age": "约三十岁", "identity": "清风寨武知寨，梁山马军头领",
        "appearance": "面如傅粉，唇若涂朱，眉飞入鬓，目若点漆；常穿一领银白战袍，外罩亮银甲，腰悬箭壶，手持一张铁胎弓。",
        "personality": ["俊朗", "重义", "骄傲", "神勇"],
        "temperament": "爱惜羽毛，衣衫一尘不染；拉弓时呼吸全停，箭出才眨眼。",
        "motivation": "护住朋友与家小，在梁山证明自己不只是个好看的花架子。",
        "arc": "清风寨知寨→大闹清风寨→梁山射雁→征辽平寇→征方腊→宋江墓前自缢",
        "relationships": [{"name": "宋江", "relation": "被他救下并追随的哥哥"}, {"name": "秦明", "relation": "清风山同僚兼姻亲"}, {"name": "吴用", "relation": "梁山军师"}],
        "visual": "a strikingly handsome Chinese man around thirty with fair smooth skin, dark arched eyebrows, bright black eyes and a clean-shaven jaw; hair tied high under a small silver headpiece; wearing a silver-white martial robe with polished scale armor over the chest, a quiver at his hip and a strong recurve bow in his left hand; standing tall in profile, bow arm extended, eyes fixed on a distant point",
        "promptLocal": "北宋末年，约三十岁的中国男子，面皮白净，眉飞入鬓，目若点漆，下颌无须；头发高束，戴一枚小银冠，身穿银白武袍，胸前罩亮银细甲，腰悬箭壶，左手握一张铁胎弯弓；侧身挺立，持弓手臂前伸，目光凝在远处。",
        "tags": ["northern song", "chinese", "archer", "officer", "silver armor", "recurve bow", "quiver"],
        "voice": {
            "timbre": "清朗干净的男中音，带少年气", "pitch": "中", "pace": "利落，不拖泥带水", "accent": "青州清风寨官话，清亮", "emotion": "自信明朗，受辱时发冷", "referenceHint": "像校场上传令的年轻武官，声音干净，带着不肯服输的劲",
            "prompt": "30-year-old Chinese male, clear bright baritone, middle pitch, light forward resonance, crisp articulation, moderate dynamic range. Moderate volume, brisk precise pace, clean clipped endings. Northern Song Qingzhou official Mandarin, clear consonants. Confident, proud, loyal, easily offended."
        },
        "details": ["the strong recurve bow", "the quiver of white-fletched arrows", "the polished silver chest armor", "the small silver headpiece", "the silver-white martial robe"],
    },
    {
        "id": "C11", "name": "杨志", "aliases": ["青面兽"], "importance": "major",
        "oneLiner": "杨家将后人，脸上一块青记，一生想凭本事复振家声，却总被命运按进泥里。",
        "gender": "男", "age": "约三十四岁", "identity": "杨家将后人，殿司制使，后落草二龙山",
        "appearance": "身材魁梧，面皮上有一块显眼的青色胎记，眉骨高，眼神郁结；常穿一领青灰战袍，外罩旧铁甲，腰悬朴刀。",
        "personality": ["刚强", "自负", "郁愤", "尽职"],
        "temperament": "不苟言笑，说话像在顶牛；喝醉后会盯着自己的手发呆。",
        "motivation": "凭一身武艺挣回杨家名声，不愿辱没先祖。",
        "arc": "东京制使→卖刀杀牛二→大名府比武→押送生辰纲失陷→二龙山落草→梁山聚义→征方腊病逝",
        "relationships": [{"name": "鲁智深", "relation": "二龙山同寨兄弟"}, {"name": "晁盖", "relation": "劫走生辰纲的对手"}, {"name": "宋江", "relation": "梁山寨主"}],
        "visual": "a sturdy Chinese man in his early thirties with a strong jaw, high brow ridge, gloomy deep-set eyes and a large blue-grey birthmark covering part of his right cheek; hair tied in a plain topknot under a dark cloth wrap; wearing a faded blue-grey martial robe under worn iron armor, a broad saber at his belt; shoulders squared, one hand resting on the saber pommel, mouth set tight",
        "promptLocal": "北宋末年，约三十四岁的中国男子，身材魁梧，下颌方正，眉骨高，眼神郁结，右颊有一块显眼的青灰色胎记；头发束成素髻，外裹深色布巾，身穿洗旧的青灰战袍，外罩旧铁甲，腰悬朴刀；双肩绷直，一手按住刀柄，嘴唇紧抿。",
        "tags": ["northern song", "chinese", "descendant of general", "birthmark", "blue-grey robe", "old armor", "saber"],
        "voice": {
            "timbre": "沉郁偏硬的男中音，略带鼻音", "pitch": "中低", "pace": "慢，句子像压着石头", "accent": "东京汴梁官话，咬字偏重", "emotion": "郁愤不甘，偶尔疲惫", "referenceHint": "像家道中落的将门之后，说话总像在跟人较劲",
            "prompt": "34-year-old Chinese male, dark stiff baritone, low-mid pitch, slight nasal resonance, heavy chest support, narrow dynamic range. Moderate-low volume, slow pressured pace, hard downward endings. Northern Song capital Mandarin, heavy consonants. Brooding, proud, resentful of failure."
        },
        "details": ["the blue-grey birthmark on the right cheek", "the worn iron armor", "the broad saber", "the dark cloth head wrap", "the tight-set mouth"],
    },
    {
        "id": "C12", "name": "张顺", "aliases": ["浪里白条"], "importance": "major",
        "oneLiner": "浔阳江里翻白浪，水下功夫无人能及，最后把命留在了涌金门。",
        "gender": "男", "age": "约二十六岁", "identity": "浔阳江渔户，梁山水军头领",
        "appearance": "身材精瘦，皮肤白净，水性极好；常穿一件紧身鱼皮水靠，腰系革带，腰插分水峨眉刺。",
        "personality": ["灵巧", "好胜", "义气", "机敏"],
        "temperament": "在水里比在岸上自在；爱跟人打赌，笑起来露出一口白牙。",
        "motivation": "护住江上兄弟，在梁山泊水军里闯出名号。",
        "arc": "浔阳江渔户→斗李逵→江州劫法场→活捉黄文炳→三败高俅→征方腊夜探涌金门→中箭身亡",
        "relationships": [{"name": "李逵", "relation": "浔阳江上不打不相识的兄弟"}, {"name": "宋江", "relation": "敬重的哥哥"}, {"name": "安道全", "relation": "曾替他求医的同伴"}],
        "visual": "a lean wiry Chinese man in his mid-twenties with pale smooth skin, sharp bright eyes, a narrow jaw and wet black hair slicked back into a short tail; wearing a close-fitting dark grey fish-skin diving suit with a wide leather belt, two short steel prongs tucked at his waist; standing with one hand on his hip, weight light on his toes as if ready to dive",
        "promptLocal": "北宋末年，约二十六岁的中国男子，身材精瘦结实，皮肤白净，眼神机灵，下颌窄削；湿黑头发向后梳成短辫，身穿紧身深灰鱼皮水靠，腰束宽皮带，腰间插两根短钢刺；单手叉腰，重心落在前脚掌，像随时要扎进水里。",
        "tags": ["northern song", "chinese", "swimmer", "naval fighter", "fish-skin suit", "steel prongs", "lean"],
        "voice": {
            "timbre": "轻亮利落的男高音，带水汽般的清透", "pitch": "中高", "pace": "快，带笑音", "accent": "江西浔阳江渔户口音，软尾音", "emotion": "活泼好胜，重义时认真", "referenceHint": "像江边撑船的年轻渔户，说话带笑，一较劲就停不下来",
            "prompt": "26-year-old Chinese male, light bright tenor, mid-high pitch, clear forward resonance, agile articulation, moderate dynamic range. Moderate volume, quick lively pace, bouncing rising endings. Northern Song Jiangxi river accent, softened final syllables. Playful, competitive, warm-hearted."
        },
        "details": ["the two short steel prongs", "the grey fish-skin diving suit", "the wide leather belt", "the wet slicked-back hair", "the white teeth in a quick grin"],
    },
    {
        "id": "C13", "name": "石秀", "aliases": ["拼命三郎"], "importance": "major",
        "oneLiner": "蓟州街头的卖柴汉，路见不平就敢拔刀，探路劫法场从不惜命。",
        "gender": "男", "age": "约二十五岁", "identity": "金陵流落蓟州的卖柴汉，梁山步军头领",
        "appearance": "身材精悍，面皮微黑，眉浓眼利，颧骨突出；常穿一件短褐，腰束麻绳，小腿打绑，背插一把尖刀。",
        "personality": ["果决", "精细", "刚烈", "孤勇"],
        "temperament": "话不多，眼睛却一直在看；认准的事，别人越劝越要干。",
        "motivation": "报答杨雄的知遇之恩，在梁山挣一份堂堂正正的兄弟情。",
        "arc": "蓟州卖柴→与杨雄结义→智杀裴如海→探祝家庄盘陀路→劫大名府法场→征方腊阵亡",
        "relationships": [{"name": "杨雄", "relation": "结义兄长"}, {"name": "时迁", "relation": "祝家店同行伙伴"}, {"name": "卢俊义", "relation": "曾独身跳楼相救的人"}],
        "visual": "a compact muscular Chinese man in his mid-twenties with tanned weathered skin, high cheekbones, thick eyebrows and sharp alert eyes; hair roughly tied back with a strip of cloth; wearing a short undyed hemp tunic with a rope belt, wrapped shins, cloth shoes and a narrow dagger sheathed at his back; standing very still, arms loose, eyes scanning sideways",
        "promptLocal": "北宋末年，约二十五岁的中国男子，身材精悍结实，面皮微黑粗糙，颧骨突出，浓眉利眼；头发用布条粗粗束在脑后，身穿未染色的粗麻短褐，腰束麻绳，小腿缠布，脚穿布鞋，背后插一把窄尖刀；站得笔直不动，双臂自然垂着，目光向侧方扫视。",
        "tags": ["northern song", "chinese", "woodcutter", "scout", "hemp tunic", "dagger", "alert"],
        "voice": {
            "timbre": "干硬结实的男中音，带一点沙砾感", "pitch": "中", "pace": "短促，惜字如金", "accent": "金陵一带口音，混着蓟州土音", "emotion": "冷静克制，发狠时极低", "referenceHint": "像常年走山路的卖柴汉，话少，开口就落在点子上",
            "prompt": "25-year-old Chinese male, dry firm baritone, middle pitch, gritty midrange texture, compact chest support, narrow dynamic range. Low-moderate volume, terse clipped pace, flat falling endings. Mixed Jinling and Jizhou regional accent, clipped consonants. Watchful, resolute, quietly intense."
        },
        "details": ["the narrow back dagger", "the undyed hemp tunic", "the rope belt", "the cloth-wrapped shins", "the scanning sideways glance"],
    },
    {
        "id": "C14", "name": "孙二娘", "aliases": ["母夜叉"], "importance": "major",
        "oneLiner": "十字坡黑店老板娘，笑里藏刀，却把最要紧的戒刀和退路给了武松。",
        "gender": "女", "age": "约三十岁", "identity": "孟州道十字坡酒店老板娘",
        "appearance": "身材丰壮，眉粗眼大，面皮微黄，鬓边插一朵野花；常穿一领大红抹胸外罩青布衫，腰系围裙，手戴铜镯。",
        "personality": ["泼辣", "精明", "狠辣", "讲义气"],
        "temperament": "笑声爽朗，手里的刀却不停；看人先看包裹，再看腰腿。",
        "motivation": "守住十字坡的买卖，也护住丈夫张青与投奔的江湖兄弟。",
        "arc": "十字坡开店→识破武松→结义赠刀→上二龙山→归梁山→征方腊阵亡",
        "relationships": [{"name": "张青", "relation": "丈夫与搭档"}, {"name": "武松", "relation": "结义兄弟，赠他行者装与戒刀"}, {"name": "鲁智深", "relation": "二龙山旧识"}],
        "visual": "a sturdy Chinese woman around thirty with a broad healthy face, thick eyebrows, large bold eyes, sun-touched skin and a small wildflower tucked beside her bun; wearing a faded crimson wrap over a teal cotton jacket, a stained dark apron at her waist and thick copper bracelets on both wrists; one hand resting on her hip, the other holding a cleaver loosely, a wide hospitable grin on her face",
        "promptLocal": "北宋末年，约三十岁的中国女子，身材丰壮，面庞饱满，眉粗眼大，肤色微黄，鬓边簪一朵野花；身穿褪色大红抹胸，外罩青布衫，腰系一条旧围裙，双腕戴粗铜镯；一手叉腰，一手松松提着菜刀，脸上挂着爽利热情的笑。",
        "tags": ["northern song", "chinese", "innkeeper", "cleaver", "red wrap", "teal jacket", "sturdy"],
        "voice": {
            "timbre": "响亮泼辣的女中音，带一点沙哑", "pitch": "中", "pace": "快人快语，连珠炮", "accent": "孟州道一带北方口音，尾音上扬", "emotion": "热络爽利，翻脸时阴冷", "referenceHint": "像路边酒肆里招呼客人的老板娘，嗓门亮，算盘精",
            "prompt": "30-year-old Chinese female, bold ringing contralto, middle pitch, slightly husky texture, strong chest projection, wide dynamic range. High volume, rapid teasing pace, sharp rising endings. Northern Song Mengzhou roadside accent, open vowels. Hearty, shrewd, quick to laugh and quick to threaten."
        },
        "details": ["the worn iron cleaver", "the faded crimson wrap", "the small wildflower by her bun", "the thick copper bracelets", "the stained apron strings"],
    },
    {
        "id": "C15", "name": "呼延灼", "aliases": ["双鞭"], "importance": "major",
        "oneLiner": "开国名将之后，双鞭打遍梁山，兵败被擒后反成了梁山最硬的降将。",
        "gender": "男", "age": "约四十岁", "identity": "汝宁郡都统制，连环马主帅",
        "appearance": "身材高大，面方口阔，虎目浓眉，一部钢髯；常穿一领乌金甲，头戴凤翅盔，腰悬双鞭。",
        "personality": ["刚猛", "骄傲", "重诺", "威严"],
        "temperament": "行军打仗一板一眼，被擒后不卑不亢；说话像敲铁，落地有声。",
        "motivation": "为朝廷建功，不辱没呼延家将门之名；归顺后也要在战场上报知遇之恩。",
        "arc": "汝宁都统制→连环马征梁山→兵败青州→被擒归顺→征辽力擒番将→征方腊后阵亡",
        "relationships": [{"name": "高俅", "relation": "举荐他出征的权臣"}, {"name": "宋江", "relation": "擒而又释的梁山寨主"}, {"name": "关胜", "relation": "同列梁山降将"}],
        "visual": "a tall heavily built Chinese man around forty with a square face, broad jaw, thick tiger-like eyebrows, deep-set eyes and a coarse steel-grey beard; wearing black-gold lamellar armor with a winged helmet, a pair of heavy iron whips hanging at his waist; standing rigidly at attention, shoulders thrown back, one hand resting on a whip handle",
        "promptLocal": "北宋末年，约四十岁的中国男子，身材高大魁梧，面方口阔，浓眉虎目，一部钢灰色硬髯；头戴凤翅盔，身穿乌金鳞甲，腰悬一对沉重铁鞭；站姿笔挺，双肩后展，一手按住鞭柄，神情威严。",
        "tags": ["northern song", "chinese", "general", "double whips", "black-gold armor", "winged helmet", "grey beard"],
        "voice": {
            "timbre": "浑厚刚硬的男低音，像铁甲摩擦", "pitch": "低", "pace": "沉缓，一字一钉", "accent": "汴梁官话，带将门口音", "emotion": "威严克制，败后更沉", "referenceHint": "像军帐里点将的老将，声音不大，帐外都听得清",
            "prompt": "40-year-old Chinese male, deep iron-hard bass, low pitch, dark chest resonance, firm glottal stops, controlled dynamic range. Moderate volume, slow deliberate pace, heavy falling endings. Northern Song capital military Mandarin, clipped formal consonants. Stern, proud, disciplined."
        },
        "details": ["the pair of heavy iron whips", "the black-gold lamellar armor", "the winged helmet", "the steel-grey beard", "the rigid shoulder line"],
    },
    {
        "id": "C16", "name": "高俅", "aliases": ["高太尉"], "importance": "supporting",
        "oneLiner": "从浮浪破落户爬到殿帅府太尉，一张笑脸下面全是记仇的账。",
        "gender": "男", "age": "约五十岁", "identity": "殿帅府太尉，权臣",
        "appearance": "身材中等，面皮白净，细目长须，嘴角常挂三分笑；常穿紫罗圆领官袍，腰系金带，头戴长翅乌纱帽，手持玉笏。",
        "personality": ["谄上欺下", "记仇", "贪婪", "谨慎"],
        "temperament": "对上官弯腰赔笑，转身就沉下脸；算计时用玉笏轻轻敲掌心。",
        "motivation": "保住权势富贵，把所有看不起他的人踩在脚下。",
        "arc": "浮浪破落户→殿帅府太尉→陷害王进林冲→三征梁山兵败被擒→回京弄权→以御赐毒酒害宋江",
        "relationships": [{"name": "林冲", "relation": "被他设计陷害的禁军教头"}, {"name": "宋江", "relation": "被他利用又忌惮的梁山之主"}, {"name": "童贯", "relation": "同朝权宦"}],
        "visual": "a well-fed Chinese official around fifty with a smooth pale face, narrow calculating eyes, thin drooping mustache and a fixed pleasant smile; wearing an ornate purple round-collar court robe with a gold belt, a long-winged black gauze official hat and a jade tablet in his hand; shoulders slightly bowed, head tilted, eyes sliding sideways",
        "promptLocal": "北宋末年，约五十岁的中国男子，保养得宜，面皮白净，细目长须，嘴角挂着习惯性的笑意；头戴长翅乌纱帽，身穿紫色圆领官袍，腰系金带，手持玉笏；双肩微躬，头略低，眼珠却向旁边斜瞟。",
        "tags": ["northern song", "chinese", "court official", "purple robe", "gold belt", "jade tablet", "middle-aged"],
        "voice": {
            "timbre": "圆滑偏亮的男中音，尾音发腻", "pitch": "中", "pace": "慢条斯理，爱打官腔", "accent": "东京汴梁官话，刻意柔和", "emotion": "和气里藏着冷意", "referenceHint": "像官场里笑面迎人的老吏，越客气越让人后背发凉",
            "prompt": "50-year-old Chinese male, smooth oily baritone, middle pitch, light nasal resonance, controlled narrow dynamic range. Moderate volume, leisurely official pace, drawn-out falling endings. Northern Song capital court Mandarin, artificially softened consonants. Smiling, calculating, quietly menacing."
        },
        "details": ["the jade tablet", "the long-winged black official hat", "the gold belt", "the thin drooping mustache", "the sideways sliding glance"],
    },
    {
        "id": "C17", "name": "王伦", "aliases": ["白衣秀士"], "importance": "supporting",
        "oneLiner": "落第秀才占了梁山，心胸比水泊还窄，最终被林冲一刀了结。",
        "gender": "男", "age": "约四十岁", "identity": "梁山泊首任寨主，落第秀才",
        "appearance": "身材清瘦，面容白净，三绺长须，眼神闪烁；常穿一袭白袍，头戴方巾，手摇折扇。",
        "personality": ["忌贤妒能", "多疑", "虚荣", "怯懦"],
        "temperament": "说话文绉绉，遇到强人就往后退半步；对下属却爱摆寨主架子。",
        "motivation": "守住梁山这一亩三分地，不让本事大的人抢了自己的位子。",
        "arc": "落第秀才→梁山首任寨主→拒纳林冲→拒纳晁盖→被林冲火并",
        "relationships": [{"name": "林冲", "relation": "被他百般刁难的上山者"}, {"name": "晁盖", "relation": "被他拒之门外的七星之首"}, {"name": "杜迁", "relation": "梁山旧部"}],
        "visual": "a thin pale Chinese scholar around forty with a narrow face, shifty light-brown eyes, a sparse three-strand beard and a weak chin; wearing a clean but cheap white scholar's robe, a square black headcloth and carrying a folded paper fan; one shoulder drawn back, fan half-raised near his chest, a forced smile",
        "promptLocal": "北宋末年，约四十岁的中国男子，身形清瘦，面容白净，下巴微削，三绺稀疏长须，眼神游移；头戴黑色方巾，身穿一件干净却廉价的白色长袍，手持一把收拢的纸折扇；一侧肩膀向后缩，扇子半举在胸前，笑意勉强。",
        "tags": ["northern song", "chinese", "failed scholar", "white robe", "square headcloth", "folded fan", "thin"],
        "voice": {
            "timbre": "偏细偏虚的男中音，底气不足", "pitch": "中", "pace": "慢，爱拿腔拿调", "accent": "山东落第书生口音，咬文嚼字", "emotion": "故作从容，心虚时发紧", "referenceHint": "像村塾里落第的先生，酸气重，遇事第一反应是往后躲",
            "prompt": "40-year-old Chinese male, thin reedy baritone, middle pitch, weak breath support, slightly nasal, narrow dynamic range. Low-moderate volume, affected slow pace, overly precise endings. Northern Song Shandong bookish accent, clipped pedantic consonants. Pretentious, anxious, easily threatened."
        },
        "details": ["the folded paper fan", "the square black headcloth", "the cheap white scholar's robe", "the sparse three-strand beard", "the half-raised defensive shoulder"],
    },
    {
        "id": "C18", "name": "潘金莲", "aliases": ["潘氏"], "importance": "supporting",
        "oneLiner": "帘下失手一竿，挑出阳谷县一场命案。",
        "gender": "女", "age": "约二十五岁", "identity": "武大郎之妻",
        "appearance": "容貌娇艳，眉眼含波，皮肤白腻；常穿一领桃红小袄，下系素白裙，鬓边簪一朵绢花。",
        "personality": ["伶俐", "虚荣", "不甘", "狠毒"],
        "temperament": "说话软中带刺，眼风先扫人；被逼急了，手比嘴更快。",
        "motivation": "不甘心跟着矮小懦弱的丈夫过一辈子，想抓住一个能带她往上走的人。",
        "arc": "张大户婢女→嫁武大郎→帘下遇西门庆→毒杀亲夫→武松灵前复仇",
        "relationships": [{"name": "武大郎", "relation": "丈夫"}, {"name": "西门庆", "relation": "私通对象"}, {"name": "武松", "relation": "最终向她讨命的小叔"}],
        "visual": "a pretty Chinese woman in her mid-twenties with a soft oval face, long arched eyebrows, liquid dark eyes, pale skin and a small red mouth; hair coiled in a glossy bun with a pink silk flower; wearing a peach-pink padded jacket over a white skirt, a narrow embroidered apron; one hand lifting a door curtain, head turned back over her shoulder with a coy half-smile",
        "promptLocal": "北宋末年，约二十五岁的中国女子，鹅蛋脸，眉细而弯，眼波流转，皮肤白腻，唇色嫣红；黑发挽成油亮的髻，鬓边簪一朵粉色绢花；身穿桃红小袄，下系素白裙，腰前垂一条绣花窄围裙；一手掀起门帘，回头半笑，眼风斜斜扫来。",
        "tags": ["northern song", "chinese", "young woman", "pink jacket", "white skirt", "silk flower", "doorway"],
        "voice": {
            "timbre": "柔媚偏亮的女中音，尾音带钩", "pitch": "中高", "pace": "慢时婉转，急时尖利", "accent": "阳谷县一带北方口音，软硬夹半", "emotion": "娇嗔里藏着怨气", "referenceHint": "像临街小户里会说话的新媳妇，声音甜，翻脸也快",
            "prompt": "25-year-old Chinese female, sweet bright mezzo-soprano, mid-high pitch, light throaty edge, moderate breathiness, narrow dynamic range. Moderate-low volume, lilting slow pace turning sharp when pressed, curling phrase endings. Northern Song Yanggu regional accent, softened but pointed consonants. Coquettish, restless, resentful."
        },
        "details": ["the pink silk flower", "the peach padded jacket", "the embroidered narrow apron", "the lifted door curtain", "the coy over-the-shoulder glance"],
    },
    {
        "id": "C19", "name": "西门庆", "aliases": ["西门大官人"], "importance": "supporting",
        "oneLiner": "阳谷县生药铺东家，有钱有势，惯用银子和脚头摆平一切。",
        "gender": "男", "age": "约三十二岁", "identity": "阳谷县生药铺东家，地方恶霸",
        "appearance": "身材高大，面皮白净，眉目风流，衣着讲究；常穿一领酱色绸袍，腰系丝带，手持洒金折扇。",
        "personality": ["风流", "霸道", "精明", "好色"],
        "temperament": "开口先笑，出手阔绰；被扫了面子，笑意还在，脚已经抬起来了。",
        "motivation": "银子开路，权势撑腰，把看上的东西都弄到手。",
        "arc": "阳谷县药铺东家→勾搭潘金莲→踢伤武大郎→武松斗杀于狮子楼",
        "relationships": [{"name": "潘金莲", "relation": "勾搭成奸的对象"}, {"name": "王婆", "relation": "替他牵线的媒婆"}, {"name": "武松", "relation": "最终在狮子楼取他性命的都头"}],
        "visual": "a tall well-groomed Chinese man in his early thirties with a fair handsome face, long narrow eyes, thin arched eyebrows and a neatly trimmed mustache; wearing a rich sauce-brown silk robe with a patterned sash, a gold thumb ring and carrying a gilt folding fan; weight on one hip, fan tapping his palm, a lazy self-satisfied smile",
        "promptLocal": "北宋末年，约三十二岁的中国男子，身材高大，面皮白净，眉目风流，唇上两撇修整过的细须；身穿酱色绸袍，腰系花纹丝带，拇指戴一枚金扳指，手里摇着一把洒金折扇；重心压在一侧胯上，扇子轻敲掌心，笑得慵懒自得。",
        "tags": ["northern song", "chinese", "merchant", "local bully", "brown silk robe", "gilt fan", "gold ring"],
        "voice": {
            "timbre": "油亮浮滑的男中音，尾音上挑", "pitch": "中", "pace": "慢悠悠，带笑腔", "accent": "阳谷县市井口音，软滑", "emotion": "轻佻得意，发狠时仍带笑", "referenceHint": "像药铺柜台后摇扇子的东家，声音带着银钱味",
            "prompt": "32-year-old Chinese male, slick buoyant baritone, middle pitch, oily forward resonance, loose breathy tone, moderate dynamic range. Moderate volume, lazy drawling pace, rising teasing endings. Northern Song Yanggu market accent, smooth consonants. Smug, flirtatious, casually cruel."
        },
        "details": ["the gilt folding fan", "the gold thumb ring", "the sauce-brown silk robe", "the patterned sash", "the thin trimmed mustache"],
    },
    {
        "id": "C20", "name": "蒋门神", "aliases": ["蒋忠"], "importance": "supporting",
        "oneLiner": "快活林一霸，身材九尺，被醉酒的武松一脚踢翻在酒缸边。",
        "gender": "男", "age": "约三十五岁", "identity": "快活林恶霸，蒋忠",
        "appearance": "身长九尺，虎背熊腰，面圆耳大，一脸横肉；常穿一领酱红短打，敞怀露胸，腰束宽板带。",
        "personality": ["凶横", "好色", "欺软怕硬", "粗莽"],
        "temperament": "走路横着晃，开口先骂；遇到硬手，眼珠先往门口瞟。",
        "motivation": "霸住快活林的酒肆赌坊，谁不服就打到服。",
        "arc": "快活林恶霸→夺施恩产业→被武松醉打→勾结张都监→鸳鸯楼被杀",
        "relationships": [{"name": "武松", "relation": "醉打他的行者"}, {"name": "施恩", "relation": "被他夺了快活林的旧主"}, {"name": "张都监", "relation": "背后靠山"}],
        "visual": "a hulking Chinese man around thirty-five with a huge barrel torso, round fleshy face, thick neck, small cruel eyes and a bristling black beard; wearing a sauce-red short tunic open at the chest, a wide studded leather belt and heavy wrist wraps; standing with legs wide, arms crossed, chin thrust out in a bullying scowl",
        "promptLocal": "北宋末年，约三十五岁的中国男子，身长九尺，虎背熊腰，面圆耳大，脖子粗壮，小眼凶横，满脸横肉与短黑须；身穿酱红短打，胸口敞开，腰束镶钉宽皮带，双腕缠厚布；双腿叉开站立，双臂抱胸，下巴前顶，一脸蛮横。",
        "tags": ["northern song", "chinese", "bully", "huge build", "sauce-red tunic", "studded belt", "bearded"],
        "voice": {
            "timbre": "粗瓮的男低音，喉音重", "pitch": "低", "pace": "慢而横，爱拖长音", "accent": "孟州道市井口音，土音重", "emotion": "蛮横嚣张，挨打后发虚", "referenceHint": "像酒肆里拍桌子的恶霸，嗓门粗，话里总带着威胁",
            "prompt": "35-year-old Chinese male, coarse booming bass, low pitch, heavy throaty resonance, thick projection, wide dynamic range. High volume, slow swaggering pace, drawn-out threatening endings. Northern Song Mengzhou market accent, heavy rural vowels. Bullying, arrogant, cowardly underneath."
        },
        "details": ["the wide studded belt", "the sauce-red open tunic", "the thick wrist wraps", "the fleshy round face", "the crossed heavy arms"],
    },
    {
        "id": "C21", "name": "黄文炳", "aliases": ["黄蜂刺"], "importance": "supporting",
        "oneLiner": "无为军通判，一双细眼专盯别人诗里的反字，靠告密往上爬。",
        "gender": "男", "age": "约四十岁", "identity": "无为军通判，告密者",
        "appearance": "身材瘦小，面皮青白，鼠目鹰鼻，留两撇鼠须；常穿一领青色官袍，头戴乌纱，袖中总藏着抄录的纸片。",
        "personality": ["阴险", "钻营", "多疑", "记恨"],
        "temperament": "说话轻声细语，眼睛却四下乱转；走路贴着墙根，生怕别人看不见他的小心。",
        "motivation": "抓住别人的把柄，换上官场升迁的筹码。",
        "arc": "无为军通判→抄反诗告密→识破戴宗假信→江州害宋江→被张顺活捉→梁山处死",
        "relationships": [{"name": "宋江", "relation": "被他告密下狱的囚徒"}, {"name": "戴宗", "relation": "被他识破假信的人"}, {"name": "蔡九知府", "relation": "他攀附的上司"}],
        "visual": "a small thin Chinese official around forty with a narrow sallow face, shifty rat-like eyes, a hooked nose and two thin rat-tail mustaches; wearing a faded teal official robe, a black gauze cap and carrying a folded paper tucked in his sleeve; stooped forward, head craning, one hand half-hidden in the sleeve",
        "promptLocal": "北宋末年，约四十岁的中国男子，身材瘦小，面皮青白，窄脸，鼠目乱转，鹰钩鼻，唇上两撇鼠须；头戴黑纱帽，身穿洗旧的青色官袍，袖中露出半截折起的纸片；上身前倾，脖子前探，一手半藏在袖里。",
        "tags": ["northern song", "chinese", "petty official", "informant", "teal robe", "thin mustache", "stooped"],
        "voice": {
            "timbre": "尖细发紧的男中音，气声偏多", "pitch": "中高", "pace": "快而碎，像在嘀咕", "accent": "江南无为军一带官话，尖细", "emotion": "阴恻恻，得意时更轻", "referenceHint": "像衙门后堂里专挑错处的师爷，声音不大，字字往人软肋上戳",
            "prompt": "40-year-old Chinese male, thin pinched baritone, mid-high pitch, breathy reedy texture, weak chest support, narrow dynamic range. Low volume, quick fussy pace, clipped hissing endings. Northern Song Jiangnan official accent, sharp sibilants. Sneaky, resentful, quietly gleeful."
        },
        "details": ["the folded paper in his sleeve", "the black gauze cap", "the teal official robe", "the two rat-tail mustaches", "the half-hidden hand"],
    },
    {
        "id": "C22", "name": "童贯", "aliases": ["童枢密"], "importance": "supporting",
        "oneLiner": "枢密使，率大军征梁山，两场大败仍稳坐高位，是朝廷体面的反面。",
        "gender": "男", "age": "约五十岁", "identity": "枢密使，征梁山主帅",
        "appearance": "身形高大，面白无须，眉目阴沉；常穿大红蟒袍，外罩金甲，头戴帅盔，腰悬宝剑。",
        "personality": ["傲慢", "贪功", "阴狠", "怯战"],
        "temperament": "架子极大，说话拖着长音；真到阵前，先看退路再看敌阵。",
        "motivation": "借征剿梁山立威固宠，绝不让别人抢了功劳。",
        "arc": "枢密使→率军征梁山→两赢童贯大败→回京弄权→征方腊后仍居高位",
        "relationships": [{"name": "高俅", "relation": "同朝权臣"}, {"name": "宋江", "relation": "击败他的梁山之主"}, {"name": "徽宗", "relation": "他侍奉的皇帝"}],
        "visual": "a tall heavy-set Chinese eunuch official around fifty with a smooth beardless face, heavy eyelids, thin arched eyebrows and a cold downturned mouth; wearing a crimson dragon-patterned robe under gilded armor, a general's helmet and a jeweled sword at his waist; standing with feet apart, chin raised, hands clasped behind his back",
        "promptLocal": "北宋末年，约五十岁的中国男子，身形高大，面皮白净无须，眼皮厚重，细眉上挑，嘴角下压，神情阴冷；头戴帅盔，身穿大红蟒纹袍，外罩镀金甲，腰悬镶玉宝剑；双脚分开，下巴高抬，双手负在身后。",
        "tags": ["northern song", "chinese", "court general", "eunuch official", "red robe", "gilded armor", "helmet"],
        "voice": {
            "timbre": "偏阴柔的低男中音，尾音拖长", "pitch": "中低", "pace": "慢，官腔十足", "accent": "东京汴梁宫廷官话，咬字做作", "emotion": "傲慢阴沉，败后强撑", "referenceHint": "像宫里发号施令的大太监，声音不高却拖得很长，听着就让人低头",
            "prompt": "50-year-old Chinese male, dark smooth baritone with a soft effeminate edge, low-mid pitch, rounded nasal resonance, restrained dynamic range. Moderate volume, slow pompous pace, elongated falling endings. Northern Song capital court Mandarin, affected precise consonants. Arrogant, cold, brittle under pressure."
        },
        "details": ["the gilded armor", "the general's helmet", "the jeweled sword", "the crimson dragon robe", "the smooth beardless jaw"],
    },
    {
        "id": "C23", "name": "高廉", "aliases": ["高知府"], "importance": "supporting",
        "oneLiner": "高唐州知府，仗着高俅势焰害柴进，又会呼风唤雨的妖法。",
        "gender": "男", "age": "约四十五岁", "identity": "高唐州知府，妖术官员",
        "appearance": "面皮青灰，三角眼，尖下巴，留一绺山羊须；常穿一领暗紫官袍，外披八卦法衣，手持桃木剑。",
        "personality": ["阴狠", "狂妄", "迷信", "胆怯"],
        "temperament": "人前摆知府威风，斗法时念念有词；法一破，腿先软了。",
        "motivation": "借高俅之势压榨地方，又靠妖术保住官位与性命。",
        "arc": "高唐州知府→害柴进入狱→妖法困宋江→公孙胜破法→城破被杀",
        "relationships": [{"name": "高俅", "relation": "他的朝中靠山"}, {"name": "柴进", "relation": "被他下狱的皇族后裔"}, {"name": "公孙胜", "relation": "破他妖法的梁山道士"}],
        "visual": "a gaunt Chinese official around forty-five with a greyish sallow face, triangular eyes, a pointed chin and a single tuft of goat beard; wearing a dark purple official robe under a patched eight-trigram ritual vest, holding a peach-wood sword in his right hand; hunched slightly, left hand raised in a ritual gesture, lips parted as if chanting",
        "promptLocal": "北宋末年，约四十五岁的中国男子，面容青灰消瘦，三角眼，尖下巴，留一绺山羊须；身穿暗紫官袍，外披一件旧八卦法衣，右手持桃木剑；身体微驼，左手掐诀抬起，嘴唇微张，像在念咒。",
        "tags": ["northern song", "chinese", "magistrate", "ritual sword", "purple robe", "eight trigrams", "goatee"],
        "voice": {
            "timbre": "阴冷发飘的男中音，带鼻音", "pitch": "中", "pace": "念咒时快，训人时慢", "accent": "高唐州一带官话，尾音发尖", "emotion": "阴沉自得，破法后惊恐", "referenceHint": "像地方上装神弄鬼的官老爷，声音忽高忽低，底气并不真足",
            "prompt": "45-year-old Chinese male, cold reedy baritone, middle pitch, nasal resonance, unstable breath support, moderate dynamic range. Moderate volume, alternating rapid muttered phrases and slow pompous syllables, sharp falling endings. Northern Song Gaotang official accent, thin consonants. Sinister, self-important, secretly fearful."
        },
        "details": ["the peach-wood ritual sword", "the patched eight-trigram vest", "the dark purple official robe", "the single goat beard", "the raised ritual hand"],
    },
    {
        "id": "C24", "name": "方腊", "aliases": ["圣公"], "importance": "supporting",
        "oneLiner": "江南起义首领，据清溪洞称王，是梁山招安后最惨烈的一战。",
        "gender": "男", "age": "约四十五岁", "identity": "江南起义领袖，称圣公",
        "appearance": "身材魁梧，面方口阔，浓眉如刀，一部黑髯；常穿明黄战袍，外罩铜甲，头戴金冠，手持长槊。",
        "personality": ["雄猜", "刚猛", "多疑", "倔强"],
        "temperament": "话不多，眼神压人；败局已定时仍挺直腰杆，不肯低头。",
        "motivation": "在江南打出一片自己的天下，不向朝廷俯首。",
        "arc": "江南起事→据清溪洞称王→润州杭州血战→乌龙岭失守→清溪洞被擒→押赴东京处死",
        "relationships": [{"name": "宋江", "relation": "率梁山军征讨他的对手"}, {"name": "方天定", "relation": "守杭州的部将"}, {"name": "邓元觉", "relation": "国师，乌龙岭守将"}],
        "visual": "a powerful Chinese man around forty-five with a broad square face, heavy knife-like eyebrows, a wide mouth and a thick black beard; wearing a bright yellow war robe under bronze scale armor, a simple gold crown and a long lance held upright in his right hand; standing with legs braced, shoulders broad, eyes narrowed in defiance",
        "promptLocal": "北宋末年，约四十五岁的中国男子，身材魁梧，面方口阔，浓眉如刀，一部黑髯；头戴简素金冠，身穿明黄战袍，外罩铜鳞甲，右手将一杆长槊竖握在身侧；双腿稳稳叉开，双肩宽阔，眯眼逼视前方。",
        "tags": ["northern song", "chinese", "rebel king", "long lance", "yellow robe", "bronze armor", "black beard"],
        "voice": {
            "timbre": "粗重沉雄的男低音，带金属般的亮芯", "pitch": "低", "pace": "慢而有力，掷地有声", "accent": "江南清溪一带口音，硬朗", "emotion": "冷硬倔强，败时更沉", "referenceHint": "像占山称王的枭雄，说话不多，每个字都像砸在地上",
            "prompt": "45-year-old Chinese male, heavy resonant bass with a hard metallic core, low pitch, deep chest support, controlled wide dynamic range. Moderate volume, slow forceful pace, hard final stress. Northern Song Jiangnan rebel accent, firm consonants. Defiant, suspicious, unyielding."
        },
        "details": ["the long lance", "the simple gold crown", "the bright yellow war robe", "the bronze scale armor", "the knife-like eyebrows"],
    },
    {
        "id": "C25", "name": "洪太尉", "aliases": ["洪信"], "importance": "supporting",
        "oneLiner": "奉旨上龙虎山祈禳，一意孤行强开伏魔殿，放走一百单八魔君。",
        "gender": "男", "age": "约五十岁", "identity": "殿前太尉，钦差",
        "appearance": "身材微胖，面皮白净，眉眼间带着官气；常穿一领大红官袍，头戴乌纱，手持圣旨。",
        "personality": ["刚愎", "傲慢", "怕鬼", "好功"],
        "temperament": "对下颐指气使，听见殿里有动静又立刻缩脖子；嘴上从不认错。",
        "motivation": "办成钦差差事，在皇帝面前露脸，不肯被道士扫了威风。",
        "arc": "殿前太尉→奉旨上龙虎山→强开伏魔殿→误走一百单八魔君→回京复命",
        "relationships": [{"name": "张天师", "relation": "他上山寻访的真人"}, {"name": "住持真人", "relation": "苦劝他的道观住持"}],
        "visual": "a stout middle-aged Chinese official around fifty with a round pale face, soft jaw, small anxious eyes and a thin mustache; wearing a bright red official robe with a broad dark belt, a black gauze cap and holding an imperial edict scroll in both hands; chest puffed out, head turned slightly toward a dark doorway, eyes uneasy",
        "promptLocal": "北宋末年，约五十岁的中国男子，身材微胖，圆脸白净，下颌松软，小眼带着不安，唇上两撇细须；头戴乌纱帽，身穿大红官袍，腰束宽暗带，双手捧一卷明黄圣旨；胸口挺起，头却微微转向一旁幽暗的门洞，眼神发虚。",
        "tags": ["northern song", "chinese", "imperial envoy", "red robe", "edict scroll", "black gauze cap", "stout"],
        "voice": {
            "timbre": "偏亮发虚的男中音，官腔重", "pitch": "中", "pace": "训人时快，心虚时打结", "accent": "东京汴梁官话，尾音上扬", "emotion": "傲慢强撑，胆怯时发颤", "referenceHint": "像宫里派出来的钦差，架子端得足，遇到怪事第一个变脸",
            "prompt": "50-year-old Chinese male, bright thin baritone, middle pitch, nasal official resonance, shaky breath support, narrow dynamic range. Moderate-high volume, quick commanding pace that stumbles when frightened, clipped rising endings. Northern Song capital Mandarin, affected crisp consonants. Pompous, stubborn, easily unnerved."
        },
        "details": ["the imperial edict scroll", "the bright red official robe", "the black gauze cap", "the thin mustache", "the uneasy sideways glance"],
    },
]

LAYOUT = (
    "Single character model sheet on ONE 16:9 landscape canvas, divided by thin hairline rules into three zones. "
    "LEFT ZONE, about 34% of the canvas width: one large head-and-shoulders bust portrait, front-facing, both shoulders fully visible, bottom edge cut straight, face drawn in full detail as the identity benchmark. "
    "RIGHT-TOP ZONE: three full-body orthographic views, front view, side view and back view, standing on one shared ground line, equal height, consistent head-to-body ratio and correct limb proportions. "
    "RIGHT-BOTTOM ZONE: four small isolated close-up studies arranged in one row: {details}. "
    "PROPORTIONS ARE CRITICAL: the three full-body views must stay equal in height and never be stretched or squashed; if space is tight, the detail studies give way, not the figures. "
    "ONE FACE ONLY: the three views and the detail studies must match the left bust exactly in facial features, hairstyle and expression. "
    "LIGHTING IN THE LEFT ZONE ONLY: soft directional key light from the upper left with natural falloff, ambient occlusion under the chin, in the eye sockets and where the collar meets the neck. "
    "LIGHTING IN THE RIGHT ZONES: flat even orthographic lighting, no directional key light, no cast shadows. "
    "Character: {visual}, Chinese, Northern Song dynasty, late 11th century China. "
    "Pure white background, even margins around the sheet."
)

NEGATIVE = (
    "extra fingers, fused fingers, missing fingers, deformed hands, distorted face, asymmetrical eyes, crossed eyes, "
    "duplicate person, extra limbs, bad anatomy, text, watermark, signature, modern clothing, plastic skin, waxy skin, "
    "doll-like face, dead eyes without catchlights, helmet hair, identical faces, oversmoothed skin"
)

out_chars = []
for c in CHARS:
    names = [c["name"], *c["aliases"]]
    age_en = c["voice"]["prompt"].split("-year-old", 1)[0]
    assert age_en.isdigit(), f"{c['name']} 的 voice.prompt 缺少英文年龄"
    gender_en = "female" if c["gender"] == "女" else "male"
    prompt = (
        f"A {age_en}-year-old Chinese {gender_en} from the Northern Song dynasty, late 11th century China, "
        f"{c['visual']}. Three-quarter half-body portrait, plain neutral warm-grey background, soft directional key light from the upper left and cool fill light from the right, shallow depth of field, sharp focus on the face."
    )
    prompt_local = c["promptLocal"]
    sheet = LAYOUT.format(details=", ".join(c["details"]), visual=c["visual"])
    for field_name, value in [("prompt", prompt), ("promptLocal", prompt_local), ("sheet", sheet)]:
        for n in names:
            assert n not in value, f"{c['name']} 的 image.{field_name} 出现人名/别名 {n}"
    out_chars.append({
        "id": c["id"],
        "name": c["name"],
        "aliases": c["aliases"],
        "importance": c["importance"],
        "oneLiner": c["oneLiner"],
        "persona": {
            "gender": c["gender"],
            "ageRange": c["age"],
            "identity": c["identity"],
            "appearance": c["appearance"],
            "personality": c["personality"],
            "temperament": c["temperament"],
            "motivation": c["motivation"],
            "arc": c["arc"],
            "relationships": c["relationships"],
            "evidence": [],
        },
        "image": {
            "prompt": prompt,
            "promptLocal": prompt_local,
            "negativePrompt": NEGATIVE,
            "tags": c["tags"],
            "sheet": sheet,
        },
        "voice": {
            "timbre": c["voice"]["timbre"],
            "pitch": c["voice"]["pitch"],
            "pace": c["voice"]["pace"],
            "accent": c["voice"]["accent"],
            "emotion": c["voice"]["emotion"],
            "referenceHint": c["voice"]["referenceHint"],
            "prompt": c["voice"]["prompt"],
        },
    })

cast = {"source": "水浒传", "lang": "zh", "summary": SUMMARY, "characters": out_chars}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(cast, ensure_ascii=False, indent=2), encoding="utf-8")
print("written", OUT)
print("characters", len(out_chars))
print("voice prompt max", max(len(c["voice"]["prompt"]) for c in out_chars))
