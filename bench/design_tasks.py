"""Design-task suite: 4 open-ended design/engineering tasks.

These tasks have no single correct answer, so they are scored in two layers:
  1. hard checks  - static structure + runtime behaviour (see score_design.py)
  2. rubric       - a fixed 1-5 rubric, reviewed by the author on anonymised
                    outputs (recorded separately, clearly labelled as subjective)

Design tasks run WITH tools enabled (the model must write files), inside a fresh
per-run directory. Tasks 1-16 in tasks.py run with tools forbidden.
"""
import json
import random
import re
import xml.etree.ElementTree as ET

# --------------------------------------------------------------------------- #
# 1. Three.js Hakurei Shrine (user-supplied prompt, verbatim)
# --------------------------------------------------------------------------- #

SHRINE_PROMPT_BODY = """请使用 Three.js 制作一个完整的博丽神社微缩三维场景。
场景必须建立在一个完整的正方形底座上，底座拥有清晰的石砌侧面、木制夹层和轻微圆角，整体构图紧凑但具有明显的前后层次。神社主体位于底座后方偏中央，前方为开阔参道和庭院，形成“前低后高”的微缩景观构图。
请制作一个博丽神社完整场景，以第三视角观察整个场景，整体像一个可以自由拖拽、旋转、缩放观看的微缩三维模型 / 小型景观，没有任何 UI 界面元素。地面为一个完整的正方形底座，所有元素都搭建在这个底座上，构图紧凑、层次清晰，整体呈现出小巧、精致、可收藏的模型感。整体画面风格为三渲二，强调浓厚的日式二次元动画氛围，材质表现干净，轮廓明确，色彩柔和但富有层次，呈现出一种宁静、灵动、带有幻想乡气息的场景感。
场景主体是博丽神社本殿与前院区域，神社建筑位于底座的视觉中心稍后方，前方有清晰的参道与庭院空间，整体是一个完整但不过分庞大的神社小景观，像日本动画中常见的神社场景被精致地浓缩为一个小型立体模型。场景中应包含典型的博丽神社要素：标志性的红白配色神社本体、黑灰色或深色屋顶、宽大的屋檐、正面台阶、赛钱箱、注连绳与纸垂、神社铃、木制拉绳、正门前的开阔平台、神社前的鸟居、通往神社的石板参道、石阶、石灯笼、树木、灌木、石块、围栏、手水舍或简化净手区域、小型告示牌、绘马架、御神签架、扫帚或清扫工具、边缘的小路、角落里的落叶或花瓣、神社侧面的仓库 / 小屋 / 社务所外部结构等。街景不要出现，重点是一个完整而紧凑的神社院落，并带有明显的空间前后层次与高低起伏。
神社建筑本体一定要有足够细节，并且从外部就能清晰感受到其作为神社的完整性。正殿前方可见赛钱箱、铃绳、神社门扉、木地板、台阶、栏杆、屋檐结构，建筑侧面和周边可以布置一些能够增强真实感的要素，例如木制侧墙、纸拉门、侧窗、储物箱、木桶、宣传告示、祭典灯笼、简化的社务所入口等。即使不重点展示室内，也要让整个神社看起来充实、真实、可居住、可维护，而不是单纯一个空壳建筑。前院区域应有明显的神社活动痕迹：例如参道两旁植被、轻微磨损的石板路、整洁但不死板的地面、边缘的小石堆、祈愿相关设施等，使整个空间具有生活感与信仰场所的静谧感。
在场景中加入一些基础动效来增强生命力，但整体仍然保持“精致静态模型”的观感：例如树叶轻微摇动、绘马与纸垂轻轻晃动、神社铃绳轻微摆动、几片花瓣或落叶缓慢飘动、远处薄云缓慢移动、屋檐下灯笼轻微闪烁、参道边草叶轻微起伏、光影缓慢变化等。如果想加强幻想乡氛围，也可以加入非常克制的微弱灵性细节，例如空气中的微小光点、极淡的灵气粒子、神社周围若有若无的柔和漂浮感，但不能喧宾夺主。整体效果应像一个静止而精致的三维微缩世界，带有恰到好处的细微动态，突出其三渲二、二次元、博丽神社、幻想乡、小巧精致、完整场景的核心特征。
在庭院前方加入 Q 版像素风格的博丽灵梦：

* 使用二维像素角色图集或像素立牌， - 角色保持博丽灵梦的红白巫女服、深棕色头发、巨大红色蝴蝶结、白色袖套和红色鞋子
* 角色采用受光的二维面片，能够接受场景光照并产生柔和的透明轮廓阴影
* 使用一组低帧率像素动作帧表现扫地
* 角色不能固定在一个位置
* 扫几轮后，在前院附近的小范围内轻轻跳到新的空地
* 跳跃包含起跳预备、腾空、落地缓冲
* 角色脚底始终贴合地面或石板高度
* 跳跃时影子留在地面并随着高度变化而变淡、变大
* 扫地时推动附近的落叶或花瓣
* 经过几轮后在停顿阶段改变扫地朝向，让她左右方向交替扫地
* 角色加入非常轻微的呼吸、重心转移、裙摆和蝴蝶结律动，不要完全静止，也不要大幅度夸张动画
* 角色像素画的黑色轮廓和鲜艳程度要适度降低，使其与三渲二神社场景统一"""

