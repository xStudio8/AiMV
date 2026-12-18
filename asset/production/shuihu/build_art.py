import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent
SKILL = Path(r"C:\Users\Admin\.agents\skills\shuohao\novel-art\scripts\novel-art.mjs")
OUTLINE = ROOT / "outline" / "outline.json"
ART = ROOT / "art" / "art.json"

NEG_SCENE = "people, human figures, characters, crowds, silhouettes of people, plastic CG look, oversaturated colours, sterile showroom cleanliness, warped perspective, melted geometry, floating objects, text, watermark, signature"
NEG_PROP = "people, human figures, characters, crowds, silhouettes of people, hands, fingers, plastic CG look, oversaturated colours, warped perspective, melted geometry, floating objects, text, watermark, signature"

SURFACE_A = "Weathered, lived-in materials: chipped paint, water stains, patina on metal, worn wood grain, dust in corners and light shafts; fabric and paper props show creases and age; nothing looks factory-new. Atmospheric depth with haze or volumetric light where the space allows"
SURFACE_B = "Well-kept, actively maintained materials: sound lacquer with an even sheen, swept stone and timber, polished metal fittings, tight joinery, no peeling paint and no water staining; wear confined to the traffic a space like this really takes - thresholds, handrails, the stone directly inside a doorway. Atmospheric depth with haze or volumetric light where the space allows"

SCALE_EN = {"手持级": "handheld scale", "桌面级": "tabletop scale", "家具级": "furniture scale"}

