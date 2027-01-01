"""
scraper_config.py - 无 RSS 网站的爬虫配置
定义各网站的解析规则
"""

SCRAPER_CONFIG = {
    "semi-insights": {
        "name": "半导体产业观察",
        "url": "http://www.semi-insights.com/",
        "list_selector": "ul.info-news-c li.clearfix.bor",
        "title_selector": "h5.h5 a",
        "url_base": "http://www.semi-insights.com",  # 处理相对链接
        "date_selector": "span.date",
        "date_format": "%Y.%m.%d",  # 日期格式：2026.03.06
    },
    "icsmart": {
        "name": "芯智讯",  # icsmart.cn 是芯智讯（原误标为「半导体行业观察」）
        "url": "https://www.icsmart.cn/",
        "list_selector": "div.entries article",
        "title_selector": "h2.entry-title a",
        "url_base": "https://www.icsmart.cn",
        "date_selector": "time.ct-meta-element-date",
        "date_format": "%Y年%m月%d日",
    },
    "aijiwei": {
        "name": "爱集微",
        "url": "https://laoyaoba.com/jwnews",
        "list_selector": "div#news-list li.card",
        "title_selector": "p.title",
        "url_base": "https://laoyaoba.com",
        "date_selector": "div.time",
        "date_format": "relative",  # 相对时间如 "3 分钟前"
    },
    "lam-research": {
        "name": "Lam Research",
        "url": "https://newsroom.lamresearch.com/blog",
        "list_selector": "ul.wd_item_list li.wd_item",
        "title_selector": "div.wd_title a",
        "url_base": "https://newsroom.lamresearch.com",
        "date_selector": "div.wd_date",
        "date_format": "%B %d, %Y",  # 日期格式：March 09, 2026
    },
    "lumentum": {
        "name": "Lumentum",
        "url": "https://www.lumentum.com/en/newsroom/news-releases",
        "list_selector": "div.news-item, article.news, div.press-release, li.news-item",
        "title_selector": "a",
        "url_base": "https://www.lumentum.com",
        "date_selector": "time, .date, .publish-date, span.date",
        "date_format": "%B %d, %Y",
    },
    "nvidia": {
        "name": "Nvidia News",
        "url": "https://nvidianews.nvidia.com/",
        "list_selector": "div.tiles article.tiles-item",
        "title_selector": "h3.tiles-item-text-title a",
        "url_base": "https://nvidianews.nvidia.com",
        "date_selector": "div.tiles-item-text-date",
        "date_format": "%B %d, %Y",  # 日期格式：March 12, 2026
    },
    "nvidia-dev": {
        "name": "Nvidia Developer Blog",
        "url": "https://developer.nvidia.com/blog/recent-posts/",
        "list_selector": "div.carousel-row__slide.js-post-card",
        "title_selector": "h3.carousel-row-slide__heading a, div.carousel-row-slide__title a, h3.carousel-row-slide__heading",
        "url_base": "https://developer.nvidia.com",
        "date_selector": "span.post-published-date",
        "date_format": "%b %d, %Y",  # 日期格式：Mar 12, 2026
    },
    "intel": {
        "name": "Intel Newsroom",
        "url": "https://newsroom.intel.com/all-news",
        "list_selector": "div.post-result-item-container",
        "title_selector": "h2",
        "url_base": "https://newsroom.intel.com",
        "date_selector": "p.item-post-date",
        "date_format": "%B %d, %Y",  # 日期格式：March 12, 2026
    },
    "coherent": {
        "name": "Coherent Press Releases",
        "url": "https://www.coherent.com/news/press-releases",
        "list_selector": "li.ais-InfiniteHits-item",
        "title_selector": "h3",
        "url_base": "https://www.coherent.com",
        "date_selector": "p",
        "date_format": "%m/%d/%Y",  # 日期格式：03/12/2026
    },
    "iccsz": {
        "name": "讯石光通讯",
        "url": "http://www.iccsz.com/site/cn/ArticleList.aspx?column_id=8f73a5b031da4abf8e806d4c69e89238",
        "list_selector": "ul.main_list li",
        "title_selector": "a",
        "url_base": "http://www.iccsz.com",
        "date_selector": "span.news_date",
        "date_format": "%Y-%m-%d",  # 日期格式：(2026-03-13)
    },
    "broadcom": {
        "name": "Broadcom News",
        "url": "https://www.broadcom.com/company/news",
        "list_selector": "ul.news-list li",
        "title_selector": "a.lnk",
        "url_base": "https://www.broadcom.com",
        "date_selector": "span.news-date",
        "date_format": "%m/%d/%Y",  # 日期格式：03/12/2026
    },
    "broadcom-blog": {
        "name": "Broadcom Blog",
        "url": "https://www.broadcom.com/blog",
        "list_selector": "div.featuredPromo.container",
        "title_selector": "h3",
        "url_base": "https://www.broadcom.com",
        "date_selector": "div.pub_date",
        "date_format": "%B %d, %Y",  # 日期格式：November 12, 2025
    },
    "tweaktown": {
        "name": "Tweaktown News",
        "url": "https://www.tweaktown.com/news/storage/index.html",
        "list_selector": "article.latestpost",
        "title_selector": "h2 a",
        "url_base": "https://www.tweaktown.com",
        "date_selector": "div.content-latestpost-infobar",
        "date_format": "%b %d, %Y",  # 日期格式：Mar 15, 2026
    },
    "barrons": {
        "name": "Barrons Technology",
        "url": "https://www.barrons.com/topics/technology?mod=hp_FEEDS_1_TECHNOLOGY_va",
        "list_selector": "div.c-teaselist__item",
        "title_selector": "h3.c-teaser__title a",
        "url_base": "https://www.barrons.com",
        "date_selector": "time",
        "date_format": "%b %d, %Y",  # 日期格式：Mar 15, 2026
    },
    "bits-chips": {
        "name": "Bits & Chips",
        "url": "https://bits-chips.com/",
        "list_selector": 'div[class*="type-"][class*="post-"]',
        "title_selector": "h2.post-title a, h2.gb-headline-text a",
        "url_base": "https://bits-chips.com",
        "date_selector": "time.entry-date-published, time",
        "date_format": "%d %B %Y",  # 日期格式：2 April 2026
    },
    "imec": {
        "name": "imec Reading Room",
        "url": "https://www.imec-int.com/en/reading-room",
        # 列表数据来自 Drupal 接口 /api/page?route=/en/reading-room，无需 DOM 选择器
        "api_host": "https://drupal.imec-int.com",
        "date_format": "iso",  # 日期格式：2026-10-30 13:00:00
    },
    "usbdev": {
        # 已停用：2026-11-26 从 workflow 的 feed 列表移除。
        # 原因：该源只有逐日软件更新日志表格（无正文、无分析价值），不抓取。
        # 配置保留仅为备查；要恢复需在 rss_to_notion.yml 加回 scraper:usbdev。
        "name": "USBDev.ru 更新日志",
        "url": "https://www.usbdev.ru/news/",
        # 该站没有文章流：WordPress 文章停更在 2020，/feed/ 只有一个 2020 年的 item，
        # 唯一持续更新的内容是 /news/ 页的「文件更新日志」表格（日期 + [+]/[U] + 对象名，无链接、无正文）
        "date_format": "%d.%m.%Y",  # 日期格式：31.10.2026
        "mode": "digest",  # digest=按天聚合成一条；item=表格每一行一条
        "summary_only": True,  # 没有正文页，跳过 fetch_article_content
        # 站点按 IP 归属放行，境外直连 403；出口代理从该环境变量读（GitHub Secrets/Variables 注入）
        "proxy_env": "USBDEV_PROXY",
    },
    "arm": {
        "name": "Arm Newsroom",
        "url": "https://newsroom.arm.com/news",
        # WordPress REST API（与 RSSHub 的 /arm/news、/arm/blog 路由读的是同一组接口）：
        # news = 官方新闻稿/公告（财报、产品、合作），posts = 技术博客，两者都带全量 HTML 正文。
        # 直接读接口而不订阅 RSSHub：本地与 Actions 都能直连，不依赖自建实例的路由版本。
        "endpoints": {
            "news": "https://newsroom.arm.com/wp-json/wp/v2/news",
            "blog": "https://newsroom.arm.com/wp-json/wp/v2/posts",
        },
        "per_page": 20,  # 每个板块单次最多取多少条，两个板块合并后再按时间截到 limit
        "date_format": "iso",  # 日期格式：2026-11-13T10:33:53（date_gmt，本身就是 UTC）
    },
    "qualcomm": {
        "name": "Qualcomm News",
        "url": "https://www.qualcomm.com/news/releases",
        # SPA（AEM + Coveo）：主路径走 sitemap + og:title，兜底用 Playwright 渲染
        "sitemap": "https://www.qualcomm.com/sitemap.xml",
        "date_format": "%B %d, %Y",  # 日期格式：November 04, 2026
    },
    "architectlabs": {
        "name": "Architect Labs Blog",
        "url": "https://architectlabs.com/blog",
        # Next.js 静态站，无 RSS（/feed.xml /rss.xml /index.xml 全 404），
        # 但列表页 HTML 直接渲染：a.group.block 内 h3=标题、time=日期。
        # 博客更新极慢（2026 全年仅 4 篇），抓取成本几乎为零。
        "date_format": "%B %d, %Y",  # 日期格式：November 18, 2026
    },
    "minimax": {
        "name": "MiniMax Research",
        "url": "https://www.minimax.io/blog",
        # Next.js 站，/feed 返回 HTML 不是 XML，无可用 RSS；
        # 列表页渲染 a[class*='BlogList_card']，卡片文本内含 "2026-12-04" 形式的日期。
        # 一手信源：MiniMax 新模型/技术报告都首发在这里。
        "date_format": "%Y-%m-%d",  # 日期格式：2026-12-04
    },
    "zhipu": {
        "name": "Z.ai (智谱)",
        "url": "https://www.zhipuai.cn/blog",
        # 官网是 Next.js RSC 流式数据，HTML 里拿不到文章链接；改走 CMS API
        # /api/articles，含 title_zh / createAt / externalUrl_en / content_zh(Lexical)。
        # z.ai 正文页对静态抓取返回空，正文用 API 里的 Lexical JSON 兜底。
        "date_format": "%Y-%m-%d",  # createAt：2026-11-22T16:00:00.000Z
    },
    "kimi": {
        "name": "Kimi Research (Moonshot AI)",
        "url": "https://www.kimi.com/en/blog",
        # 列表页 HTML 直出：.cards-list .menu-card 内 a[href^='/en/blog/']、
        # h2/h3 标题、p.card-date 日期。featured 槽位是重复条目，取 cards-list 避开。
        "date_format": "%Y-%m-%d",  # 日期：2026-10-24
    },
    "qwen": {
        "name": "Qwen (阿里通义)",
        "url": "https://qwen.ai/blog",
        # qwen.ai 是纯 SPA；qwenlm.github.io/blog/index.xml 虽可用但停在 2025-09。
        # 走前端同款 API /api/v2/article/retrieval?type=qwen_ai&language=en-US，
        # 41 篇含完整 content HTML，正文抽成纯文本放 summary 兜底。
        "date_format": "%Y-%m-%d",  # extra.date：2026-11-16T04:00:00+08:00
    },
    "deepseek": {
        "name": "DeepSeek",
        "url": "https://www.deepseek.com/zh/news/",
        # 列表页 HTML 直出 a[href^='/news/']，卡片内 h2 标题、
        # .text-ds-description 日期、p.ds-text-body-sm 摘要。
        # 页面未声明 charset，必须按 utf-8 解（否则中文全乱码）。
        "date_format": "%Y-%m-%d",  # 日期：2026 年 9 月 10 日 → 2026-09-10
    },
    "mofcom": {
        "name": "中国商务部",
        "url": "https://aqygzj.mofcom.gov.cn/flzc/gzjgfxwj/",
        # 安全与管制局两个一手栏目：
        # 1) flzc/gzjgfxwj：规章及规范性文件（管控名单/关注名单增删、反制措施公告）
        # 2) zhxx：综合信息（新闻发言人答记者问——行政处罚、出口管制政策表态等）
        # 列表页本身 JS 渲染，实际数据走 jpaas 静态发布 API；
        # 文章正文是静态 HTML（div#zoom.art-con）。
        "api_url": "https://aqygzj.mofcom.gov.cn/api-gateway/jpaas-publish-server/front/page/build/unit",
        "api_params": {
            "parseType": "bulidstatic",
            "webId": "b28941ad4e064442856787562c9a4961",
            "tplSetId": "DDBav9QvwJVbs9iznQVmO",
            "pageType": "column",
            "tagId": "信息列表",
            "editType": "null",
            "pageId": "79d6d2c4e44d458180d37dd4f0996645",
        },
        "columns": [
            {
                "name": "规章及规范性文件",
                "url": "https://aqygzj.mofcom.gov.cn/flzc/gzjgfxwj/",
                "api_params": {
                    "parseType": "bulidstatic",
                    "webId": "b28941ad4e064442856787562c9a4961",
                    "tplSetId": "DDBav9QvwJVbs9iznQVmO",
                    "pageType": "column",
                    "tagId": "信息列表",
                    "editType": "null",
                    "pageId": "79d6d2c4e44d458180d37dd4f0996645",
                },
            },
            {
                "name": "综合信息（发言人答记者问）",
                "url": "https://aqygzj.mofcom.gov.cn/zhxx/",
                "api_params": {
                    "parseType": "bulidstatic",
                    "webId": "b28941ad4e064442856787562c9a4961",
                    "tplSetId": "DDBav9QvwJVbs9iznQVmO",
                    "pageType": "column",
                    "tagId": "信息列表",
                    "editType": "null",
                    "pageId": "l7ZyY1f8Xm5ZCsFIS66KU",
                },
            },
        ],
        "date_format": "%Y-%m-%d",  # 日期格式：2026-12-14
    },
    "house-ccp": {
        "name": "美国众议院中国问题特别委员会",
        "url": "https://chinaselectcommittee.house.gov/media/press-releases",
    },
    # ---- 稀土 / 关键矿产（与半导体出口管制互为制衡的政策线）----
    "smm-rare": {
        "name": "上海有色网·稀土",
        # 上海有色网（SMM）稀土频道：稀土金属要闻 + 稀土快讯。
        # 页面是 Next.js SSR，列表数据在 <script id="__NEXT_DATA__"> 的 JSON 里。
        "url": "https://news.smm.cn/l/al/pid/30",
        "live_url": "https://news.smm.cn/live/metal/30",
    },
    "ac-rei": {
        "name": "中国稀土行业协会",
        "url": "https://www.ac-rei.org.cn/",
    },
    "exportcontrol": {
        "name": "中国出口管制信息网",
        # 商务部产业安全与进出口管制局主办的出口管制官方平台
        # （国内动态/国际动态/各方观点；稀土与芯片管制政策在此交集）。
        "url": "https://exportcontrol.mofcom.gov.cn/",
        # 列表接口的 title 字段中文会变成 '?'，只用来取 url ↔ 发布时间，
        # 标题从首页静态 HTML 的 <a title> 拿。
        "api_url": "https://exportcontrol.mofcom.gov.cn/edi_ecms_web_front/front/column/getColumnList",
        "columns": [1, 2, 16],
    },
    # 三星半导体官方 Tech Blog（ISOCELL / HBM / 制程 / 封装技术一手稿）。
    # 站点没有 RSS，列表页靠 AEM 检索接口 insightfinder 异步加载；
    # sitemap.xml 虽有全部 500 篇，但 lastmod 全站统一刷新，无法用于判新旧。
    "samsung-techblog": {
        "name": "Samsung Semiconductor",
        "url": "https://semiconductor.samsung.com/news-events/tech-blog/",
        "api_url": "https://search.semiconductor.samsung.com/semi/insightfinder",
    },
}