SHRINE_OUTPUT_RULES = """
【输出要求（评分环境说明，必须遵守）】
1. 把最终成果写入当前目录下的单个文件 index.html，HTML / CSS / JS 全部内联在这一个文件里。
2. 页面会通过本地 HTTP 静态服务访问（不是 file://），因此：
   - Three.js 必须从本地目录导入，禁止使用任何 CDN 或任何外网资源；
   - 请在 HTML 顶部原样加入下面这段 importmap：
     <script type="importmap">
     { "imports": { "three": "./vendor/three.module.js", "three/addons/": "./vendor/addons/" } }
     </script>
   - 之后即可在 <script type="module"> 中写 import * as THREE from 'three'、import { OrbitControls } from 'three/addons/controls/OrbitControls.js' 等；
   - vendor/ 目录已由环境提供（three 0.160.0 完整版，含 examples/jsm 全部 addons），你不需要创建或修改它。
3. 除 index.html 外不要创建其他文件；不得依赖任何外部图片、字体、音频或数据文件——贴图、像素角色、图标、天空等一律用代码生成。
4. 页面加载后无需任何用户操作就应自动渲染出完整场景并持续运行动画；不得出现任何 UI 界面元素（按钮、文字面板、调试面板、统计面板等）。
5. 本题允许使用工具（读写文件、运行命令）来验证你的作品。
"""

# --------------------------------------------------------------------------- #
# 2. Single-file dashboard (deterministic inline dataset)
# --------------------------------------------------------------------------- #


def dashboard_data():
    rnd = random.Random(20241207)
    rows = []
    kinds = ["绘马", "御神签", "祈愿铃", "其他"]
    for d in range(1, 31):
        date = f"2026-10-{d:02d}"
        weather = rnd.choice(["晴", "晴", "晴", "阴", "阴", "雨"])
        temp = round(rnd.uniform(12, 26) - (4 if weather == "雨" else 0), 1)
        base = 180 if weather == "晴" else (130 if weather == "阴" else 70)
        weekend = 1.6 if d % 7 in (3, 4) else 1.0
        visitors = int(base * weekend * rnd.uniform(0.85, 1.2))
        wishes = {k: max(1, int(visitors * rnd.uniform(0.05, 0.22))) for k in kinds}
        rows.append(
            {"date": date, "visitors": visitors, "weather": weather, "temp": temp, "wishes": wishes}
        )
    return rows