SCENES = [
    {
        "id": "S01",
        "summary": "全剧的聚义核心：忠义堂前的青石演武场，背靠梁山主峰，前临芦苇水泊。它要容得下火并、排座次、受招安等群戏，也让水泊的雾气始终压在画面边缘，提醒这群人无路可退。",
        "anchors": [
            {"name": "忠义堂黑漆匾额", "desc": "忠义堂檐下黑底金字木匾，边角被风雨磨白，字迹仍清晰"},
            {"name": "演武场青石地", "desc": "三百步见方的青石演武场，石缝里嵌着干草与旧泥，中央被兵器磨出浅坑"},
            {"name": "水寨木桩", "desc": "演武场外沿一排打入水中的粗木桩，系着旧缆绳，桩头被湖水泡得发黑"},
            {"name": "兵器架", "desc": "场边三座木制兵器架，插着长枪、朴刀与藤牌，木架油漆剥落"},
        ],
        "lighting": [
            {"state": "晨雾水泊", "prompt": "cold dawn mist drifting in from the reed marsh, pale grey-blue light, wet stone flagstones with a faint sheen, distant mountain ridges fading into haze, low contrast"},
            {"state": "暮色聚义", "prompt": "low amber sunset behind the mountain ridge, long warm shadows across the stone terrace, dust motes in the light, lanterns just beginning to glow under the eaves"},
            {"state": "夜火", "prompt": "night, torches and braziers casting orange pools of light on the stone terrace, deep blue darkness over the marsh, smoke drifting across the hall"},
        ],
        "prompt": "Wide establishing view of the stone martial terrace before the timber hall of Liangshan stronghold, Northern Song dynasty, dark lacquered hall with a black-and-gold plaque under the eaves, three wooden weapon racks holding spears and halberds, rough wooden palisade stakes driven into the reed marsh at the edge of the terrace, distant mountain ridges, cold dawn mist drifting in from the water, wet stone flagstones, empty scene with no people",
        "sheet_main": "wide establishing view from the edge of the reed marsh looking across the stone martial terrace toward the timber hall, cold dawn mist drifting in, wet flagstones, weapon racks, wooden water-stockade stakes - the canonical look of this location",
        "right": "the black-and-gold plaque under the hall eaves with weathered corners and the rough wooden palisade stakes bound with old rope",
        "bottom": "the worn stone flagstones with grass in the joints, the three weapon racks with spears and halberds, and the damp reed-marsh edge beyond the terrace",
        "tags": ["environment sheet", "Liangshan stronghold", "marsh dawn", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S02",
        "summary": "帝国都城的门面：御街、州桥与汴河交汇的繁华街口，朱漆牌坊和樊楼飞檐压住画面。它是招安与终局的舞台，越整齐、越明亮，越显得梁山众人的归宿像一座精致的牢笼。",
        "anchors": [
            {"name": "州桥石栏", "desc": "州桥青石栏杆，栏板雕着水波纹，桥面被车马磨得发亮"},
            {"name": "樊楼飞檐", "desc": "街角三层酒楼的重檐歇山顶，朱漆檐柱与铜铃，檐下挂着素绢酒帘"},
            {"name": "御街牌坊", "desc": "跨街朱漆木牌坊，额枋彩画略有褪色，石础被行人摸得光滑"},
            {"name": "汴河柳岸", "desc": "桥下汴河岸边的老柳树，树干微倾，枝条垂到水面"},
        ],
        "lighting": [
            {"state": "清晨薄雾", "prompt": "early morning haze over the Bian River, soft pale-gold sunlight raking across the stone bridge, clean wet street stones, distant tiled roofs softening into mist"},
            {"state": "上元灯火", "prompt": "night of the Lantern Festival, rows of warm paper lanterns along the street and under the eaves, golden reflections on the canal, deep blue sky"},
            {"state": "雪后暮色", "prompt": "snow falling lightly at dusk, blue-grey ambient light, warm lamplight glowing from the wine-house windows, snow settled on roof tiles and bridge rails"},
        ],
        "prompt": "Wide establishing view of the imperial street and Zhou Bridge in Dongjing, Northern Song dynasty, broad stone-paved avenue, carved stone bridge railings over the Bian River, a tall vermilion street archway, three-story timber wine house with upturned tiled eaves and copper bells, old willows along the canal, early morning haze, clean wet street stones, empty scene with no people",
        "sheet_main": "wide establishing view along the imperial street toward Zhou Bridge and the three-story wine house, early morning haze over the Bian River, clean wet street stones, vermilion archway, old willows - the canonical look of this location",
        "right": "the carved water-wave panels of the Zhou Bridge stone railing and the upturned tiled eaves with copper bells of the wine house",
        "bottom": "the vermilion street archway with its weathered painted beams, the old willow trunks along the canal, and the broad stone paving with worn wheel tracks",
        "tags": ["environment sheet", "Dongjing imperial street", "Bian River", "Song dynasty"],
        "surface": "B",
    },
    {
        "id": "S03",
        "summary": "县衙、街市与村口交汇的小城舞台，宋江、晁盖、阎婆惜的命案都发生在这条街上。空间要窄、要旧、要有熟人社会的压迫感：每一扇门后都像有人认得你。",
        "anchors": [
            {"name": "县衙青石阶", "desc": "县衙门前三级青石台阶，中间被踩出凹槽，阶缝生着青苔"},
            {"name": "老槐树", "desc": "街口一棵老槐树，树干缠着褪色红布条，树皮皲裂"},
            {"name": "酒肆布幌", "desc": "街边酒肆门口挑出一面洗得发白的青布酒幌，竹竿微微弯曲"},
            {"name": "县衙大门", "desc": "黑漆县衙大门，门钉缺了两颗，门槛包铁磨得发亮"},
        ],
        "lighting": [
            {"state": "阴天薄雾", "prompt": "overcast grey morning, thin mist hanging over the street, flat diffuse light, damp stone slabs, muted earth colours"},
            {"state": "暮色灯火", "prompt": "dusk, warm lantern light spilling from the wine shop doorway, long blue shadows in the lane, cooking smoke rising"},
        ],
        "prompt": "Wide establishing view of the street before the county yamen of Yuncheng County, Northern Song dynasty, narrow stone-paved street, dark lacquered yamen gate with iron-bound threshold, three worn stone steps, old locust tree with faded red cloth strips, a small wine shop with a pale blue cloth banner, grey overcast morning mist, damp stone slabs, empty scene with no people",
        "sheet_main": "wide establishing view of the narrow street facing the county yamen gate, grey overcast morning mist, damp stone slabs, old locust tree, wine-shop banner - the canonical look of this location",
        "right": "the dark lacquered yamen gate with missing door studs and iron-bound threshold, and the three worn stone steps with moss in the joints",
        "bottom": "the old locust tree trunk wrapped with faded red cloth strips, the pale blue wine-shop cloth banner on its bent bamboo pole, and the damp street slabs",
        "tags": ["environment sheet", "Yuncheng county street", "yamen", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S04",
        "summary": "紫石街是武松复仇的必经之路：低矮的炊饼铺、狮子楼的红漆栏杆和街口老井挤在同一条窄街上。日常生活的热气与血案只隔着一层楼板，空间要让人抬头就看见仇人。",
        "anchors": [
            {"name": "狮子楼红栏", "desc": "街角两层狮子楼，二楼朱漆栏杆剥落，檐下挂着两盏旧灯笼"},
            {"name": "武大郎炊饼铺", "desc": "街边低矮的炊饼铺，木门半开，门口立着旧蒸笼与矮桌"},
            {"name": "紫石街老井", "desc": "街心一口青石老井，井沿被井绳磨出深槽，井台积着水"},
            {"name": "石狮", "desc": "狮子楼门前一只小石狮，耳朵缺了一角，底座生着青苔"},
        ],
        "lighting": [
            {"state": "阴天午后", "prompt": "overcast afternoon, soft grey light, damp purple-grey flagstones, thin cooking smoke drifting from the low shop, muted colours"},
            {"state": "夜灯", "prompt": "night, two old lanterns under the wine-house eaves glowing warm orange, deep shadows in the narrow street, wet stone reflecting light"},
        ],
        "prompt": "Wide establishing view of Zishi Street in Yanggu County, Northern Song dynasty, narrow street paved with purple-grey flagstones, a two-story timber wine house with peeling vermilion railings and two old lanterns at the corner, a low steamed-bun shop with bamboo steamers by its door, an old stone well in the middle of the lane, overcast afternoon light, thin cooking smoke, empty scene with no people",
        "sheet_main": "wide establishing view down Zishi Street toward the two-story wine house, overcast afternoon light, purple-grey flagstones, low steamed-bun shop, old stone well - the canonical look of this location",
        "right": "the peeling vermilion balcony railing and the two old lanterns under the wine-house eaves, and the small stone lion with a chipped ear",
        "bottom": "the low steamed-bun shop doorway with bamboo steamers, the old stone well with rope-grooved rim, and the damp purple-grey flagstones",
        "tags": ["environment sheet", "Zishi Street", "Yanggu County", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S05",
        "summary": "十字坡与快活林之间的土路客栈，武松在这里遇孙二娘、醉打蒋门神，也在这里被张都监设计。空间要荒、要敞、要有江湖人歇脚又不敢睡死的警觉。",
        "anchors": [
            {"name": "快活林酒肆", "desc": "土路尽头一间木构酒肆，门口立着褪色酒旗，檐下挂着干辣椒与蒜串"},
            {"name": "十字坡老榆树", "desc": "客栈外一棵歪脖老榆树，树下拴马石被缰绳磨出沟槽"},
            {"name": "土路车辙", "desc": "黄土大道上两道深车辙，雨后积着浑水"},
            {"name": "木栅院墙", "desc": "客栈外一圈歪斜木栅，栅上缠着枯藤"},
        ],
        "lighting": [
            {"state": "秋日斜阳", "prompt": "late autumn afternoon, low golden sunlight through dusty air, long shadows across the rutted yellow-earth road, dry grass by the fence"},
            {"state": "夜雨", "prompt": "rainy night, cold blue darkness, warm yellow light leaking from the wine-shop window, wet mud glistening, puddles in the cart ruts"},
        ],
        "prompt": "Wide establishing view of the crossroad wine shop at Kuaishulin on the Mengzhou road, Northern Song dynasty, rammed-earth road with deep cart ruts, a timber wine shop with a faded cloth banner, dry peppers and garlic hanging under the eaves, a leaning old elm tree beside a worn hitching stone, crooked wooden fence tangled with dry vines, late autumn afternoon light, dust in the air, empty scene with no people",
        "sheet_main": "wide establishing view of the roadside wine shop at the bend of the Mengzhou road, late autumn golden light, deep cart ruts, leaning elm, crooked fence - the canonical look of this location",
        "right": "the faded wine-shop cloth banner and the strings of dried peppers and garlic under the eaves, and the leaning old elm with the grooved hitching stone",
        "bottom": "the deep cart ruts in the yellow-earth road, the crooked wooden fence tangled with dry vines, and the worn threshold of the wine shop",
        "tags": ["environment sheet", "Mengzhou road", "roadside wine shop", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S06",
        "summary": "风雪中的草料场与山神庙：林冲被发配的终点，也是他彻底断掉退路的地方。大雪压住草垛，山神庙石阶半埋在雪里，整场戏的冷要能透过画面。",
        "anchors": [
            {"name": "山神庙石阶", "desc": "草料场边一座小石庙，三级石阶半埋在雪中，庙门红漆剥落"},
            {"name": "草料场草垛", "desc": "场院中三座高大草垛，顶部积雪，草捆被风吹得散乱"},
            {"name": "木栅栏", "desc": "场院外一圈粗木栅栏，栅脚积雪，木桩上缠着旧草绳"},
            {"name": "烧焦的梁柱", "desc": "场院一角一根烧黑的草料场梁柱，焦痕上落着薄雪"},
        ],
        "lighting": [
            {"state": "风雪黄昏", "prompt": "heavy snow at dusk, blue-grey storm light, snow driving sideways across the yard, warm lantern glow from the small stone shrine, deep drifts against the fence"},
            {"state": "雪夜火光", "prompt": "night, orange firelight from the burning fodder stacks reflecting on snow, thick smoke, cold blue shadows"},
        ],
        "prompt": "Wide establishing view of the fodder depot and small mountain-god shrine on the Cangzhou road, Northern Song dynasty, snow-covered yard with three tall fodder stacks, a small stone shrine with three snow-buried steps and peeling red door paint, rough wooden fence with old straw rope, one scorched timber post, heavy snow at dusk, blue-grey storm light, empty scene with no people",
        "sheet_main": "wide establishing view across the snow-buried fodder yard toward the small stone shrine, heavy snow at dusk, blue-grey storm light, warm lantern glow in the shrine doorway - the canonical look of this location",
        "right": "the small stone shrine with peeling red door paint and snow-buried steps, and the scorched timber post with thin snow on its charred surface",
        "bottom": "the three tall fodder stacks with snow caps and wind-scattered straw, the rough fence wrapped with old straw rope, and deep snow drifts against the fence base",
        "tags": ["environment sheet", "Cangzhou road", "fodder depot", "snow storm", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S07",
        "summary": "二龙山宝珠寺改成的山寨：石阶、山门与古松围出一座易守难攻的据点。鲁智深、杨志、武松先后落草于此，空间要有被逼上山的荒凉与硬气。",
        "anchors": [
            {"name": "山寨木门", "desc": "山腰两扇厚重木寨门，门板包铁，门钉生锈"},
            {"name": "石阶", "desc": "通往山门的百级青石阶，石面被雨水冲出凹槽"},
            {"name": "古松", "desc": "山门旁一棵歪斜古松，根系抓住岩石，枝干伸向山路"},
            {"name": "钟架", "desc": "山门内侧一座木钟架，悬着生铜钟，钟身铜绿斑驳"},
        ],
        "lighting": [
            {"state": "山间晨雾", "prompt": "mountain morning mist drifting through the pines, soft cool light, wet stone steps, distant ridges half hidden"},
            {"state": "落日", "prompt": "late afternoon sun breaking through clouds, warm light on the wooden gate, long shadows across the stone steps"},
        ],
        "prompt": "Wide establishing view of the mountain stronghold gate of Erlong Mountain, Northern Song dynasty, heavy timber palisade gate with iron fittings on a rocky shoulder, long worn stone steps climbing to the gate, gnarled old pine gripping the rock, a wooden bell frame with a verdigris bronze bell inside, mountain morning mist, wet stone, empty scene with no people",
        "sheet_main": "wide establishing view from the foot of the stone steps looking up at the mountain stronghold gate, morning mist drifting through the pines, wet stone, iron-bound timber gate - the canonical look of this location",
        "right": "the heavy timber gate with rusted iron fittings and the gnarled old pine gripping the rock beside it",
        "bottom": "the long worn stone steps with rain-cut grooves, the wooden bell frame with its verdigris bronze bell, and the rocky shoulder beside the gate",
        "tags": ["environment sheet", "Erlong Mountain", "mountain stronghold", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S08",
        "summary": "清风山山寨的入口与瞭望塔，宋江、花荣、秦明在此聚散。规模比梁山小，木栅更简陋，山风更大，是一个临时落脚的山头。",
        "anchors": [
            {"name": "木寨门", "desc": "原木捆扎的寨门，门楣上挂着兽骨与旧箭袋"},
            {"name": "瞭望塔", "desc": "寨门旁一座四柱木瞭望塔，梯子歪斜，塔顶茅草被风掀开一角"},
            {"name": "山道", "desc": "寨门前一条碎石山道，两侧长着齐腰枯草"},
            {"name": "旗杆", "desc": "寨门内一根光秃木旗杆，只挂着一截断绳"},
        ],
        "lighting": [
            {"state": "山风阴天", "prompt": "overcast mountain afternoon, strong wind bending the dry grass, hard grey light, dust in the air"},
        ],
        "prompt": "Wide establishing view of the stockade gate of Qingfeng Mountain, Northern Song dynasty, rough log gate bound with rope, animal bones and an old quiver hanging from the lintel, a four-post timber watchtower with a crooked ladder and straw roof, gravel mountain path with waist-high dry grass, overcast windy afternoon, empty scene with no people",
        "sheet_main": "wide establishing view of the rough log stockade gate and watchtower on Qingfeng Mountain, overcast windy afternoon, dry grass bending in the wind, dust in the air - the canonical look of this location",
        "right": "the rope-bound log gate with animal bones and an old quiver hanging from the lintel, and the crooked ladder leaning against the watchtower",
        "bottom": "the straw roof with one corner lifted by wind, the gravel mountain path and waist-high dry grass, and the bare flagpole with a cut rope",
        "tags": ["environment sheet", "Qingfeng Mountain", "stockade gate", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S09",
        "summary": "祝家庄的庄门、盘陀路与护庄河组成一座迷宫式堡垒。三打祝家庄的胜负不靠勇力而靠认路，空间要让观众一眼看出每条石巷都长得一样。",
        "anchors": [
            {"name": "盘陀路石巷", "desc": "庄内分岔的青石巷道，路口立着相同形制的石墩，石面刻着磨损的记号"},
            {"name": "庄门", "desc": "祝家庄包铁木庄门，门楼两角悬着铜铃，门额挂黑底金字木匾"},
            {"name": "护庄河", "desc": "庄门前一道护庄河，河水浑浊，木吊桥横跨河面"},
            {"name": "望楼", "desc": "庄墙上的砖木望楼，垛口整齐，楼顶插着三角旗"},
        ],
        "lighting": [
            {"state": "薄雾清晨", "prompt": "thin morning mist over the moat, soft grey-gold light, wet stone lanes, distant watchtower silhouetted"},
            {"state": "暮色", "prompt": "dusk, warm lanterns lit at the gate and watchtower, blue shadows on the moat, smoke rising inside the manor"},
        ],
        "prompt": "Wide establishing view of the fortified manor gate of Zhujiazhuang, Northern Song dynasty, iron-bound timber gate in a brick wall, twin copper bells under the gate tower eaves, wooden drawbridge over a muddy moat, a brick-and-timber watchtower behind the wall, branching stone lanes inside the gate with identical carved stone bollards, thin morning mist, wet stone, empty scene with no people",
        "sheet_main": "wide establishing view from across the moat toward the fortified gate of Zhujiazhuang, thin morning mist, wooden drawbridge, watchtower behind the wall - the canonical look of this location",
        "right": "the iron-bound timber gate with twin copper bells under the eaves and the brick-and-timber watchtower with its triangular flag",
        "bottom": "the branching stone lanes inside the gate with identical carved stone bollards, the muddy moat and wooden drawbridge planks, and the worn gate threshold",
        "tags": ["environment sheet", "Zhujiazhuang", "fortified manor", "moat", "Song dynasty"],
        "surface": "B",
    },
    {
        "id": "S10",
        "summary": "北宋陪都的城楼与翠云楼街口：卢俊义、石秀的生死劫法场与时迁火烧翠云楼都压在这片城门口。高墙、鼓楼与三层酒楼同框，气派里藏着被围困的窒息。",
        "anchors": [
            {"name": "翠云楼", "desc": "街口三层木构翠云楼，朱漆栏杆与绿色琉璃檐边，檐角悬铜铃"},
            {"name": "城墙垛口", "desc": "大名府青砖城墙与垛口，墙砖缝里生着少量枯草"},
            {"name": "城门", "desc": "包铁城门半开，门洞深暗，门道石板被车轮压出凹槽"},
            {"name": "石牌坊", "desc": "翠云楼前一座三间石牌坊，坊额刻字已模糊"},
        ],
        "lighting": [
            {"state": "秋日清晨", "prompt": "crisp autumn morning, clear pale-gold light, long shadows across the stone street, blue sky above the city wall"},
            {"state": "夜火", "prompt": "night, orange fire glow behind the upper windows of the three-story wine house, smoke rising, torchlight at the city gate, deep blue shadows"},
        ],
        "prompt": "Wide establishing view of the street before the city gate of Daming Prefecture, Northern Song dynasty, high blue-brick city wall with crenellations, an iron-bound gate standing half open, a three-story timber wine house with vermilion railings and green glazed eaves at the corner, a carved stone archway in front, crisp autumn morning light, long shadows on the stone street, empty scene with no people",
        "sheet_main": "wide establishing view down the stone street toward the city gate and the three-story wine house at the corner, crisp autumn morning light, long shadows, blue-brick city wall - the canonical look of this location",
        "right": "the three-story wine house with vermilion railings, green glazed eaves and copper bells, and the blue-brick crenellated wall with dry grass in the joints",
        "bottom": "the iron-bound city gate half open with deep shadow in the passage, the carved stone archway with blurred inscription, and the stone street worn by cart wheels",
        "tags": ["environment sheet", "Daming Prefecture", "city gate", "wine house", "Song dynasty"],
        "surface": "B",
    },
    {
        "id": "S11",
        "summary": "曾头市的营寨与望楼，晁盖中箭身亡之地。寨墙、箭楼与拒马构成一座带敌意的营垒，平野上的风把旗帜吹得猎猎作响。",
        "anchors": [
            {"name": "寨门", "desc": "曾头市木石寨门，门楼悬着黑底白字木匾，门板包铁"},
            {"name": "望楼", "desc": "寨墙角落的高大木望楼，楼顶架着鼓与箭垛"},
            {"name": "拒马", "desc": "寨门外一排削尖木拒马，木刺上留着旧泥"},
            {"name": "旗杆", "desc": "寨门内一根高旗杆，挂着褪色三角军旗"},
        ],
        "lighting": [
            {"state": "阴云压境", "prompt": "heavy grey clouds over the plain, cold flat light, wind moving the dry grass, dust in the air"},
        ],
        "prompt": "Wide establishing view of the fortified camp gate of Zengtou City, Northern Song dynasty, timber-and-stone gate with iron-bound doors and a dark plaque, a tall wooden watchtower with a drum and arrow screens at the wall corner, a row of sharpened wooden barricades before the gate, dry grass on the plain, heavy grey clouds, windblown dust, empty scene with no people",
        "sheet_main": "wide establishing view across the dry plain toward the timber-and-stone camp gate and watchtower of Zengtou City, heavy grey clouds, windblown dust - the canonical look of this location",
        "right": "the iron-bound gate doors under the dark plaque and the tall wooden watchtower with its drum and arrow screens",
        "bottom": "the sharpened wooden barricades with old mud on the spikes, the dry grass of the plain, and the faded triangular army flag on its tall pole",
        "tags": ["environment sheet", "Zengtou City", "military camp", "Song dynasty"],
        "surface": "B",
    },
    {
        "id": "S12",
        "summary": "华山苍龙岭的悬崖石道，宋江闹西岳华山时在此被官军围堵。窄到只容一人的石阶、铁索与深渊，把退路直接画成垂直的。",
        "anchors": [
            {"name": "苍龙岭石阶", "desc": "贴着崖壁凿出的窄石阶，阶面被脚磨得光滑，边缘没有护栏"},
            {"name": "铁索", "desc": "崖壁上打入铁环，系着锈迹斑斑的铁索，索上缠着旧红布条"},
            {"name": "悬崖古松", "desc": "崖缝里斜生一棵古松，树干探向深渊，枝叶被山风压向一侧"},
            {"name": "山神小龛", "desc": "石阶拐角一座小小的石龛，龛内香灰积满，石面被烟熏黑"},
        ],
        "lighting": [
            {"state": "山巅冷雾", "prompt": "cold mountain mist rolling across the cliff, pale silver light, wet stone steps, deep valley fading into white"},
        ],
        "prompt": "Wide establishing view of the cliffside stone path at Canglong Ridge on Mount Hua, Northern Song dynasty, narrow steps cut into the rock face, rusted iron chain threaded through iron rings on the cliff wall with faded red cloth strips, a gnarled pine leaning over the abyss, a small smoke-blackened stone shrine at the bend, cold mountain mist, wet stone, empty scene with no people",
        "sheet_main": "wide establishing view along the narrow cliffside stone path at Canglong Ridge, cold mountain mist, wet steps, rusted iron chain, deep valley fading into white - the canonical look of this location",
        "right": "the iron rings and rusted chain with faded red cloth strips, and the gnarled pine leaning out over the abyss",
        "bottom": "the narrow worn stone steps cut into the cliff, the small smoke-blackened stone shrine with ash, and the wet rock face beside the path",
        "tags": ["environment sheet", "Mount Hua", "Canglong Ridge", "cliff path", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S13",
        "summary": "北地边城的城楼与瓮城，征辽、平田虎的军旅戏都在这里展开。城砖被风沙磨粗，战鼓与旗杆立在瓮城中央，空间要能装下大军开拔前的压迫感。",
        "anchors": [
            {"name": "城楼", "desc": "蓟州城楼重檐歇山顶，灰瓦被风沙磨得发白，檐下悬着铜铃"},
            {"name": "瓮城", "desc": "城门外半圆形瓮城，青砖墙高耸，墙根堆着防马木桩"},
            {"name": "战鼓", "desc": "瓮城中央木架上一面蒙牛皮大战鼓，鼓面有修补痕迹"},
            {"name": "旗杆", "desc": "城楼前一根高大旗杆，铁环上系着褪色军旗"},
        ],
        "lighting": [
            {"state": "北地风沙", "prompt": "dry northern wind blowing dust across the stone bastion, pale yellow-grey light, hard shadows, banners snapping in the wind"},
            {"state": "雪后清晨", "prompt": "clear cold morning after snow, pale blue light, snow on the tiled roof and battlements, breath of haze in the air"},
        ],
        "prompt": "Wide establishing view of the city gate and barbican of Jizhou, Northern Song dynasty frontier city, high grey-brick walls and a two-eaved timber gate tower with wind-worn tiles and copper bells, semicircular barbican with wooden anti-cavalry stakes at the wall base, a large war drum on a timber stand, tall banner pole with a faded army flag, dry northern wind and dust, pale yellow-grey light, empty scene with no people",
        "sheet_main": "wide establishing view inside the semicircular barbican looking toward the city gate tower, dry northern wind and dust, pale yellow-grey light, high grey-brick walls - the canonical look of this location",
        "right": "the two-eaved gate tower with wind-worn grey tiles and copper bells, and the large war drum with patched hide on its timber stand",
        "bottom": "the wooden anti-cavalry stakes at the wall base, the tall banner pole with a faded army flag, and the worn stone paving of the barbican",
        "tags": ["environment sheet", "Jizhou frontier city", "barbican", "war drum", "Song dynasty"],
        "surface": "B",
    },
    {
        "id": "S14",
        "summary": "杭州涌金门外的水门与运河码头，张顺夜探涌金门、梁山征方腊以及终局的江南水乡都在这里收束。石闸、水门、柳岸与远处寺塔同框，水气要重，色调要冷。",
        "anchors": [
            {"name": "涌金门水门", "desc": "杭州涌金门水门石闸，闸槽生着青苔，铁链垂入水中"},
            {"name": "运河码头", "desc": "水门外青石码头，石阶被潮水泡得发黑，系船石桩磨出深槽"},
            {"name": "柳岸石桥", "desc": "码头旁一座单孔石拱桥，桥头老柳枝条垂到水面"},
            {"name": "远岸寺塔", "desc": "运河远岸雾中一座七层砖塔，塔影模糊，与柳岸隔水相望"},
        ],
        "lighting": [
            {"state": "江南烟雨", "prompt": "fine drizzle over the canal, misty grey-green light, wet black stone, distant pagoda fading into rain haze"},
            {"state": "夜潮", "prompt": "night, cold moonlight on the canal, warm lantern light at the water gate, dark water rippling, mist over the far bank"},
        ],
        "prompt": "Wide establishing view of the water gate and canal dock outside Yongjin Gate in Hangzhou, Northern Song dynasty Jiangnan, moss-stained stone sluice gate with iron chains hanging into the water, wet black stone dock with worn mooring posts, a single-arch stone bridge beside an old willow, a seven-story brick pagoda fading into mist on the far bank, fine drizzle, misty grey-green light, empty scene with no people",
        "sheet_main": "wide establishing view across the canal toward the moss-stained water gate and dock outside Yongjin Gate, fine drizzle, misty grey-green light, single-arch stone bridge, distant pagoda - the canonical look of this location",
        "right": "the moss-stained stone sluice gate with iron chains hanging into the canal, and the worn mooring posts with deep rope grooves on the wet black dock",
        "bottom": "the single-arch stone bridge and old willow with branches trailing in the water, the seven-story brick pagoda fading into rain haze, and the wet stone dock steps",
        "tags": ["environment sheet", "Hangzhou", "Yongjin Gate", "canal dock", "Song dynasty"],
        "surface": "A",
    },
    {
        "id": "S15",
        "variantOf": "S16",
        "changes": "复用 S16 龙虎山道观山门与石殿结构，匾额换成五台山文殊院，山门前改植古松柏，香炉换成佛寺铜炉，远山换五台雪峰，撤去道观幡旗",
        "summary": "五台山文殊院外景，鲁智深出家与坐化的佛门之地。它复用龙虎山道观的山门与石殿骨架，换匾额、松柏与香炉，把道观改成佛寺，省一套建筑资产。",
        "anchors": [
            {"name": "文殊院山门", "desc": "文殊院山门木匾，黑底金字，檐下悬着铜风铃"},
            {"name": "石殿", "desc": "山门后一座青石佛殿，石柱粗壮，殿门半掩"},
            {"name": "古松柏", "desc": "山门两侧古松与柏树，树干缠着褪色红布"},
            {"name": "铜香炉", "desc": "殿前一座三足铜香炉，炉身铜绿斑驳，香灰满溢"},
        ],
        "lighting": [
            {"state": "山寺晨钟", "prompt": "cold clear mountain morning, pale gold light on the temple gate, thin mist in the pines, wet stone steps"},
        ],
        "prompt": "Wide establishing view of the courtyard of Wenshu Monastery on Mount Wutai, Northern Song dynasty, a timber temple gate and stone hall reusing the layout of the Longhu Mountain temple master scene, plaque changed to a Buddhist monastery, ancient pines and cypresses before the gate, a bronze Buddhist incense burner, snow peaks behind, no Taoist banners, cold clear mountain morning, thin mist in the pines, empty scene with no people",
        "sheet_main": "wide establishing view of the courtyard of Wenshu Monastery on Mount Wutai, reusing the temple gate and stone hall layout of the Longhu Mountain master scene, Buddhist monastery plaque, ancient pines and cypresses before the gate, bronze Buddhist incense burner, snow peaks behind, no Taoist banners, cold clear mountain morning - the canonical look of this variant location",
        "right": "the Buddhist monastery plaque under the gate eaves with a bronze wind bell and the ancient pines and cypresses wrapped with faded red cloth",
        "bottom": "the three-legged bronze Buddhist incense burner with verdigris and overflowing ash, the stone hall columns with weathered carvings, and the wet stone steps of the courtyard",
        "tags": ["environment sheet", "Mount Wutai", "Wenshu Monastery", "Buddhist temple", "Song dynasty"],
        "surface": "B",
        "variant_note": "This is a variant of the Longhu Mountain temple master scene (S16): keep the structure, materials and wear identical to the reference image; change only the plaque to a Buddhist monastery, add ancient pines and cypresses before the gate, replace the censer with a Buddhist bronze incense burner, replace the distant peaks with snow-covered Wutai peaks, and remove the Taoist banners.",
    },
    {
        "id": "S16",
        "summary": "龙虎山上清宫与伏魔殿外景，第一集洪太尉强开伏魔殿的起点。山门、石殿、古柏与香炉围成一座封闭的道观院落，石殿门缝要透出被封锁多年的阴气。",
        "anchors": [
            {"name": "伏魔殿石殿", "desc": "伏魔殿青石殿身，石门紧闭，门缝贴着褪色符纸，石面爬满青苔"},
            {"name": "上清宫山门", "desc": "上清宫木构山门，黑底金字匾额，檐角挂铜铃"},
            {"name": "古柏", "desc": "院中一棵扭曲古柏，树皮裂开，枝干压向石殿"},
            {"name": "青铜香炉", "desc": "山门内一座青铜香炉，炉身铸云纹，铜绿厚重"},
        ],
        "lighting": [
            {"state": "阴云压山", "prompt": "heavy overcast sky over the Taoist temple, cold grey-green light, mist clinging to the old cypress, damp stone courtyard"},
            {"state": "夜雷", "prompt": "night storm, brief lightning illuminating the stone hall and wet courtyard, deep blue shadows, wind bending the cypress"},
        ],
        "prompt": "Wide establishing view of the courtyard of Shangqing Palace on Longhu Mountain, Northern Song dynasty, timber Taoist temple gate with a black-and-gold plaque, an old stone hall with tightly closed doors sealed by faded paper talismans, a twisted ancient cypress, a bronze incense burner with heavy verdigris, heavy overcast sky, cold grey-green light, mist clinging to the tree, damp stone courtyard, empty scene with no people",
        "sheet_main": "wide establishing view of the Taoist temple courtyard of Shangqing Palace on Longhu Mountain, timber gate with black-and-gold plaque, old stone hall sealed with faded paper talismans, twisted ancient cypress, bronze incense burner, heavy overcast sky, cold grey-green light - the canonical look of this location",
        "right": "the old stone hall doors sealed with faded paper talismans and moss-covered stone carvings, and the twisted ancient cypress with cracked bark",
        "bottom": "the timber temple gate with its black-and-gold plaque and bronze wind bells, the bronze incense burner with heavy verdigris, and the damp stone courtyard paving",
        "tags": ["environment sheet", "Longhu Mountain", "Shangqing Palace", "Taoist temple", "Song dynasty"],
        "surface": "A",
    },
]

PROPS = [
    {
        "id": "P01",
        "scale": "家具级",
        "anchors": [
            {"name": "朱漆封条", "desc": "两只筐盖交叉贴着朱漆封条，封条盖着大名府官印，边角卷起"},
            {"name": "竹编筐身", "desc": "粗竹篾编成的两只大筐，筐沿磨得发亮，局部竹篾断裂"},
            {"name": "麻绳与扁担", "desc": "一根桑木扁担压弯，两端用粗麻绳系住筐耳，绳结磨得起毛"},
            {"name": "铜锁", "desc": "筐盖正面一把黄铜锁，锁身生绿锈，钥匙孔塞着旧纸"},
        ],
        "states": [
            {"state": "封存", "prompt": "the pair of sealed treasure baskets resting on the ground, lids tied shut with rope, red lacquer seals intact, brass locks fastened, shoulder pole laid across the top"},
            {"state": "开担", "prompt": "one basket lid opened, revealing stacked gold ingots, strings of pearls and folded silk inside, the other basket still sealed, shoulder pole beside it"},
        ],
        "prompt": "A pair of Northern Song dynasty official treasure cargo baskets at furniture scale, large woven bamboo baskets with iron rims, red lacquer seal strips and brass locks, a bowed mulberry wood carrying pole bound with thick hemp rope, one lid slightly open showing gold ingots and pearls, isolated on a pure white background, no people, no hands",
        "hero": "the pair of sealed treasure baskets resting with the carrying pole laid across the top, three-quarter hero view at furniture scale - the canonical look of this prop",
        "right": "the red lacquer seal strips with worn official stamps and the verdigris brass locks",
        "bottom": "one basket opened to show gold ingots, strings of pearls and folded silk, a straight-on side profile of the basket, and a close-up of the rope-bound basket rim and carrying pole",
        "noun": "pair of treasure baskets",
        "tags": ["prop sheet", "treasure baskets", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S10", "S03"],
        "carriedBy": ["杨志", "晁盖"],
    },
    {
        "id": "P02",
        "scale": "家具级",
        "anchors": [
            {"name": "杏黄缎面", "desc": "大幅杏黄色缎面旗身，布面有风雨留下的水渍与折痕，边缘缝着麻线"},
            {"name": "墨书大字", "desc": "旗面中央四个墨书大字，笔画粗重，墨色被日晒褪成灰黑"},
            {"name": "木旗杆", "desc": "三丈长杉木旗杆，杆身缠着旧麻绳，顶端铁枪头生锈"},
            {"name": "铜环", "desc": "旗杆顶部铁环与铜扣，铜绿顺着布边染出淡绿色"},
        ],
        "states": [
            {"state": "迎风展开", "prompt": "the ochre-yellow banner unfurled and billowing to one side, four bold black brush characters across the cloth, frayed edges, weathered stains"},
            {"state": "卷收", "prompt": "the banner rolled tightly around the wooden pole and bound with hemp rope, only a strip of ochre silk and the black brush strokes visible"},
        ],
        "prompt": "A tall Northern Song dynasty Liangshan rebel banner at furniture scale, large ochre-yellow silk flag with four bold black brush characters, frayed weathered edges, mounted on a long fir-wood pole with a rusted iron spearhead finial, old hemp rope wrapped around the shaft, isolated on a pure white background, no people, no hands",
        "hero": "the ochre-yellow banner unfurled and billowing from its tall wooden pole, three-quarter hero view at furniture scale - the canonical look of this prop",
        "right": "the four bold black brush characters on the weathered ochre silk and the frayed stitched hem",
        "bottom": "the banner rolled tightly around the pole and bound with hemp rope, a straight-on side profile of the pole and spearhead finial, and a close-up of the verdigris bronze rings",
        "noun": "banner",
        "tags": ["prop sheet", "rebel banner", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S01"],
        "carriedBy": ["梁山旗手"],
    },
    {
        "id": "P03",
        "scale": "手持级",
        "anchors": [
            {"name": "浑铁杖身", "desc": "六十二斤浑铁杖身，通体乌黑，杖身中段被手掌磨出暗亮包浆"},
            {"name": "月牙铲头", "desc": "杖头一侧月牙形铲刃，刃口经水磨泛冷光，边缘有几处崩口"},
            {"name": "缠布握柄", "desc": "握柄缠着粗麻布条，布条被汗浸成深褐色，末端打结"},
            {"name": "铁环", "desc": "杖尾铁环套着两只小铁环，环身生锈，晃动时会响"},
        ],
        "states": [
            {"state": "竖立", "prompt": "the heavy iron monk staff standing upright, crescent blade at the top, cloth-wrapped grip below, iron rings hanging near the butt"},
            {"state": "横放", "prompt": "the staff lying horizontally, crescent blade and ringed butt visible, dark iron surface with water-ground edge highlights"},
        ],
        "prompt": "A heavy Northern Song dynasty iron monk staff at handheld scale, blackened forged iron shaft, crescent blade at one end with a water-ground edge and small nicks, cloth-wrapped grip, two small iron rings at the butt, isolated on a pure white background, no people, no hands",
        "hero": "the iron monk staff standing upright, three-quarter hero view at handheld scale - the canonical look of this prop",
        "right": "the water-ground crescent blade with small nicks and the dark polished wear on the middle of the iron shaft",
        "bottom": "the staff lying horizontally, a straight-on side profile of the crescent blade and butt rings, and a close-up of the sweat-darkened cloth-wrapped grip",
        "noun": "iron monk staff",
        "tags": ["prop sheet", "iron monk staff", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S15", "S07"],
        "carriedBy": ["鲁智深"],
    },
    {
        "id": "P04",
        "scale": "手持级",
        "anchors": [
            {"name": "弧形刀身", "desc": "两把弧形戒刀，刀身窄长，近刀背处有血槽，刃口磨得发亮"},
            {"name": "铁护手", "desc": "刀柄前端铁护手呈圆盘形，护手边缘有磕碰缺口"},
            {"name": "缠绳刀柄", "desc": "刀柄缠着深褐色麻绳，绳缝里积着旧泥"},
            {"name": "皮鞘", "desc": "两只旧牛皮刀鞘，鞘口包铜，皮面磨得发白"},
        ],
        "states": [
            {"state": "入鞘成对", "prompt": "the pair of curved monk knives sheathed in worn brown leather scabbards, side by side, copper throat fittings and wrapped handles visible"},
            {"state": "出鞘交叉", "prompt": "both knives drawn and crossed in an X, curved steel blades with bright edges, disc guards and rope-wrapped handles"},
        ],
        "prompt": "A pair of Northern Song dynasty curved monk knives at handheld scale, narrow curved steel blades with bright water-ground edges and disc iron guards, rope-wrapped handles, worn brown leather scabbards with copper throat fittings, isolated on a pure white background, no people, no hands",
        "hero": "the pair of sheathed curved monk knives lying side by side, three-quarter hero view at handheld scale - the canonical look of this prop",
        "right": "the disc iron guard with chipped edge and the bright curved blade edge with its fuller",
        "bottom": "both knives drawn and crossed in an X, a straight-on side profile of a sheathed knife, and a close-up of the rope-wrapped handle and copper scabbard throat",
        "noun": "pair of monk knives",
        "tags": ["prop sheet", "monk knives", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S05", "S14"],
        "carriedBy": ["武松"],
    },
    {
        "id": "P05",
        "scale": "手持级",
        "anchors": [
            {"name": "枪头", "desc": "镔铁枪头呈菱形，尖端有细小微弯，枪刃水磨发亮"},
            {"name": "红缨", "desc": "枪头下系着一束暗红枪缨，缨穗被雪水打湿后结成一绺"},
            {"name": "枪杆", "desc": "丈八白蜡木枪杆，杆身有细密木纹，中段握持处颜色更深"},
            {"name": "枪尾铁镦", "desc": "枪尾圆锥形铁镦，镦身生着暗锈，端面有磕痕"},
        ],
        "states": [
            {"state": "竖立", "prompt": "the long spear standing upright, steel head at the top, dark red tassel hanging below it, waxed wooden shaft, iron butt spike on the ground"},
            {"state": "横握", "prompt": "the spear lying horizontally, diamond-shaped steel head, red tassel, long pale wooden shaft, iron butt spike"},
        ],
        "prompt": "A Northern Song dynasty long Chinese spear at handheld scale, diamond-shaped forged steel spearhead with a water-ground edge, dark red horsehair tassel below the head, long waxed ash-wood shaft, iron butt spike, isolated on a pure white background, no people, no hands",
        "hero": "the long spear standing upright, three-quarter hero view at handheld scale - the canonical look of this prop",
        "right": "the diamond-shaped steel spearhead and the dark red tassel knotted with damp strands",
        "bottom": "the spear lying horizontally, a straight-on side profile of the spearhead and shaft, and a close-up of the iron butt spike and darker worn grip section",
        "noun": "long spear",
        "tags": ["prop sheet", "long spear", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S06", "S01"],
        "carriedBy": ["林冲"],
    },
    {
        "id": "P06",
        "scale": "家具级",
        "anchors": [
            {"name": "青石碣身", "desc": "青灰色石碑，碑面平整，边缘有崩缺，碑身下部沾着湿泥"},
            {"name": "朱砂刻字", "desc": "碑面密刻多列古篆文字，笔画凹槽里填着褪色朱砂"},
            {"name": "碑座", "desc": "石碑底部连着粗糙石座，石座一角埋在干泥里"},
            {"name": "苔痕", "desc": "碑侧与碑座缝隙长着暗绿苔藓，背面有水渍"},
        ],
        "states": [
            {"state": "出土沾泥", "prompt": "the stone stele newly unearthed, lower half smeared with wet mud, moss in the crevices, dense columns of incised seal-script characters filled with faded cinnabar"},
            {"state": "清洗立起", "prompt": "the stele cleaned and standing upright on its stone base, wet surface dark, cinnabar-filled characters clear, moss partly removed"},
        ],
        "prompt": "A Northern Song dynasty stone stele at furniture scale, grey-blue stone slab with chipped edges, dense columns of incised ancient seal-script characters filled with faded cinnabar, rough stone base with moss in the crevices, damp mud on the lower section, isolated on a pure white background, no people, no hands",
        "hero": "the stone stele newly unearthed and leaning slightly on its rough base, three-quarter hero view at furniture scale - the canonical look of this prop",
        "right": "the dense columns of incised seal-script characters filled with faded cinnabar and the chipped stone edge with dark moss",
        "bottom": "the stele cleaned and standing upright on its base, a straight-on side profile showing its thickness, and a close-up of the damp stone base and moss-filled crevices",
        "noun": "stone stele",
        "tags": ["prop sheet", "stone stele", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S01"],
        "carriedBy": ["梁山好汉"],
    },
    {
        "id": "P07",
        "scale": "桌面级",
        "anchors": [
            {"name": "朱漆托盘", "desc": "朱漆木托盘，盘沿描金，漆面有细密裂纹"},
            {"name": "鎏金酒壶", "desc": "细颈鎏金执壶，壶身錾刻云龙纹，壶嘴细长"},
            {"name": "青瓷杯", "desc": "一只青瓷小杯，釉色温润，杯口有一道细冲线"},
            {"name": "明黄封条", "desc": "壶颈系着明黄色丝绦与御赐封条，封条盖朱印"},
        ],
        "states": [
            {"state": "封存", "prompt": "the imperial wine ewer sealed with a yellow silk cord and paper strip, standing on a red lacquer tray beside an empty celadon cup, tray covered by a yellow cloth"},
            {"state": "斟酒", "prompt": "the ewer tipped as if pouring pale wine into the celadon cup, the yellow seal broken and hanging loose, tray uncovered"},
        ],
        "prompt": "A Northern Song dynasty imperial gift wine set at tabletop scale, red lacquer tray with gold-painted rim, slender gilt bronze ewer engraved with cloud-and-dragon patterns, small celadon wine cup, yellow silk cord and imperial paper seal on the ewer neck, isolated on a pure white background, no people, no hands",
        "hero": "the sealed gilt ewer standing on the red lacquer tray beside the celadon cup, three-quarter hero view at tabletop scale - the canonical look of this prop",
        "right": "the engraved cloud-and-dragon pattern on the gilt ewer and the yellow silk cord with its red-stamped paper seal",
        "bottom": "the ewer tipped to pour pale wine into the celadon cup with the broken seal hanging loose, a straight-on side profile of the ewer and cup, and a close-up of the gold-painted tray rim",
        "noun": "imperial wine set",
        "tags": ["prop sheet", "imperial wine set", "white background", "Song dynasty"],
        "surface": "B",
        "relatedScenes": ["S02"],
        "carriedBy": ["朝廷使臣"],
    },
    {
        "id": "P08",
        "scale": "手持级",
        "anchors": [
            {"name": "宽刃板斧", "desc": "两把宽刃板斧，斧刃呈扇形，刃口有多处崩缺，斧面留着锤痕"},
            {"name": "白蜡木柄", "desc": "粗短白蜡木斧柄，柄身被汗浸成深色，握把处缠着旧布条"},
            {"name": "铁箍", "desc": "斧柄顶端与斧头连接处套着两道铁箍，铁箍生锈"},
            {"name": "皮腕带", "desc": "柄尾系着旧皮腕带，皮带磨得发白，铜扣缺了一角"},
        ],
        "states": [
            {"state": "双斧并立", "prompt": "the pair of broad iron axes standing side by side, fan-shaped blades with nicked edges, short dark wooden handles wrapped with old cloth"},
            {"state": "双斧交叉", "prompt": "the two axes crossed in an X, broad nicked blades facing outward, iron collars and leather wrist straps visible"},
        ],
        "prompt": "A pair of Northern Song dynasty broad iron axes at handheld scale, fan-shaped axe blades with hammer marks and nicked edges, short dark ash-wood handles with iron collars and old cloth wraps, worn leather wrist straps, isolated on a pure white background, no people, no hands",
        "hero": "the pair of broad iron axes standing side by side, three-quarter hero view at handheld scale - the canonical look of this prop",
        "right": "the fan-shaped axe blade with hammer marks and nicked edge and the rusted iron collar",
        "bottom": "the two axes crossed in an X, a straight-on side profile of one axe, and a close-up of the cloth-wrapped handle and worn leather wrist strap",
        "noun": "pair of axes",
        "tags": ["prop sheet", "broad axes", "white background", "Song dynasty"],
        "surface": "A",
        "relatedScenes": ["S01", "S08"],
        "carriedBy": ["李逵"],
    },
]


def build_scene(seed, spec):
    surface = SURFACE_A if spec["surface"] == "A" else SURFACE_B
    sheet = (
        "Environment reference sheet on ONE 16:9 landscape canvas, panels separated by thin hairline rules. "
        "MAIN ZONE, top-left, about 72% of the canvas width and 70% of its height: the master establishing view: "
        f"{spec['sheet_main']}. RIGHT COLUMN, full height along the right edge, stacked small panels: close-up detail studies of {spec['right']}. "
        f"BOTTOM ROW, spanning beneath the main zone: close-up detail studies of {spec['bottom']}. "
        "Every detail panel is a close-up crop of the SAME space shown in the master view - same geometry, same materials, same wear marks; "
        "nothing invented that is not present in the master view. THE SPACE MUST BE IDENTICAL ACROSS ALL PANELS. "
        f"Absolutely no people anywhere on the sheet. {surface}"
    )
    if spec.get("variant_note"):
        sheet = f"{sheet} {spec['variant_note']}"
    out = {
        "id": spec["id"],
        "name": seed["name"],
        "primary": seed["primary"],
        "summary": spec["summary"],
        "anchors": spec["anchors"],
        "lighting": spec["lighting"],
        "image": {
            "prompt": spec["prompt"],
            "negativePrompt": NEG_SCENE,
            "sheet": sheet,
            "tags": spec["tags"],
        },
        "usage": seed["usage"],
    }
    if spec.get("variantOf"):
        out["variantOf"] = spec["variantOf"]
        out["changes"] = spec["changes"]
    return out


def build_prop(seed, spec):
    scale_en = SCALE_EN[spec["scale"]]
    surface = SURFACE_A if spec["surface"] == "A" else SURFACE_B
    sheet = (
        "Prop reference sheet on ONE 16:9 landscape canvas on a pure white background, panels separated by thin hairline rules. "
        "MAIN ZONE, top-left, about 72% of the canvas width and 70% of its height: "
        f"{spec['hero']}. RIGHT COLUMN, stacked small panels: close-up detail studies of {spec['right']}. "
        f"BOTTOM ROW beneath the main zone: {spec['bottom']}. "
        f"Every panel shows the SAME {spec['noun']} - same wear, same scratches, same proportions. "
        "THE SPACE MUST BE IDENTICAL ACROSS ALL PANELS. Absolutely no people and no hands anywhere. "
        f"Pure white background in every panel for clean cut-out. {surface}"
    )
    return {
        "id": spec["id"],
        "name": seed["name"],
        "scale": spec["scale"],
        "summary": seed["summary"],
        "anchors": spec["anchors"],
        "states": spec["states"],
        "relatedScenes": spec["relatedScenes"],
        "carriedBy": spec["carriedBy"],
        "image": {
            "prompt": spec["prompt"],
            "negativePrompt": NEG_PROP,
            "sheet": sheet,
            "tags": spec["tags"],
        },
        "usage": seed["usage"],
    }


def main():
    seed = json.loads(subprocess.run(
        ["node", str(SKILL), "seed", str(OUTLINE)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout)
    seed_scenes = {s["id"]: s for s in seed["scenes"]}
    seed_props = {p["id"]: p for p in seed["props"]}
    scenes = [build_scene(seed_scenes[s["id"]], s) for s in SCENES]
    props = [build_prop(seed_props[p["id"]], p) for p in PROPS]
    doc = {"source": seed["source"], "scenes": scenes, "props": props}

    assert len(scenes) == 16 and len(props) == 8
    assert [s["id"] for s in scenes] == [f"S{i:02d}" for i in range(1, 17)]
    assert [p["id"] for p in props] == [f"P{i:02d}" for i in range(1, 9)]
    cjk = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
    for s in scenes:
        assert 3 <= len(s["anchors"]) <= 5 and s["lighting"]
        for text in [s["image"]["prompt"], s["image"]["negativePrompt"], s["image"]["sheet"],
                     *[x["prompt"] for x in s["lighting"]], *s["image"]["tags"]]:
            assert not cjk.search(text), f"CJK in {s['id']}: {text[:40]}"
        assert "Absolutely no people anywhere" in s["image"]["sheet"]
        assert "THE SPACE MUST BE IDENTICAL ACROSS ALL PANELS" in s["image"]["sheet"]
        assert "nothing invented that is not present in the master view" in s["image"]["sheet"]
    for p in props:
        assert 3 <= len(p["anchors"]) <= 5 and p["states"]
        scale_en = SCALE_EN[p["scale"]]
        assert scale_en in p["image"]["prompt"] and scale_en in p["image"]["sheet"]
        for text in [p["image"]["prompt"], p["image"]["negativePrompt"], p["image"]["sheet"],
                     *[x["prompt"] for x in p["states"]], *p["image"]["tags"]]:
            assert not cjk.search(text), f"CJK in {p['id']}: {text[:40]}"
        assert "white background" in p["image"]["sheet"].lower()
        assert "no hands" in p["image"]["negativePrompt"].lower() or "hands" in p["image"]["negativePrompt"].lower()

    ART.parent.mkdir(parents=True, exist_ok=True)
    ART.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"written {ART}")
    print(f"scenes {len(scenes)} props {len(props)}")


if __name__ == "__main__":
    main()
