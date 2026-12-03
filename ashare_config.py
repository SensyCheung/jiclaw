"""ashare_config.py - A 股相关性判定，供雪球同步等下游消费。

只做「这篇值不值得发到雪球」的粗筛，不涉及行情、交易或任何投资建议。

两种命中方式：
1. 市场词：标题里出现 A 股市场专有词（A股、沪深、科创板、深交所…）
2. 公司名：命中 A_SHARE_COMPANIES 里的 A 股上市公司名

刻意**不**把「股价」「市值」「IPO」「并购」单独当关键词：这些词在美股/港股新闻里
同样高频，单拎出来会把 AMD、Intel 的稿子误判成 A 股题材。

公司名列表按需增补即可。只用于匹配，不输出代码——避免写错股票代码造成误导。
"""

# A 股（含 A+H 双重上市）半导体 / 电子产业链公司简称。
# 顺序无关，匹配用子串包含。
A_SHARE_COMPANIES = [
    # 制造 / 代工
    "中芯国际", "华虹公司", "华润微", "晶合集成", "芯联集成", "士兰微",
    # 设计
    "兆易创新", "韦尔股份", "紫光国微", "澜起科技", "寒武纪", "海光信息",
    "龙芯中科", "晶晨股份", "瑞芯微", "全志科技", "恒玄科技", "乐鑫科技",
    "圣邦股份", "纳芯微", "思瑞浦", "艾为电子", "芯原股份", "复旦微电",
    "中颖电子", "唯捷创芯", "泰凌微", "裕太微", "力芯微", "英集芯",
    "帝奥微", "芯朋微", "东芯股份", "普冉股份", "聚辰股份",
    # 存储
    "佰维存储", "江波龙", "北京君正",
    # 封测
    "长电科技", "通富微电", "华天科技", "甬矽电子",
    # 设备
    "北方华创", "中微公司", "拓荆科技", "盛美上海", "华海清科", "芯源微",
    "万业企业", "精测电子", "华峰测控", "长川科技", "中科飞测", "屹唐股份",
    # 材料
    "沪硅产业", "安集科技", "江丰电子", "上海新阳", "鼎龙股份", "晶瑞电材",
    "彤程新材", "南大光电", "雅克科技", "有研新材", "立昂微", "神工股份",
    # EDA / IP
    "华大九天", "概伦电子",
    # 光电 / 功率 / 被动件
    "三安光电", "闻泰科技", "TCL中环", "京东方A", "TCL科技", "维信诺",
    "深天马A", "三环集团", "顺络电子", "风华高科",
    # PCB / 组装
    "沪电股份", "生益科技", "深南电路", "兴森科技", "鹏鼎控股", "环旭电子",
    "工业富联", "立讯精密", "蓝思科技",
    # 在审 / 新上市
    "沁恒微",
]

# A 股市场专有词。出现即视为与 A 股相关。
A_SHARE_MARKET_KEYWORDS = [
    "A股", "沪深", "上证", "深证", "创业板", "科创板", "北交所",
    "深交所", "上交所", "沪市", "深市",
]


def _text_of(event: dict) -> str:
    parts = [
        event.get("title") or "",
        event.get("title_cn") or "",
        event.get("entity") or "",
        " ".join(event.get("affected_products") or []),
    ]
    return " ".join(p for p in parts if p)


def match_ashare(event: dict) -> dict:
    """返回 {"related": bool, "companies": [...], "markets": [...]}。"""
    text = _text_of(event)
    if not text:
        return {"related": False, "companies": [], "markets": []}

    companies = [c for c in A_SHARE_COMPANIES if c in text]
    markets = [k for k in A_SHARE_MARKET_KEYWORDS if k in text]
    return {
        "related": bool(companies or markets),
        "companies": companies,
        "markets": markets,
    }


def is_ashare_related(event: dict) -> bool:
    return match_ashare(event)["related"]