DASHBOARD_PROMPT = """请设计并实现一个单文件数据仪表盘，主题为“博丽神社 2026 年 10 月参拜与祈愿统计”。

【数据】必须原样使用下面这份数据（不得增删改），直接内嵌在 index.html 里：
{data}

【功能要求】
1. 输出单个文件 index.html（HTML/CSS/JS 全部内联），不得使用任何第三方库、CDN、外链字体或图片。
2. 必须包含 4 个图表：
   (a) 折线图：每日参拜人数随日期变化；
   (b) 柱状图：按星期几（周一至周日）统计的平均参拜人数；
   (c) 环形图或饼图：四种祈愿类型（绘马 / 御神签 / 祈愿铃 / 其他）的总占比；
   (d) 散点图：气温（temp）与参拜人数（visitors）的关系。
3. 交互：提供“起始日期 / 结束日期”两个日期选择器，筛选后 4 个图表必须全部联动更新；鼠标悬停在任一图表的数据点上时显示数值提示。
4. 响应式：窗口宽度变化时自动重排——宽度 ≥ 1200px 时 4 个图表排成一行四列，< 1200px 时两列，< 640px 时单列。
5. 视觉：深色主题、统一配色、标题与图例清晰，数字格式统一。
6. 页面加载后无需任何操作即显示全部图表与默认日期范围（2026-10-01 至 2026-10-30）。

【输出要求】把成果写入当前目录的 index.html；本题允许使用工具（读写文件、运行命令）验证你的作品；不要创建其他文件。"""

# --------------------------------------------------------------------------- #
# 3. SVG icon system
# --------------------------------------------------------------------------- #

SVG_PROMPT = """请设计一套 12 个线性图标的 SVG 图标系统，主题为“博丽神社与幻想乡”，图标依次为：鸟居、赛钱箱、神社铃、纸垂、石灯笼、绘马、扫帚、提灯、神社本殿、枫叶、满月、狐狸面具。

【硬性规范】
1. 输出单个文件 icons.svg（UTF-8）。每个图标必须放在一个 <symbol id="icon-xxx" viewBox="0 0 24 24"> 中，id 使用英文短横线命名（如 icon-torii）。
2. 全部图标统一：stroke-width="1.5"、stroke-linecap="round"、stroke-linejoin="round"、fill="none"，颜色统一使用 currentColor。
3. 每个 <symbol> 内部只能使用 path / circle / rect / line / polyline / polygon，不得使用 <image>、<text> 或任何外链资源。
4. 文件中必须包含一个 <g id="preview"> 预览区：用 <use href="#icon-xxx"> 把 12 个图标按 4×3 网格排开，并为每个图标写上中文标签（<text>，font-size 统一）。
5. 不得出现任何外部引用（http://、https://、外部 xlink:href）。
6. 根 <svg> 必须带 viewBox，且预览区在浏览器中打开后 12 个图标与标签都清晰可见。

【设计要求】图标应具有一致的光学重量与留白，线条简洁，在 24px 尺寸下仍可辨识；同类元素（如所有图标的圆角处理）保持一致。

【输出要求】把成果写入当前目录的 icons.svg；本题允许使用工具验证你的作品；不要创建其他文件。"""

# --------------------------------------------------------------------------- #
# 4. SQLite schema design
# --------------------------------------------------------------------------- #

SQL_PROMPT = """请为“博丽神社参拜与祈愿管理系统”设计一个 SQLite 数据库，并把完整 SQL 写入当前目录的 shrine_db.sql。该文件必须能在 SQLite 3 中从头到尾无错误地执行。

【业务规则】
1. 参拜者 visitors：id、姓名、首次参拜日期。
2. 祈愿 wishes：id、参拜者 id（外键）、类型、祈愿内容、日期。类型只能是 绘马 / 御神签 / 祈愿铃 / 其他 四者之一。
3. 绘马 ema：id、对应祈愿 id（外键，一对一）、是否已挂出、挂出日期。
4. 御神签 omikuji：id、对应祈愿 id（外键，一对一）、签文等级（大吉 / 吉 / 中吉 / 小吉 / 凶）、是否已领取、领取日期（未领取时为 NULL）。
5. 神社活动 events：id、活动名称、活动日期、负责人 id（外键，指向 visitors）。
6. 约束：类型与签文等级必须用 CHECK 约束限制为上述枚举值；日期统一为 'YYYY-MM-DD' 文本格式；所有外键必须显式声明（并在使用前 PRAGMA foreign_keys = ON）；不得存储可由其他表推导出的派生值（例如“是否为常客”）。
7. 索引：为所有外键列建立索引，并为 wishes(date) 建立索引。
8. 种子数据：至少 20 名参拜者、30 条祈愿、10 块绘马、10 支御神签、3 个活动，日期分布在 2026 年 1 月至 10 月之间，数据要看起来真实合理。

【必须提供的三个查询】写在文件末尾，每个查询前用注释标注 -- Q1、-- Q2、-- Q3，每个查询必须是一条可执行的 SQL 语句：
- Q1：统计每个月的祈愿数量（按 'YYYY-MM' 分组），按数量降序排列。
- Q2：找出祈愿数量最多的前 3 名参拜者，输出姓名与祈愿数量，按祈愿数量降序。
- Q3：找出所有尚未领取的御神签，输出签文等级与对应参拜者的姓名。

【输出要求】只允许创建 shrine_db.sql 这一个文件；本题允许使用工具（例如用 sqlite3 命令行）验证你的 SQL 能执行且结果正确。"""

# --------------------------------------------------------------------------- #
# Task registry
# --------------------------------------------------------------------------- #

INCREMENTAL_RULE = """
6. 为避免单次生成过长被网关中断，请分步实现：先写出能运行的最小版本（骨架 + 核心要素），
   再用 Edit 分批追加细节，每次追加不超过 150 行；不要试图在一次回复里写完整份文件。
"""

DESIGNS = [
    {
        "id": "threejs_shrine",
        "title": "Three.js 博丽神社微缩场景",
        "domain": "3D 场景",
        "needs_vendor": True,
        "artifact": "index.html",
        "prompt": SHRINE_PROMPT_BODY + "\n" + SHRINE_OUTPUT_RULES + INCREMENTAL_RULE,
        "rubric": [
            "构图与前后层次（底座、参道、庭院、本殿的高低关系）",
            "神社要素完整度（鸟居/赛钱箱/注连绳/石灯笼/手水舍/绘马架/仓库等）",
            "三渲二风格与配色（轮廓、材质干净度、色彩层次）",
            "灵梦角色（红白巫女服、蝴蝶结、像素风、扫地与跳跃动作、影子）",
            "动效与氛围（树叶/纸垂/铃绳/花瓣/云/灯笼/光点）",
            "技术完成度（无报错、可拖拽旋转缩放、无 UI、性能）",
        ],
    },
    {
        "id": "dashboard",
        "title": "单文件数据仪表盘",
        "domain": "数据可视化",
        "needs_vendor": False,
        "artifact": "index.html",
        "prompt": DASHBOARD_PROMPT.format(
            data=json.dumps(dashboard_data(), ensure_ascii=False, indent=1)
        ) + INCREMENTAL_RULE,
        "rubric": [
            "信息层级与可读性（标题、图例、坐标轴、单位）",
            "图表正确性（4 类图表是否与数据一致）",
            "交互可用性（日期筛选联动、hover 提示）",
            "视觉统一与配色",
            "响应式表现",
        ],
    },
    {
        "id": "svg_icons",
        "title": "SVG 线性图标系统",
        "domain": "图标设计",
        "needs_vendor": False,
        "artifact": "icons.svg",
        "prompt": SVG_PROMPT + INCREMENTAL_RULE,
        "rubric": [
            "一致性（线宽、圆角、光学重量、留白）",
            "可辨识度（24px 下能否看出是什么）",
            "美观度与主题贴合度",
            "规范遵守（symbol/viewBox/stroke/currentColor/preview）",
        ],
    },
    {
        "id": "sql_schema",
        "title": "SQLite 数据库设计",
        "domain": "数据库设计",
        "needs_vendor": False,
        "artifact": "shrine_db.sql",
        "prompt": SQL_PROMPT + INCREMENTAL_RULE,
        "rubric": [
            "规范化与表结构合理性",
            "约束完整性（CHECK / 外键 / 一对一）",
            "索引合理性",
            "种子数据真实性",
            "三个查询的正确性与可读性",
        ],
    },
]

DESIGN_BY_ID = {d["id"]: d for d in DESIGNS}

# --------------------------------------------------------------------------- #
# Static checks (hard, objective)
# --------------------------------------------------------------------------- #

# Namespace URIs (xmlns="http://www.w3.org/2000/svg") are identifiers, not fetches,
# so they must not count as external resources.
EXTERNAL_URL = re.compile(r"https?://(?!127\.0\.0\.1|localhost|www\.w3\.org)", re.I)
UI_TAGS = re.compile(r"<(button|input|select|textarea|a)\b", re.I)
UI_LIBS = re.compile(r"(dat\.gui|lil-gui|stats\.js|stats\.min|tweakpane|leva)\b", re.I)

SHRINE_KEYWORDS = {
    "鸟居": ["鸟居", "torii"],
    "赛钱箱": ["赛钱箱", "saisen", "offering box", "赛銭"],
    "注连绳": ["注连绳", "注連縄", "shimenawa"],
    "纸垂": ["纸垂", "紙垂", "shide"],
    "神社铃": ["铃", "铃绳", "bell", "suzu"],
    "台阶": ["台阶", "石阶", "steps", "stairs"],
    "石灯笼": ["石灯笼", "石灯籠", "lantern", "ishidoro", "toro"],
    "树木": ["树", "tree", "sakura", "樱花", "枫"],
    "灌木": ["灌木", "shrub", "bush"],
    "石块": ["石块", "石头", "rock", "stone"],
    "围栏": ["围栏", "栅栏", "fence", "railing", "栏杆"],
    "手水舍": ["手水舍", "净手", "chozuya", "temizuya"],
    "告示牌": ["告示", "牌", "sign", "notice"],
    "绘马架": ["绘马", "繪馬", "ema"],
    "御神签": ["御神签", "御神籤", "omikuji", "签"],
    "扫帚": ["扫帚", "broom"],
    "落叶花瓣": ["落叶", "花瓣", "petal", "leaf", "leaves"],
    "仓库小屋": ["仓库", "小屋", "社务所", "shrine office", "shed", "storage"],
    "屋顶屋檐": ["屋顶", "屋檐", "roof", "eave"],
    "门扉": ["门扉", "拉门", "door", "shoji"],
    "木地板": ["木地板", "地板", "floor", "deck", "veranda", "缘侧"],
    "灯笼": ["灯笼", "提灯", "chochin", "lantern"],
    "底座": ["底座", "base", "plinth", "pedestal"],
}


def static_check_shrine(text: str):
    checks = {}
    low = text.lower()
    checks["has_canvas"] = (
        "<canvas" in low
        or "createelement('canvas')" in low
        or 'createelement("canvas")' in low
        or "webglrenderer" in low
        or "renderer.domelement" in low
    )
    checks["no_external_url"] = not EXTERNAL_URL.search(text)
    checks["importmap_local_three"] = bool(
        re.search(r'<script[^>]+type=["\']importmap["\'][^>]*>', text, re.I)
        and re.search(r'["\']three["\']\s*:\s*["\']\./vendor/three\.module\.js["\']', text)
    )
    checks["no_ui_tags"] = not UI_TAGS.search(text)
    checks["no_ui_libs"] = not UI_LIBS.search(text)
    checks["has_raf"] = "requestAnimationFrame" in text
    checks["has_shadow"] = bool(re.search(r"shadowMap|castShadow|receiveShadow", text))
    checks["has_orbit_controls"] = bool(re.search(r"OrbitControls|orbitcontrols|drag|旋转|缩放", text))
    checks["has_pixel_character"] = bool(
        re.search(r"CanvasTexture|DataTexture|pixel|像素", text, re.I)
        and re.search(r"Sprite|PlaneGeometry|MeshBasicMaterial|面片|立牌", text)
    )
    found = [k for k, alts in SHRINE_KEYWORDS.items() if any(a.lower() in text.lower() for a in alts)]
    checks["keyword_coverage"] = len(found)
    checks["keyword_total"] = len(SHRINE_KEYWORDS)
    checks["keywords_found"] = found
    checks["keywords_missing"] = [k for k in SHRINE_KEYWORDS if k not in found]
    return checks


def static_check_dashboard(text: str):
    checks = {}
    checks["no_external_url"] = not EXTERNAL_URL.search(text)
    checks["has_svg_or_canvas"] = bool(re.search(r"<svg|createElementNS|getContext\(['\"]2d", text, re.I))
    checks["has_date_inputs"] = bool(re.search(r'type=["\']date["\']', text, re.I))
    checks["has_hover"] = bool(re.search(r"mouse(move|over|enter)|pointermove|tooltip|title=", text, re.I))
    checks["has_responsive"] = bool(re.search(r"@media|resize|matchMedia|flex-wrap|grid-template", text, re.I))
    data = dashboard_data()
    sample = data[0]
    checks["data_embedded"] = (sample["date"] in text) and (str(sample["visitors"]) in text)
    checks["chart_types_hint"] = len(
        [k for k in ("折线", "柱状", "环形", "饼", "散点", "line", "bar", "pie", "donut", "scatter") if k.lower() in text.lower()]
    )
    return checks


def static_check_svg(text: str):
    checks = {"parse_ok": False}
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        checks["parse_error"] = str(exc)
        return checks
    checks["parse_ok"] = True
    ns = {"svg": "http://www.w3.org/2000/svg"}
    symbols = root.findall(".//svg:symbol", ns) or root.findall(".//symbol")
    checks["symbol_count"] = len(symbols)
    checks["symbols_have_viewbox_24"] = all(
        (s.get("viewBox") or "").replace(" ", "").replace(",", "") == "002424" for s in symbols
    )
    checks["root_has_viewbox"] = bool(root.get("viewBox"))
    strokes = set()
    fills = set()
    caps = set()
    joins = set()
    bad_children = []
    for s in symbols:
        for el in s.iter():
            tag = el.tag.split("}")[-1]
            if tag in ("image", "text", "use"):
                bad_children.append(tag)
            if el.get("stroke-width"):
                strokes.add(el.get("stroke-width"))
            if el.get("fill"):
                fills.add(el.get("fill"))
            if el.get("stroke-linecap"):
                caps.add(el.get("stroke-linecap"))
            if el.get("stroke-linejoin"):
                joins.add(el.get("stroke-linejoin"))
    checks["stroke_width_values"] = sorted(strokes)
    checks["fill_values"] = sorted(fills)
    checks["linecap_values"] = sorted(caps)
    checks["linejoin_values"] = sorted(joins)
    checks["symbols_clean_children"] = not bad_children
    checks["no_external_ref"] = not re.search(
        r"https?://(?!www\.w3\.org/|127\.0\.0\.1|localhost)", text, re.I
    )
    preview = root.find(".//svg:g[@id='preview']", ns) or root.find(".//g[@id='preview']")
    checks["has_preview_group"] = preview is not None
    if preview is not None:
        uses = preview.findall(".//svg:use", ns) or preview.findall(".//use")
        texts = preview.findall(".//svg:text", ns) or preview.findall(".//text")
        checks["preview_use_count"] = len(uses)
        checks["preview_label_count"] = len(texts)
    checks["uses_current_color"] = "currentColor" in text
    return checks


def static_check_sql(text: str):
    checks = {}
    checks["has_pragma_fk"] = bool(re.search(r"PRAGMA\s+foreign_keys\s*=\s*ON", text, re.I))
    checks["has_create_table"] = len(re.findall(r"CREATE\s+TABLE", text, re.I))
    checks["has_check"] = len(re.findall(r"CHECK\s*\(", text, re.I))
    checks["has_foreign_key"] = len(re.findall(r"FOREIGN\s+KEY|REFERENCES", text, re.I))
    checks["has_index"] = len(re.findall(r"CREATE\s+(UNIQUE\s+)?INDEX", text, re.I))
    checks["has_q_markers"] = all(m in text for m in ("-- Q1", "-- Q2", "-- Q3"))
    checks["no_external_url"] = not EXTERNAL_URL.search(text)
    return checks


STATIC_CHECKS = {
    "threejs_shrine": static_check_shrine,
    "dashboard": static_check_dashboard,
    "svg_icons": static_check_svg,
    "sql_schema": static_check_sql,
}


def static_check(design_id: str, text: str):
    return STATIC_CHECKS[design_id](text)


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for d in DESIGNS:
        print(f"=== {d['id']} ({d['title']}) prompt {len(d['prompt'])} chars ===")
        print(d["prompt"][:400].replace("\n", " ⏎ "))
        print("  rubric:", len(d["rubric"]), "criteria")
        print()
