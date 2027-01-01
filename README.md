# jiclaw - RSS 和网页爬虫聚合器

自动抓取 RSS 源、网站内容和 Twitter 推文，通过 AI 生成摘要并写入 Notion，支持推送到 Telegram 和 Discord。

## 项目结构

```
jiclaw/
├── jiclaw_core.py          # 核心功能模块
├── jiclaw_scraper.py       # 网页爬虫模块（semi-insights 等）
├── jiclaw_twitter.py       # Twitter 爬虫模块（twstalker.com）
├── jiclaw_telegram.py      # Telegram 推送模块
├── jiclaw_discord.py       # Discord 推送模块
├── telegram_config.py      # Telegram 配置
├── discord_config.py       # Discord 配置
├── scraper_config.py       # 爬虫网站配置
├── twitter_config.py       # Twitter 账号配置
├── jiclaw.py               # 单次运行入口
├── jiclaw_local.py         # 循环运行入口
├── requirements.txt        # Python 依赖
└── .github/workflows/      # GitHub Action 配置
```

## 使用方法

### 本地运行

```bash
# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium

# 设置环境变量
export ZHIPU_API_KEY="your_zhipu_api_key"
# 可选：再配一个免费模型分担限流（不配则只用智谱）
export GEMINI_API_KEY="your_gemini_api_key"
export NOTION_API_KEY="your_notion_api_key"
export NOTION_DATABASE_ID="your_notion_database_id"

# 单次运行
python jiclaw.py "https://feed.com/rss.xml" scraper:semi-insights twitter:paurooteri

# 循环运行（默认每 15 分钟）
python jiclaw_local.py "https://feed.com/rss.xml" twitter:paurooteri

# 自定义间隔
export RSS_INTERVAL_SECONDS=3600
python jiclaw_local.py twitter:paurooteri
```

### GitHub Action

1. 在 GitHub 仓库设置中配置 Secrets：
   - `ZHIPU_API_KEY` - 智谱 AI API 密钥
   - `GEMINI_API_KEY` - Google AI Studio API 密钥（可选，免费；不填则只用智谱）
   - `NOTION_API_KEY` - Notion API 密钥
   - `NOTION_DATABASE_ID` - Notion 数据库 ID
   - `TELEGRAM_BOT_TOKEN` - Telegram Bot Token（可选）
   - `TELEGRAM_CHAT_ID` - Telegram 频道/群组 ID（主群组，可选）
   - `TELEGRAM_CHAT_ID_OTHER` - Telegram 频道/群组 ID（others 群：中文原文 + 非半导体文章，可选）
   - `DISCORD_BOT_TOKEN` - Discord Bot Token（可选）
   - `DISCORD_CHANNEL_ID` - Discord 频道 ID（可选）

2. （可选）配置 Variables：
   - `RSS_INTERVAL_SECONDS` - 抓取间隔（秒），默认 3600
   - `GEMINI_MODEL` - Gemini 模型名，默认 `gemini-3.1-flash-lite`
   - `LLM_MODE` - `fallback`（按 `LLM_PROVIDER_ORDER` 顺序，默认 Gemini 优先、失败/限流才切智谱）/ `balance`（两家轮询分摊）
   - `LLM_PROVIDER_ORDER` - provider 优先级，默认 `gemini,zhipu,compat`（Gemini 优先）
   - `LLM_REQUEST_INTERVAL` - 每篇之间的主动限速秒数，默认 `1`

3. 推送代码后会自动运行，或手动触发

**注意**：Secrets 在 GitHub 仓库的 **Settings** → **Secrets and variables** → **Actions** 中配置。

## 配置

### 1. 爬虫网站配置

编辑 `scraper_config.py` 添加新网站：

```python
SCRAPER_CONFIG = {
    "semi-insights": {
        "name": "半导体产业观察",
        "url": "http://www.semi-insights.com/",
        "list_selector": "ul.info-news-c li.clearfix.bor",
        "title_selector": "h5.h5 a",
        "url_base": "http://www.semi-insights.com",
        "date_selector": "span.date",
        "date_format": "%Y.%m.%d",
    },
    "tweaktown": {
        "name": "Tweaktown News",
        "url": "https://www.tweaktown.com/news/storage/index.html",
        "list_selector": "article.latestpost",
        "title_selector": "h2 a",
        "url_base": "https://www.tweaktown.com",
        "date_selector": "div.content-latestpost-infobar",
        "date_format": "%b %d, %Y",
    },
}
```

### 1.1 USBDev.ru（更新日志源，需俄罗斯出口）

`scraper:usbdev` 抓的是 <https://www.usbdev.ru/news/>，**这个站没有新闻流**：

- WordPress 文章停更在 2020-07，`/feed/` 里只有一个 2020 年的 item（等于死链）
- `/articles/`、`/reviews/` 都是静态索引页
- 唯一持续更新的是 `/news/` 页的**文件更新日志表格**：`31.10.2026 | [+] | Maxio MAS0902 Utility v2.12`，
  无链接、无正文，实测 2232 条 / 534 天

所以按天聚合成一条，而不是一条记录一条：

```
title:   USBDev.ru update log — 2026-10-31 (1 item)
summary: - [新增] Maxio MAS0902/MAS0901 MP/Sorting Tool A.0.08.014 [B0KB-T190103]
link:    https://www.usbdev.ru/news/#2026-10-31   ← 按天去重
```

- `limit` = 取最近多少天；`summary_only: True` 让它跳过正文抓取（否则会把整张表当正文喂给模型）
- 想改成每条一行，把 `scraper_config.py` 里 `usbdev` 的 `"mode"` 改为 `"item"` 即可
- **代价**：同一天后续新增的条目不会再补写（当天那条已按日期去重）。该站现实节奏约 1–2 条/天，可接受

**反爬**：站点按 IP 归属放行，中国大陆直连、真实 Chromium、Cloudflare 类代理出口实测**全部 403**
（连 `/robots.txt` 都 403），只有俄罗斯住宅 IP 能拿到 200。因此：

- GitHub Actions（Azure 机房 IP）必须走代理，在仓库 **Variables** 里配 `USBDEV_PROXY`
  （形如 `http://user:pass@host:port`）
- 未配置时代码会打印 `HTTP 403：该站只允许俄罗斯 IP 访问` 后返回空列表，不影响其他源
- 代理是 MITM 证书时可用 `USBDEV_INSECURE=1` 关闭校验（默认校验）

### 1.2 SemiAnalysis（必须订阅 newsletter 子域的 feed）

订阅地址是 **`https://newsletter.semianalysis.com/feed`**，不要写主站的 `https://semianalysis.com/feed/`：

| 地址 | 状态 |
|---|---|
| `semianalysis.com/feed/` | HTTP 200，但停更在 **2025-09-16**（`wp-json/wp/v2/posts` 同样停在那天），是旧的 WordPress 存档 |
| `newsletter.semianalysis.com/feed` | 20 篇、约 7 周跨度，最新 2026-11-12，约 2 篇/周，`<content:encoded>` 含全文 |

- 主域名走 Automattic CDN，中国大陆 IP 一律 403（`wordpress.com` 也一样，属 CDN 层面按地域拦，
  非本站反爬）；**GitHub Actions 的美国 runner 为 200**。`newsletter.` 子域没有这个限制，本地直连也能拿到。
- 文章链接形如 `https://newsletter.semianalysis.com/p/<slug>`，`fetch_article_content()` 实测能拿到
  **1.2 万–9.2 万字符**的正文（付费墙之后的部分本来就不在 HTML 里，不涉及绕墙）。
  故该源**不要**加进 `USE_RSS_SUMMARY_FEEDS`：feed 的 `<description>` 只有 20–190 字符的副标题，
  只用摘要会让模型瞎编。
- `FEED_POLICIES`（`jiclaw_core.py`）给这个源单独设了两条口径：
  `max_age_days=7`（首次接入不要把 7 周存档一次性灌进 Notion/Telegram）、
  `content_max_chars=24000`（长文截断后再送免费档模型）。其他 feed 行为不变。
- Notion 的站点名映射为 `SemiAnalysis`；`article_rules.json` 的 `paywall_finance` 画像按 host 后缀
  命中 `newsletter.semianalysis.com`，因此**不进公众号贴图队列、不自动发布**（`queue.enabled=false`）。

### 1.3 Arm Newsroom（新闻稿 + 技术博客）

`scraper:arm` 抓 <https://newsroom.arm.com>，两个板块合在一起，按日期取最新 10 条：

| 板块 | 接口 | 内容 | 体量 |
|---|---|---|---|
| 新闻稿 | `/wp-json/wp/v2/news` | 财报、产品发布、合作公告 | 330 篇 |
| 博客 | `/wp-json/wp/v2/posts` | 技术解读（CSS、PC、物理 AI…） | 567 篇 |

**为什么不订阅 RSSHub**：RSSHub 的 `/arm/news`、`/arm/blog` 路由 **2026-11-13 才合入 master**，
自建实例部署在这之前，实测 `/arm/*` 一律 404（返回 RSSHub 欢迎页）；`rsshub.app` 公共实例
则返回 403「会逐步限制 feed reader 访问，仅供测试」。而 `newsroom.arm.com` 本身
在中国大陆、GitHub Actions 都能直连（实测 0.5s），所以直接读它和 RSSHub 相同的 WP REST 接口。

- 条目字段：`title`（REST 的 `title.rendered` 去标签）、`link`、`summary`（`excerpt.rendered` 纯文本）、
  `published`（`date_gmt`，本身就是 UTC）、`published_date`
- 正文照常抓：`fetch_article_content()` 实测 news 约 1.0 万字符、blog 约 1.3 万字符
- Notion 站点名映射为 `Arm Newsroom`
- 公众号队列：host 未登记在 `article_rules.json`，落到 `default` 画像（`queue.enabled=false`），
  **不进贴图队列、不自动发布**。想让它进队列，在 `article_rules.json` 加画像并登记 `newsroom.arm.com`
- 只看某个专题（如 `silicon`）：在 `scraper_config.py` 的 `arm` 里加 `"topics": [<专题 id>]`，
  专题 id 可从 `https://newsroom.arm.com/wp-json/wp/v2/topics?slug=silicon` 取

> 自建实例以后升级到 ≥ 2026-11-13 的版本后，也可以把工作流里的 `scraper:arm` 换成
> `https://<实例>/arm/news` 与 `https://<实例>/arm/blog` 两条 URL。**二选一**，
> 不要同时开——两边读的是同一批文章，会重复调模型。

### 2. Twitter 账号配置

编辑 `twitter_config.py` 添加新账号：

```python
TWITTER_ACCOUNTS = {
    "paurooteri": {
        "name": "Pauro Ooteri",
        "username": "paurooteri",
    },
    "elonmusk": {
        "name": "Elon Musk",
        "username": "elonmusk",
    },
}
```

### 3. 环境变量

| 变量名 | 说明 | 必需 | 默认值 |
|--------|------|------|--------|
| `ZHIPU_API_KEY` / `GEMINI_API_KEY` | 至少配一个模型密钥 | 是（二选一） | - |
| `GEMINI_MODEL` | Gemini 模型名 | 否 | `gemini-3.1-flash-lite` |
| `ZHIPU_MODEL` | 智谱模型名 | 否 | `GLM-4.7-Flash` |
| `LLM_MODE` | `fallback` 主备 / `balance` 轮询分摊 | 否 | `fallback` |
| `LLM_PROVIDER_ORDER` | provider 顺序，如 `zhipu,gemini` | 否 | `gemini,zhipu,compat` |
| `LLM_REQUEST_INTERVAL` | 每篇之间主动限速（秒） | 否 | `1` |
| `OPENAI_COMPAT_API_KEY` / `OPENAI_COMPAT_BASE_URL` / `OPENAI_COMPAT_MODEL` | 接任意 OpenAI 兼容服务（Groq、硅基流动、OpenRouter 等） | 否 | - |
| `NOTION_API_KEY` | Notion API 密钥 | 是 | - |
| `NOTION_DATABASE_ID` | Notion 数据库 ID | 是 | - |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token | 否 | - |
| `TELEGRAM_CHAT_ID` | Telegram 频道/群组 ID（主群组：外文原文的半导体文章） | 否 | - |
| `TELEGRAM_CHAT_ID_OTHER` | Telegram 频道/群组 ID（others 群：中文原文 + 非半导体文章） | 否 | - |
| `DISCORD_BOT_TOKEN` | Discord Bot Token | 否 | - |
| `DISCORD_CHANNEL_ID` | Discord 频道 ID | 否 | - |
| `RSS_INTERVAL_SECONDS` | 抓取间隔（秒） | 否 | 900 |
| `USBDEV_PROXY` | usbdev.ru 的俄罗斯出口代理（该站只放行俄区 IP） | 否 | - |
| `USBDEV_INSECURE` | 设为 `1` 时不校验 usbdev.ru 的 TLS 证书（代理做 MITM 时用） | 否 | - |
| `TIMEZONE_OFFSET` | 时区偏移（小时数） | 否 | 0 |

### 3.1 多模型配置（免费额度扩容）

免费档模型都有 RPM / RPD 限制，站点数量上来后单靠智谱很容易撞 `429 您的账户已达到速率限制`。
现在支持同时配置多个模型，一家报错就自动切到另一家：

| 模式 | 行为 |
|---|---|
| `LLM_MODE=fallback`（默认） | 按 `LLM_PROVIDER_ORDER` 顺序逐个尝试，默认 Gemini 优先、失败/限流才切智谱。Gemini 进入 60 秒冷却期间，文章全部由智谱接手 |
| `LLM_MODE=balance` | 每篇选「最久没用过」的模型，主动把请求摊到两家，吞吐最高；想最大化容量时改成这个 |

> 想切回智谱优先：把仓库 Variable `LLM_PROVIDER_ORDER` 设为 `zhipu,gemini,compat` 即可，无需改代码。

某个 provider 返回 429 / 5xx 会进入 60 秒冷却，Key 无效则冷却 10 分钟；
Gemini 模型名 404 时会自动降级到 `gemini-flash-latest` 等候选。
每篇日志会打印 `使用模型：gemini:gemini-3.1-flash-lite`，Notion 的 `LLM` 字段也记录实际使用的模型。

**验证是否生效**：每次运行开头都有 `Check LLM providers` 步骤，逐个打印各模型的
`[OK]` / `[FAIL]`（端点可达性、Key 有效性、模型名是否正确），失败不阻断抓取。
在 Actions 页面手动 **Run workflow** 时：

- `probe_only=true`：只自检、不抓取，约 2 分钟结束，日志立即可读；Gemini 失败时会自动
  列出该 Key 可见的所有模型并逐个试调，直接告诉你该用哪个模型名
- `llm_mode=balance`：强制两家分摊，用一次完整运行确认 Gemini 真在处理文章

> **模型名注意**：Google 对新建项目不再开放 `gemini-2.5-flash`（实测 404），
> 默认已设为实测可用的 `gemini-3.1-flash-lite`；想换更强的模型，先用 `probe_only` 探测，
> 再把模型名填进 Variables 的 `GEMINI_MODEL`。

**申请 Gemini 免费 Key**

1. 打开 <https://aistudio.google.com/>，用 Google 账号登录
2. 左侧 **Get API key** → **Create API key**（免费，不需要信用卡）
3. 在 GitHub 仓库 **Settings → Secrets and variables → Actions** 新增 Secret `GEMINI_API_KEY`
4. 下一次运行即生效，无需改代码；不填这个 Secret 时行为和以前一样（只用智谱）

Gemini 走官方 OpenAI 兼容端点 `https://generativelanguage.googleapis.com/v1beta/openai/`，
复用现有 `openai` SDK，没有新增依赖。免费层大致 **10–15 RPM / 250–1500 RPD**（不同模型不同，
以 AI Studio 的 Rate limit 页面为准）。

> **两点注意**
> - Google 端点在中国大陆**直连不通**。GitHub Actions 的 runner 在境外不受影响；
>   本地运行需要代理，或直接 `LLM_PROVIDER_ORDER=zhipu` 只用智谱。
> - Google 免费层的 prompt 可能被用于产品改进；如果内容敏感，别把正文发给它。
> - 也可以不配 Gemini，改用 `OPENAI_COMPAT_*` 接 Groq / 硅基流动 / OpenRouter 的免费模型，机制完全相同。

**时区配置说明：**

- **GitHub Action**：设置为 `0`（服务器使用 UTC 时间）
- **本地运行（北京时间）**：设置为 `8`

```bash
# GitHub Action（UTC 时间）
TIMEZONE_OFFSET=0

# 本地运行（北京时间转 UTC）
export TIMEZONE_OFFSET=8
python jiclaw.py scraper:aijiwei
```

**Telegram 配置说明：**

推送目标按「原文语言 → 行业分类」两级判定，**原文语言优先**：

1. **原文为中文的文章**：无条件推送到 `TELEGRAM_CHAT_ID_OTHER`（others 群），即使模型判定它是半导体文章。主群组只保留外文原文（由模型译成中文）的稿件。
2. 原文非中文时，再用 AI 行业分类结果分流：
   - **半导体行业文章**（芯片/IC、晶圆制造、设备材料、存储、封装、EDA、光刻等）→ `TELEGRAM_CHAT_ID`
   - **非半导体文章**（家电、消费电子整机、泛科技/软件、游戏、汽车整车等）→ `TELEGRAM_CHAT_ID_OTHER`

中文判定由 `jiclaw_telegram.py` 的 `is_chinese_original_text()` 完成，**只依据抓取到的原始标题 / 正文 / RSS 摘要**，绝不使用模型生成的 `title_cn` / `summary_cn`（它们恒为中文）。规则：标题汉字 ≥ 4 且占「汉字+拉丁字母」≥ 30% 即判中文；标题是英文但正文以中文为主时，用正文前 600 字兜底（先剥 HTML 标签，≥ 12 汉字且占比 ≥ 50%），避免英文文章里几处中文引文被误判。线上日志会打印实际路由，便于核对：`[Telegram] 路由：中文原文 → others 群组`。

> 若未配置 `TELEGRAM_CHAT_ID_OTHER`，非半导体文章**以及中文原文文章**都会被**剔除**（不推送），只保留外文原文的半导体文章推送到主群组。
> 若希望所有文章都推送到同一个群组，将 `TELEGRAM_CHAT_ID_OTHER` 设为与 `TELEGRAM_CHAT_ID` 相同即可。
> 分类采用「拿不准就归其他群组」的保守策略：模型返回缺失、无法识别的取值，一律走 `TELEGRAM_CHAT_ID_OTHER`；叠加语言规则后，主群组只保留「原文非中文 + 判定明确的半导体文章」。
> **ID 写错不会被静默吞掉**：只填了后 10 位（如 `3824126934`）或漏了负号时，代码会自动补成 `-1003824126934` 并在日志里提示；若补全后仍 `chat not found`，会回落用原值再试一次（兼容私聊用户 ID）。`403 Forbidden` 不会重试，那是 Bot 没进群/没发帖权限。

**GitHub Actions 配置：**

1. 在 GitHub 仓库页面，进入 **Settings** → **Secrets and variables** → **Actions**
2. 点击 **New repository secret**，添加以下 Secrets：
   - `TELEGRAM_BOT_TOKEN` - 从 @BotFather 获取的 Bot Token
   - `TELEGRAM_CHAT_ID` - 主群组的频道/群组 ID（外文原文的半导体文章，通常以 `-100` 开头）
   - `TELEGRAM_CHAT_ID_OTHER` - others 群的频道/群组 ID（中文原文 + 非半导体文章，可选）
3. 推送代码后会自动运行，或手动触发 workflow

**本地运行配置：**

1. 在 Telegram 中搜索 `@BotFather`，发送 `/newbot` 创建新 Bot
2. 按照提示设置 Bot 名称和用户名，获取 `BOT_TOKEN`
3. 创建频道或群组，将 Bot 添加为管理员
4. 获取频道/群组 ID（频道 ID 通常以 `-100` 开头）
   - 方法：将 Bot 拉入频道后发送一条消息，然后访问 `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates` 查看 `chat.id`
5. 设置环境变量：
   ```bash
   # Linux/macOS
   export TELEGRAM_BOT_TOKEN="1234567890:ABCdefGHIjklMNOpqrsTUVwxyz"
   export TELEGRAM_CHAT_ID="-1001234567890"
   export TELEGRAM_CHAT_ID_OTHER="-1009876543210"
   
   # Windows PowerShell
   $env:TELEGRAM_BOT_TOKEN="1234567890:ABCdefGHIjklMNOpqrsTUVwxyz"
   $env:TELEGRAM_CHAT_ID="-1001234567890"
   $env:TELEGRAM_CHAT_ID_OTHER="-1009876543210"
   
   # Windows CMD
   set TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
   set TELEGRAM_CHAT_ID=-1001234567890
   set TELEGRAM_CHAT_ID_OTHER=-1009876543210
   ```

**测试 Telegram Bot：**

```bash
python jiclaw_telegram.py
```

**Discord 配置说明：**

**GitHub Actions 配置：**

1. 在 GitHub 仓库页面，进入 **Settings** → **Secrets and variables** → **Actions**
2. 点击 **New repository secret**，添加以下 Secrets：
   - `DISCORD_BOT_TOKEN` - 从 Discord Developer Portal 获取的 Bot Token
   - `DISCORD_CHANNEL_ID` - 频道 ID（数字，不带引号）
3. 推送代码后会自动运行，或手动触发 workflow

**本地运行配置：**

1. 访问 [Discord Developer Portal](https://discord.com/developers/applications)，创建新应用
2. 进入 **Bot** 页面，点击 **Reset Token** 获取 Bot Token
3. 在 **OAuth2 → URL Generator** 中，选择 `bot` 权限，复制生成的链接到浏览器打开
4. 将 Bot 邀请到你的服务器
5. 在服务器中右键点击频道，选择 **复制频道 ID**（需要开启开发者模式）
   - 开启开发者模式：用户设置 → 高级 → 开发者模式
6. 设置环境变量：
   ```bash
   # Linux/macOS
   export DISCORD_BOT_TOKEN="MTIzNDU2Nzg5MDEyMzQ1Njc4OQ.GJKLmN.OpQrStUvWxYz"
   export DISCORD_CHANNEL_ID="1234567890123456789"

   # Windows PowerShell
   $env:DISCORD_BOT_TOKEN="MTIzNDU2Nzg5MDEyMzQ1Njc4OQ.GJKLmN.OpQrStUvWxYz"
   $env:DISCORD_CHANNEL_ID="1234567890123456789"

   # Windows CMD
   set DISCORD_BOT_TOKEN=MTIzNDU2Nzg5MDEyMzQ1Njc4OQ.GJKLmN.OpQrStUvWxYz
   set DISCORD_CHANNEL_ID=1234567890123456789
   ```

**测试 Discord Bot：**

```bash
python jiclaw_discord.py
```

## 风险事件抽取（供下游风险平台消费）

摘要 prompt 在原有 `category / tags / title_cn / summary_*` 之外，额外抽取一个 `risk_event` 对象，
用于对接半导体风险监控类平台（如 SEISMIQ）。**同一次模型调用产出，不额外消耗额度。**

字段与枚举定义在 `jiclaw_core.py` 的 `_RISK_EVENT_TYPES` / `_HAZARD_CLASSES`：

| 字段 | 说明 |
|------|------|
| `is_risk_event` | 是否是「影响供应链/产能/经营连续性」的具体事件；纯技术、评测、观点类为 `false` |
| `event_type` | `labor_dispute` `natural_disaster` `power_outage` `fire_explosion` `water_shortage` `material_shortage` `export_control` `litigation` `capacity_disruption` `mna` `earnings` `technology_release` `supply_shortage` `geopolitical` `other` |
| `hazard_class` | `operational` `natural` `regulatory` `financial` `technology` `market` `other` |
| `entity` | 主体公司，统一中文通用名（首次附英文原名），如 `美光科技(Micron)` |
| `site` | 厂区/地点，中文，如 `桃园厂`、`Fab 18` |
| `country_region` | 国家/地区中文名 |
| `lat` / `lon` | 事件地点的 WGS84 十进制度坐标；只在厂区位置公开且唯一确定时给，否则 `null`（禁止估算） |
| `severity` | `0.0-1.0`；≥0.8 全线停产/重大灾害，0.4-0.7 部分产线受影响，≤0.3 局部摩擦 |
| `affected_products` | 受影响品类数组，如 `["HBM","DRAM"]` |
| `occurred_at` | 事件发生日期，`YYYY-MM-DD` 或 `YYYY-MM`，不确定为 `null` |

**模型输出的容错**：`_normalize_risk_event()` 会把中文枚举（「劳资纠纷」「停电」）、大小写/连字符变体、
0-100 分的 severity、`"0.65"` 字符串、数组包装等统一收敛成固定 schema；不认识的枚举降级为 `other`，
保证下游入库不会因脏值报错。

**日期校正**：中文新闻常用「11月5日」省略年份，实测模型会把 2026 的事件写成 2024。
`published_date` 会作为锚点传给模型；`_fix_event_year()` 再兜一层（仅同月、年份偏早且差距 ≤2 年时改），
避免把真旧闻改坏。

**落地方式**：命中风险事件的文章追加写入 `risk_events/risk_events-YYYY-MM-DD.jsonl`
（路径可用 `RISK_EVENTS_DIR` 覆盖），一行一条，字段与上表一致并附加 `post_id / dedup_key / url / title / title_cn /
source / published_at / llm / ingested_at`。GitHub Actions 每次运行都会把它作为产物上传
（`risk-events-<run_id>`，保留 30 天），下游按天拉取即可。

`dedup_key` 是 `entity + event_type + occurred_at` 的哈希，给下游做**软去重**：同一事件常被多家媒体同时报道
（实测美光停建被两个源各抽一条），同键可归为一簇。它不是权威 id——实体名写法不同（"美光" / "美光科技(Micron)"）会算出不同的键。

**判定口径（会持续按实测噪声调整）**：

- `earnings` 只认坏消息（下调指引、不及预期、亏损、裁员），营收增长 / 符合预期不算风险事件
- 常规制程量产、新品发布属于日常经营，没有明确产能或供应链冲击时 `is_risk_event` 为 `false`
- `entity` 禁止泛称（"存储巨头"、"某晶圆厂"、"业内人士"），定位不到具体主体时给 `null`
- 厂区火灾、爆炸、起火等安全事故一律判 `fire_explosion`，即使报道重点在停产、缺货或供应链冲击（后果写进 `affected_products` / `severity`，不要改判 `capacity_disruption`）。汇总层还会按标题把历史误标的同类事件归一回火灾口径

本地验证：

```bash
python -c "from jiclaw_core import check_llm_generation; check_llm_generation()"
python export_risk_feed.py --dir risk_events   # 重新汇总 latest.json
```

### 稳定数据端点（下游直接拉取，无需密钥）

工作流会把分片和汇总结果 commit 回仓库，所以下游只要 GET 一个固定地址即可，
不用碰会过期、且下载需鉴权的 Actions artifact：

```
https://raw.githubusercontent.com/SensyCheung/jiclaw/main/risk_events/latest.json
```

已实测 `HTTP 200` 且响应头为 `Access-Control-Allow-Origin: *`，浏览器端可直接跨域 fetch，无需密钥。
若后续 raw 请求被限流，可自行套一层 CDN（例如 `cdn.jsdelivr.net/gh/...`），
但该路径**本项目未验证可达性**，且 CDN 有缓存延迟，实时告警场景请优先用 raw。

`latest.json` 结构：`schema_version / generated_at / count / feed / events[]`。
`feed` 里写明裁剪策略（`max_age_days` / `max_events` / `dedup` / `sorted_by`），
下游不必猜数据口径；目前 `schema_version = 2`。
`export_risk_feed.py` 会做三件事：

1. **多源同题归并**：同一事件被多家媒体报道时合成一条，原始 URL 全留在 `sources[]`，
   `source_count` 是报道源数。实测美光停建的两篇报道判成了不同 `event_type`
   （`labor_dispute` 因 / `capacity_disruption` 果），现在合为一簇，
   `primary_event_type` 取优先级更高的「结果」类，两种类型都保留在 `event_types[]`。
2. **实体名容错**：`美光` / `美光科技(Micron)` 归一后同簇；旧数据里的泛称「存储巨头」
   与真名对不上时，用厂区 `site` 兜底合并，并让真名覆盖泛称。
3. **幂等 + 裁剪**：事件内容没变就不重写 `latest.json`（否则每小时一次空提交）；
   只保留最近 90 天、最多 500 条，按发生日期与严重度倒序。

前端接入示例（raw.githubusercontent.com 允许跨域）：

```js
const FEED = "https://raw.githubusercontent.com/SensyCheung/jiclaw/main/risk_events/latest.json";
const { events } = await (await fetch(FEED)).json();
// 入库前用 dedup_key 或 post_id 判重；severity >= 0.6 可视为需告警的高影响事件
const alerts = events.filter(e => e.severity >= 0.6);
```

> 归并是**保守的**：必须有相同的发生日期与灾种，且主体名互相包含（或泛称+同厂区）才合并。
> 泛称已在 prompt 层禁掉，所以新数据主要走实体名匹配这条路径。

## 自定义 RSSHub：Bloomberg 作者源

Bloomberg 作者页反爬严格，官方 `rsshub.app` 不稳；订阅走自建实例
`https://rsshub-demo.cautious-menu.workers.dev`，路由用 RSSHub 官方的
`/bloomberg/authors/:id/:slug/:source?`，第三段固定 `rss`（直接取 Bloomberg 作者的
`.rss`，比 lineup API 稳）。当前订阅 4 位作者，前三位长期写半导体，第四位补华盛顿政策线：

| 作者 | 分工 | id / slug |
|------|------|-----------|
| Ian King | 美国半导体记者：Nvidia / Intel / 出口管制 / 芯片股 | `AB1M_8ht4mM/ian-king` |
| Debby Wu | 亚洲科技：台积电、美光、存储与供应链 | `ATjxWD012Wk/debby-wu` |
| Catherine Thorbecke | 亚洲科技专栏：TSMC / Rapidus / 芯片地缘 | `AWztaihZGwI/catherine-thorbecke` |
| Maggie Eastland | 华盛顿 AI 政策 / 出口管制：BIS 规则、白宫 AI 行政令、芯片关税、对华芯片销售 | `AW4Bhiwn1Ms/maggie-eastland` |

Mark Gurman（苹果公司动向）、Matt Levine（金融）、John Authers（宏观）等也有作者 feed，
但内容与半导体无关，不订阅，避免污染首页。

**金融时报半导体栏目（官方直连，不走 RSSHub）**：`https://www.ft.com/semiconductors?format=rss`
——25 条，`?format=rss` 是 FT 官方接口，响应快（<1s）、无反爬。FT 的作者页也可用
`https://www.ft.com/{slug}?format=rss`（已验证 Richard Waters / Robin Wigglesworth / Kana Inagaki），
但 Kana Inagaki 近期偏汽车，故只订栏目源。

**为什么 NYT / CNBC / WSJ 没有作者源**：自建 RSSHub 的这几个命名空间都没有作者路由——
NYT 只有 `/:lang?`（中英文版）、WSJ 只有 `/:lang/:category?`、CNBC 只有 `/rss/:id?`（官方频道 ID），
实测 `/nytimes/author/xxx`、`/wsj/author/xxx`、`/cnbc/author/xxx` 均返回 404/503。
官方作者页 `nytimes.com/by/{slug}?format=rss` 又被 DataDome 403。
Google News 的 `news.google.com/rss/search?q={作者}+site:{域名}` 能按作者抓到最新条目，
但链接是跳转页、正文常抓不到（WSJ/NYT 付费墙），只能拿到标题级信息，故未默认订阅。

**两个必须知道的特性**：

1. **慢源**：RSSHub 会串行抓取 20 篇文章全文，实测每个 feed 约 **60–65 秒**才返回。
   探测时 timeout 至少给 120–180 秒，45 秒会误判成不可用；生产路径用
   `feedparser.parse(url)`（无显式超时），可以正常等到。
2. **不要二次抓正文**：RSSHub 已把全文写进 `content:encoded`，而 `bloomberg.com`
   正文对 runner 返回 403。该域名已加进 `USE_RSS_SUMMARY_FEEDS`，直接用 RSS 内容；
   `get_website_name()` 也按 `/bloomberg` 前缀把 Notion 的 Website 还原成 `Bloomberg`，
   否则会显示成 `rsshub-demo`。

## Hacker News 半导体热门文章

用 hnrss.org 的关键词+热度 feed，按 `points` 门槛筛出真正上了热度的帖子：

```
https://hnrss.org/newest?q=chip&points=50
https://hnrss.org/newest?q=nvidia&points=50
https://hnrss.org/newest?q=semiconductor&points=50
```

- `points=50` 是热度门槛，过滤掉无人问津的投稿；三个关键词覆盖芯片/英伟达/半导体产业。
- 条目 `link` 指向**原文外链**（TechCrunch、CNBC、FT、arxiv 等），正文走通用抓取；
  `comments` 字段是 HN 讨论页，不入正文。
- HN 再怎么按关键词搜也混大量泛科技/软件内容（"GPU 框架""AI 编程"），所以 `hnrss`
  已加进 `TITLE_PRESCREEN_SITES`，在标题阶段用模型批量剔除不相关文章。
- **瞬时 502**：hnrss.org 对短时间连续请求会返回 502（返回 HTML 错误页，feedparser
  解析成 0 条却不报 bozo）。`_parse_feed()` 对 `hnrss.org` 的空结果做一次 5 秒后重试。
  生产路径每个源之间要过 LLM 分析，间隔远超 5 秒，正常不会触发。

官方 `news.ycombinator.com/rss` 返回 419、自建 RSSHub 的 `/hackernews/rss` 返回 503，
故不用这两条。

## The Elec（韩国 thelec.net）

韩国半导体产业源。2026-12 站点改版，三条都变了，旧配置会静默抓到 0 条：

1. **Feed URL**：旧的半导体栏目 feed `thelec.net/rss/S1N3.xml` 已失效
   （301 → `www.thelec.net/rss/S1N3.xml` → 404）。官网首页现在只声明一个 feed：
   `https://cdn.thelec.net/rss/gn_rss_allArticle.xml`（전체기사 = 全部文章）。
2. **站名映射**：`cdn.thelec.net` 归回 `thelec`，保持 Notion Website 字段不变、
   且让标题预判按 `thelec` 命中。
3. **正文选择器**：`section#user-container` 换成 `section#articleViewCon > div.article-body`，
   旧选择器取不到正文（`fetch_site_specific_content` 两个都试，兼容旧版）。

新 feed 是**全文章**：50 条里只有约 10 条标 `Semiconductor`，其余是电池/国防/IT/家电。
所以 `thelec` 已加进 `TITLE_PRESCREEN_SITES`，在标题阶段批量剔除非半导体，
避免正文级分类被噪声淹没、也省模型调用。feed 本身约 224KB、抓取约 26 秒，
在 `_parse_feed` 的 180 秒超时内。

## 日本媒体：EE Times Japan / MONOist（ITmedia 系）

日本半导体产业源此前是空白（只有韩国 thelec / etnews）。实测日本主流媒体基本不开 RSS：
共同社 `kyodo.co.jp/feed/` 虽返回 200，但内容是**企业公关稿 + 生活新闻**（观光、日历、
别家公司发布会），10 条，对半导体选题无用；`47news.jp` 403、`jiji.com` 403、
`nikkei.com` / `nikkan.co.jp` / `xtech.nikkei.com` 均 404、TSS 电视新广岛与 RCC 无 RSS。
所以地方工厂事故类社会新闻目前**没有可用的 RSS 渠道**。

真正可用的是 ITmedia 系的两个专业垂直源（同一域名按路径区分）：

| 媒体 | RSS | 定位 |
|------|-----|------|
| EE Times Japan | `https://rss.itmedia.co.jp/rss/2.0/eetimes.xml` | 日本半导体产业核心源：20 条，商社业绩、NAND 排名、SEMICON Japan、EDA/设备 |
| MONOist | `https://rss.itmedia.co.jp/rss/2.0/monoist.xml` | 制造业视角：30 条，工厂/产线/生产设备，含电子部品，对工厂类事件有补充 |

- 两者正文页（`eetimes.itmedia.co.jp`）能正常抓取（HTTP 200）。
- MONOist 混杂食品机械/化学设备/汽车产线，已加进 `TITLE_PRESCREEN_SITES`（小写 `monoist`）
  走标题级模型预过滤；EE Times Japan 纯度高，不预过滤。
- `get_website_name()` 按 `rss.itmedia.co.jp` 的路径分流，避免两个源都显示成同一个站名。

## Ken Shirriff's Blog（righto.com）

`https://www.righto.com/feeds/posts/default?alt=rss`——Ken Shirriff 的芯片逆向工程博客，
Blogger 官方 RSS，25 条、响应 <1s。内容纯度极高的半导体源：拆解 Intel 8087、 vintage DTL
芯片、开关电容滤波器等，用显微镜和 X 光逐层分析die。用 `?alt=rss` 而非 Atom 版（`?alt=rss`
返回 RSS 2.0，feedparser 解析更稳）；条目 link 是 `http://` 但正文页能正常抓取。
`get_website_name()` 把 `righto.com` 映射成 "Ken Shirriff's Blog"。

## Architect Labs 官方博客（scraper）

Frostbite / Redwood 这类"AI 端到端设计芯片"的一手发布源。该站无 RSS
（`/feed.xml`、`/rss.xml`、`/blog/index.xml` 全 404），Next.js 静态页但列表 HTML
直接渲染，用 `scraper:architectlabs` 抓 `a.group.block` 下的 `h3` 标题与 `time` 日期。
博客更新极慢（2026 全年 4 篇），主要价值是抢首发。

## MiniMax 官方 Research 博客（scraper）

MiniMax 发新模型、发技术报告的一手信源。`www.minimax.io/blog` 没有可用 RSS
（`/feed` 返回的是 HTML 页面而非 XML），但列表页直接渲染，用 `scraper:minimax`
抓 `a[class*='BlogList_card']`——卡片文本形如 `{标题} 2026-12-04 Learn More >`，
日期用正则从文本里取，类名带 CSS Modules hash 所以用前缀匹配。

这正是「MiniMax M4 首次用昇腾 950DT / 真武 M890 跑推理」那条消息的源头：
2026-12-04 官方发布 78 页技术报告，中文媒体（智能纪元AGI、全天候科技、
律动BlockBeats）当天跟进，公众号里的"刷屏"稿基本都是二手转述。
`get_website_name()` 把 `minimax.io` 映射成 "MiniMax"。

> 这类「国产算力适配大模型」的消息，源头是模型公司自己的发布，而不是芯片/供应链媒体，
> 所以之前的订阅结构（全是硬件侧）会漏。

## 其余国产大模型官方源（scraper）

和 MiniMax 同一逻辑，补了四家模型公司的**一手发布源**：

| scraper | 源 | 抓取方式 | 备注 |
|---|---|---|---|
| `scraper:zhipu` | 智谱 / Z.ai | 官网 CMS API `/api/articles` | 页面是 Next.js RSC 流式数据，HTML 拿不到链接；正文是 Lexical JSON，抽成纯文本放 summary |
| `scraper:kimi` | 月之暗面 Kimi | `kimi.com/en/blog` HTML | `.cards-list .menu-card` 内取标题/日期/链接，featured 槽位是重复条目要避开 |
| `scraper:qwen` | 阿里通义 Qwen | `qwen.ai/api/v2/article/retrieval` | blog 是纯 SPA；`qwenlm.github.io/blog/index.xml` 虽有 RSS 但停在 2025-09，已弃用 |
| `scraper:deepseek` | DeepSeek | `deepseek.com/zh/news/` HTML | 页面未声明 charset，须显式按 utf-8 解，否则中文全乱码 |

一个共性坑：**这些站的文章正文页对静态抓取常常拿不到内容**（SPA / RSC 数据都在 script 里）。
所以 scraper 在列表阶段就把 API 返回的正文（Lexical JSON / content HTML）抽成纯文本写进
`summary`；主流程 `fetch_article_content` 返回空时会回退到它，摘要质量不受影响。

这四家 + MiniMax 都不加标题预过滤——内容是大模型发布而非芯片产业，若加进
`TITLE_PRESCREEN_SITES` 会被判成 non-semiconductor 全部跳过。

## 中国商务部出口管制公告与发言人答记者问（scraper:mofcom）

`aqygzj.mofcom.gov.cn`——商务部**安全与管制局**的两个一手栏目，出口管制消息的
**最早出处**（央广网、新华社、共同社等转载全部指向它）：

| 栏目 | 覆盖内容 | 典型案例 |
|---|---|---|
| `/flzc/gzjgfxwj/`「规章及规范性文件」 | 管控名单/关注名单增删、反制措施公告 | 2026 年第 68 号公告将德国辛德豪瑟材料（Sindlhauser Materials，ASML 间接供应商）移出管控名单 |
| `/zhxx/`「综合信息」 | 商务部新闻发言人答记者问（行政处罚、出口管制政策表态） | 2026-12-23 对信越（长汀）科技、赣州三德稀土违规出口金属镓罚款约 4.45 亿元 / 7355.18 万元 |

两栏目按「各栏目内部时间降序 + 栏目间轮询」合并，避免高频栏目把公告挤掉。

- **无 RSS**：`rss.xml` 全 404。列表页是 JS 渲染空壳，数据走 jpaas 静态发布 API
  `/api-gateway/jpaas-publish-server/front/page/build/unit`（各栏目的 `pageId` / `api_params`
  见 `scraper_config.py` 的 `mofcom.columns`），返回 JSON 里的 `data.html` 是一段 `<ul>`，
  按 `<a href>` + 同级 `[YYYY-MM-DD]` 解析。
- **正文**：文章页 `div#zoom.art-con` 是静态 HTML，`fetch_article_content` 里
  `fetch_site_specific_content` 对 `mofcom.gov.cn` 连同文号/发文日期一起抽。
- **站名映射**：`get_website_name()` 把 `mofcom.gov.cn` 归到「中国商务部」。
- **译名**：`TERM_GLOSSARY` 收了「辛德豪瑟材料 ↔ Sindlhauser Materials」，防止音译走样。

## 美国众议院中国问题特别委员会新闻稿（scraper:house-ccp）

`chinaselectcommittee.house.gov`——美国众议院「中国问题特别委员会」（Select Committee
on the CCP）的新闻稿，对华芯片/设备出口管制政策的一手发布源。

- **为什么加**：2026-11-20 听证会《Outproducing the CCP: Restoring American
  Manufacturing》上，前英特尔 CEO 基辛格（Pat Gelsinger）的书面证词
  “We must move swiftly to end DUV machine sales to China” 最早公开出处就在这里
  （证词 PDF 在 `docs.house.gov`，听证页 `/Committee/Calendar/ByEvent.aspx?EventID=119593`）；
  12 月 Semafor《Future Proof》播客（12-16）重提后中文媒体才铺开（爱集微 12-26、芯智讯 12-27）。
  委员会官网的听证通知/开幕词是 HTML，但 DUV 那句只印在证词 PDF 里，新闻稿列表是最早能稳定抓的入口。
- **无 WAF、静态 HTML（Drupal）**：列表页 `div.views-row`，标题 `div.h3 a`，日期
  `div.col-auto`（`December 23, 2026` → `%B %d, %Y`），导语 `div.evo-press-release__body`；
  正文页交给通用 `fetch_article_content`（实测抽到约 2KB 完整稿）。翻页为 `?page=N`。
- **只收 `/media/press-releases/`**：同一份报告/调查会在 `/media/reports/`、
  `/media/investigations/` 再挂一份（标题相同、URL 不同），不过滤就会入库两条。
- **必须做标题预筛**：新闻稿约一半是纯政治议题（新疆、黎智英、台湾、圣诞致辞），
  站名已加入 `TITLE_PRESCREEN_SITES`；预筛提示词同时补了「出口管制/实体清单/法案/走私执法」一档，
  否则《House Passes … Export Control Legislation》这类标题会被判成不相关。
- **站名映射**：`get_website_name()` →「美国众议院中国问题特别委员会」。
- **没接的**：Semafor（12 月这轮的媒体起点）无 RSS、news sitemap 仅存 48 条，
  且 12-16 的配套文章写的是 AI 模型监管，DUV 那句只在播客音频里，抓网页也拿不到。

## 稀土 / 关键矿产平台（scraper:smm-rare / ac-rei / exportcontrol）

稀土管制与半导体管制相互制衡（中国以稀土/关键矿产反制，美国以设备与芯片限制施压）：
稀土出口管制、中重稀土与 0.1% 域外规则、中美吉隆坡联合安排等，都会直接落到半导体材料
与先进制程供应上。三个源分别覆盖「行业资讯平台 + 行业协会 + 官方出口管制平台」：

| scraper | 源 | 抓取方式 | 覆盖内容 |
|---|---|---|---|
| `scraper:smm-rare` | 上海有色网·稀土 | Next.js `__NEXT_DATA__` JSON | 稀土要闻 60 条/页 + 稀土快讯 30 条/页，按 `pubDate` 倒序合并 |
| `scraper:ac-rei` | 中国稀土行业协会 | 首页静态 HTML（`td[onclick^='view(']`） | 通知公告 / 国内要闻 / 国际资讯；剔除「关于召开/举办…」会务通知 |
| `scraper:exportcontrol` | 中国出口管制信息网（商务部产业安全与进出口管制局） | 首页静态 HTML + 列表接口 `getColumnList` 补日期 | 国内动态 / 国际动态 / 各方观点（稀土、镓锗锑、芯片管制问答） |

- **不加 `TITLE_PRESCREEN_SITES`**：稀土稿（配额、管制、海外矿山）大多不是「半导体公司新闻」，
  标题预筛会批量判不相关。是否半导体交给正文分类 category（判 other 仍入库，只是 Telegram 走其他群组）。
- **SMM 两个列表互不重叠**：`news.smm.cn/l/al/pid/30`（要闻）与 `news.smm.cn/live/metal/30`
  （快讯）是两套稿子，合并去重后按 `pubDate` 倒序取前 limit；`pubDate` 是 Unix 秒（UTC），
  比只有日期的 `date` 更精确（`published_date` 优先用它）。
- **ac-rei 首页表格顺序**：`table.tab_news_table[0]`=通知公告、`[1]`=协会动态（不收）；
  `table.card_news_table[0]`=国内要闻、`[1]`=国际资讯、`[2..]`=价格指数/政策法规等（不收）。
  文章页 URL `/article/<uuid>`，正文在 `div.news_info`（部分通知只有 iframe 嵌的 PDF，正文会短）。
- **exportcontrol 的坑**：首页静态 HTML 的 `<a title>` 才有标题；日期来自 POST
  `/edi_ecms_web_front/front/column/getColumnList`（data: pageNumber/columnID/title）。
  该接口响应头声明 `ISO-8859-1`，且 title/content 的中文已损坏成 `?`，**只能用 url 与
  publishTimeStr**；文章页正文在 `div.u-art-box div.bd`，页面响应头 `text/html` 没带 charset，
  `fetch_article_content` 已对 `exportcontrol.mofcom.gov.cn` 强制按 utf-8 解码。
- **正文抽取**：`fetch_site_specific_content` 新增 SMM（`div.news-detail-main-article` /
  `div[class*='newsLiveDetailContent']`）、ac-rei（`div.news_info`）、exportcontrol
  （`div.u-art-box div.bd`；该分支必须放在 `mofcom.gov.cn` 分支之前，否则会被 `div#zoom` 分支漏掉）。
- **站名映射**：`news.smm.cn`/`smm.cn` →「上海有色网」，`ac-rei.org.cn` →「中国稀土行业协会」，
  `exportcontrol.mofcom.gov.cn` →「中国出口管制信息网」。
- **标题预筛提示词**补了「关键矿产/稀土与芯片交叉」一档：其它开了预筛的源（house-ccp、thelec 等）
  遇到稀土出口管制/镓锗锑管制稿时不会被误杀。
- **没接的**：生意社 100ppi（每日报价为主、政策含量低）、USGS（405 反爬）、亚洲金属网（付费墙）、
  中国稀土集团/北方稀土官网（公司新闻，非政策平台）。

## 国外稀土 / 关键矿产平台（RSS）

与国内三源互补，覆盖英文语境下的稀土价格、海外矿山/磁材项目与欧美政策（2026-12 接入）：

| feed | 源 | 覆盖内容 | 特殊口径 |
|---|---|---|---|
| `mining.com/commodity/rare-earth/feed/` | MINING.COM · Rare Earth | 稀土项目、价格、出口管制、海外供应链 | 无 |
| `mining.com/category/critical-minerals/feed/` | MINING.COM · Critical Minerals | 关键矿产政策/融资（镓锗、石墨、锂等） | 无 |
| `rareearthexchanges.com/news/feed/` | Rare Earth Exchanges · News | 美国稀土供应链垂直媒体，日更，常有芯片/磁材政策稿 | `content_max_chars: 12000` |
| `agmetalminer.com/feed/` | MetalMiner | 金属供应链与价格分析 | `include_keywords` 过滤 |
| `ec.europa.eu/commission/presscorner/api/rss?language=en&pagesize=30` | 欧盟委员会新闻稿 | 关键原材料法案、战略项目、出口管制 | `include_keywords` 过滤，`pagesize=30` 拉长窗口 |

- **新增 `include_keywords` 口径**（`FEED_POLICIES` + `get_feed_items`）：标题或摘要命中任一关键词才入库，
  在 `entries[:limit]` 切片**之前**过滤——否则综合源前 10 条常被无关稿占满，对口的稿子根本轮不到。
- **mining.com 的 UA 坑**：`feedparser` 默认 UA 被它直接 403（解析出 0 条，只报 `mismatched tag`），
  `FEED_POLICIES["mining.com"]["user_agent"]` 配了浏览器 UA，`_parse_feed` 按该口径带 UA 请求。
- **站名映射**：`mining.com` → MINING.COM，`rareearthexchanges.com` → Rare Earth Exchanges，
  `agmetalminer.com` → MetalMiner，`ec.europa.eu` → 欧盟委员会。
- **mining.com**：两条 feed 有重叠，靠 POSTID 去重；rare-earth feed 偶尔混入 tag 串台的铜/锂稿
  （「Chile copper」「spodumene price」），与 SMM 一样属可接受噪音。正文走通用 `extract_main_content`，
  实测能抽到 2,000–5,700 字符。
- **Rare Earth Exchanges 用 `/news/feed/` 而不是主 `/feed/`**：主 feed 按修改时间排，最新 10 条
  大多是「Metal Melting Points Chart」「Rocket Launch Pad Guide」这类常青科普页，会反复刷屏；
  新闻稿在 `/news/feed/`（当天更新，如「Japan's $2.3 Billion Deep-Sea Rare Earth Gamble」）。
  长文按 1.2 万字符截断，避免摘要模型输出被顶断（实测最长一篇返回找不到 JSON）。
- **欧盟新闻稿**：每天几十条全领域发布，用 `include_keywords` 只留 rare earth / critical raw material /
  关键矿产元素等；正文抽取失败时自动退回 RSS 摘要（摘要只含导语一两句，仍可用于总结）。
- **没接的**：Fastmarkets / Argus / Benchmark / S&P Global（付费墙或无可用 RSS）、
  Nikkei Asia（通用 feed 且条目不提供发布时间）、InvestorIntel→InvestorNews（已转向铜/油/铀）、
  Mining Technology / The Assay（以金铜勘探为主）、SCMP（境外 runner 未验证）、
  USGS（405 反爬）。

> RSSHub 的 feed 标题取自首篇文章的第一作者，合著稿件可能显示成别人
> （Debby Wu 的 feed 曾显示 `Bloomberg - Molly Schuetz`）；条目本身正确，不影响入库。
>
> 另外，`feedparser.parse(url)` 本身没有超时，慢源偶发不响应会把整轮 Actions 挂死；
> `jiclaw_core._parse_feed` 已给抓取设 180 秒上限并恢复全局 socket 设置。
>
> **已知问题**：Notion `tags` 是 multi_select，LLM 每造一个新标签就新增一个 select 选项，
> 线上该属性已涨到 499KB，触顶后 Notion 返回 400 拒绝整条页面。
> `create_notion_page` 现在遇到 `maximum size` 会去掉标签重试一次，保证文章本体入库；
> 彻底解决需要清理未使用的 tags 选项，或把标签收敛到固定词表。

新增作者：从作者页 URL `https://www.bloomberg.com/authors/{id}/{slug}` 取 id 与 slug，
先用只读探测确认可用，再加进 `rss_to_notion.yml` 的 URL 列表：

```bash
# 借 GitHub Actions 的境外网络（本地到 *.workers.dev 不通）
gh workflow run rss_to_notion.yml --ref main \
  -f probe_only=true -f probe_timeout=180 \
  -f "probe_feed=https://rsshub-demo.cautious-menu.workers.dev/bloomberg/authors/{id}/{slug}/rss"

# 本地能连外网时直接跑
python probe_feeds.py --timeout 180 "<feed url>"
```

`probe_feeds.py` 打印 HTTP 状态、feed 标题、条目数与前三条标题；加 `--feedparser`
可复现生产代码的 `feedparser.parse(url)` 路径。`probe_author_pages` 输入可从文章页
HTML 里提取 `/authors/{id}/{slug}` 链接（反爬拦截时拿不到，需另找作者页 URL）。

## 三星半导体官方 Tech Blog（scraper:samsung-techblog）

`semiconductor.samsung.com/news-events/tech-blog/` 是三星 ISOCELL 图像传感器、
HBM / SOCAMM2 内存、先进封装与制程技术的一手技术博客，没有 RSS。

- **抓取方式**：列表页由 AEM 检索接口异步加载，直接调
  `https://search.semiconductor.samsung.com/semi/insightfinder`，参数取自页面隐藏表单
  （`site=semi`、`category=newsroom`、`subcategory=tech blog.webinar`、
  `stage=prd`、`sort=Newest`），返回 `title` / `description` / `pageUrl` / `publishDt`。
- **为什么不用 sitemap**：`sitemap.xml` 虽列出 501 篇 tech-blog，但所有条目的
  `<lastmod>` 都被全站统一刷成同一天，无法辨别新旧，容易误抓几年前的旧稿。
- **正文**：静态 HTML，通用 `fetch_article_content` 可抽到约 2 万字符。
- **站名映射**：`semiconductor.samsung.com` → `Samsung Semiconductor`（SemiVoice 的
  `/author/<来源>` 页与补录条目共用同一来源名）。
- **历史文章补录**：`notion_add_article.py --preset samsung-deeppix-part-2 --mode apply`
  （POSTID 与抓取链路一致，幂等跳过重复）。

## Notion `tags` 选项治理

`tags` 是 multi_select：写入一个库里不存在的 name，Notion 会**自动新建一个选项**。
旧 prompt 允许模型「列表没有合适的就提取正文公司名」，长期累积到 **5859 个选项 /
651KB**（官方建议整个 schema ≤ 50KB），新文章写入开始返回
`400 database schema has exceeded the maximum size`，整条页面被拒。

**收敛到固定词表**（`jiclaw_core.py`）：`CANDIDATE_TAGS` 是唯一数据源（43 个标签），
既生成 prompt 的 `[Candidate Tags]`，也在 `create_notion_page` 里经 `normalize_tags()`
硬过滤 —— 归一大小写/空白、去重、最多 3 个、自造词一律丢弃。要加标签只改这一处，
`PROHIBITED_TAGS` 里的词永远不写入；这样选项数不会再增长。

**历史选项清理**（`notion_tags_cleanup.py`，密钥由 Actions Secrets 注入）：

```bash
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_tags=probe    # 只读统计 + 备份
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_tags=dry-run  # 预演
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_tags=apply    # 清理并自动恢复页面标签
# 从某次 run 的备份单独恢复标签
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_tags=restore -f tags_backup_run=42922769007
```

备份 `tags_options_backup.json` 含全部选项与**页面级标签映射**，由 workflow 上传为
artifact 保留 90 天（本地 `.gitignore` 忽略）。`apply` 幂等：零引用选项少于 20 个
（`MIN_ZERO_REF_TO_CLEAN`）时直接跳过 —— 因为每轮清理都会删掉大部分仍被引用的选项
再靠 `restore` 重建，为几个新垃圾跑一轮不划算。`tags_keep_min` 默认 1，
脚本会自动适配 API 上限。

三个实测坑，别再踩：

1. **选项名匹配忽略大小写/空格**。库里有 `chiplet` 时再新增 `Chiplet` 会 400
   `duplicates not allowed`；页面写入 `Chiplet` 本来就会复用 `chiplet`。
2. **PATCH database 的 `options` 数组最多 100 项**，且它是「完整保留列表」——
   未列出的选项会被移除。脚本会自动抬高 `tags_keep_min` 直到满足上限。
3. **移除选项会连带清掉页面上的标签值**（官方文档说不会，实测会）。所以 `apply`
   在清理后立即按清理前快照把标签逐页写回；写回不存在的 name 时 Notion 自动重建
   该选项，最终状态等价于「只删零引用选项」，页面数据零损失。

2026-11-11 执行结果：清掉 5454 个零引用选项，`tags` 属性 651,632 → 44,441 bytes，
选项 5859 → 405 个（全部仍被页面引用）；中途 277 个页面的标签被连带清掉，已用备份
全部补回，逐页校验缺失 0 条。随后完整抓取 run `42926440829` 成功：68 条新文章写入
Notion，`写入 Notion 失败` / `maximum size` / `去掉标签后重试` 均为 0；再次 `apply`
复跑时的「清理 → 自动恢复」逐页校验也显示全部标签值完好。

## HotorNot / 首页收录口径

Notion 的 `HotorNot` 是 select，选项为 `Not / Hot / Home / noHome`（**注意驼峰**，
写成 `nohome` 会凭空造出一个新选项）。`create_notion_page` 默认写 `Home`，三类例外：

| 值 | 类型 | 例子 | 判定 |
|----|------|------|------|
| `Not` | 招投标流程公告 | 爱集微「【中标】…中标候选人公示」「…成交结果公告」 | `is_nothot_article()`：`【中标/招标/采购/成交…】` 前缀，或「交易动作 + 流程文书」 |
| `Not` | 企业获奖 / 榜单宣传稿 | 优迅股份荣膺「2027 IC 风云榜」领航奖、晶艺半导体荣获「年度技术突破奖」、微容科技蝉联「广东省制造业单项冠军」 | `is_nothot_article()`：同一标题同时出现荣誉动词（荣获/荣膺/蝉联/入选/上榜…）+ 奖项名词（奖/榜单/称号/荣誉/领航…）。市场排名稿（「蝉联超算榜首」「续领跑 NAND」）不算 |
| `noHome` 整站口径 | kitguru（游戏资讯）、electronicsforu（招聘帖） | | `NOHOME_WEBSITES` |
| `noHome` 周期性栏目 | Seeking Alpha「政治与市场 11/8/26」「1-Minute Market Report」「国债收益率快照」、Tom's Hardware Premium 周报 | | 显式栏目名 `_NOHOME_COLUMN_PATTERNS` |
| `noHome` 其他源站周期栏目 | Electronics Weekly 时事通讯订阅页、bits-chips「阅读最新一期杂志」、IFA 2026 展会图文 | | 「系列键」在同一源站出现 ≥2 次，且标题带日期/期号或栏目词 |

`Not` 与 `noHome` 的区别：**`Not` 仍收录进库、仍在首页出现，只是 SemiVoice 首页压成一行
只显示标题**（来源 + 标题 + 时间，不渲染摘要/封面/标签/分享）；`noHome` 是完全不进首页。
`Not` 判定排在半导体保护之前——中标公示/获奖稿标题里常带「半导体/光模块」项目名，否则会被误判成 `Home`。
但 `noHome` 整站口径优先级最高：`resolve_hotornot()` 与回填脚本都先排除 `NOHOME_WEBSITES`，
避免 kitguru 的获奖游戏稿被 `Not` 拉回首页。招投标规则与 SemiVoice `utils/ranking.ts` 的
`isBidNotice` 同一口径：只挡公告体裁，不挡「海光 C86 中标工行 30 亿」这类真正的商业新闻；
获奖规则刻意不收「冠军/榜首/第一名」，避免误伤市场排名类产业新闻。

`title_series_key()` 会把 `Politics And The Markets 11/8/26` 与 `... 10/26/26` 归一成
同一个系列键 —— 按完整标题去重是识别不出这种「周期性重复」的。发现新栏目时，
把栏目名加进 `_NOHOME_COLUMN_PATTERNS` 即可，不用改判定逻辑。

**半导体内容一律保留 `Home`**：`category=semiconductor`、标题含半导体主题词或公司名、
`tags` 含半导体标签，都优先保护，避免把湾芯展、光互连、瑞萨财报这类产业新闻踢出首页。

历史页面批量修正（`notion_hotornot.py`，密钥由 Actions Secrets 注入，本地无需保存 token）：

```bash
# 默认 target=nohome（周期栏目）
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_hotornot=probe     # 只读排查
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_hotornot=dry-run   # 预演增量
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_hotornot=apply     # 批量写入
# 招投标公告 → Not：加 -f notion_hotornot_target=nothot
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_hotornot=dry-run -f notion_hotornot_target=nothot
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f notion_hotornot=apply -f notion_hotornot_target=nothot
```

`apply` 幂等：已是目标值的页面会跳过。2026-11-09 首次执行更新 67 条、失败 0 条，
库内 `noHome` 由 358 条增至 425 条（总 10000 条），复跑预演新增 0 条。

## 标题硬过滤：促销 / 导购稿

Tom's Hardware 的 feed 是「产业新闻 + 电商促销」混排，黑五 / 网一 / Prime Day 期间一天能推
好几条纯导购稿，例如：

> One of the best gaming headsets plummets to just $78 at Amazon in unmissable Black Friday deal

这类稿没有产业信息，送模型只是白烧额度，还会污染首页与电报群。因此在**标题阶段用正则直接剔除**：
不抓正文、不调模型、不入 Notion、不推送，日志打印「标题规则过滤（tomshardware）：N 条…」并逐条列出标题。

判定在 `jiclaw_core.py` 的 `is_deal_title()`，先命中任一条正则即跳过：

| 信号 | 例子 |
|---|---|
| 大促节日 | Black Friday / Cyber Monday / Prime Day / Prime Big Deal Days |
| 导购句式 | `best|huge|epic|unmissable|early … deal` |
| 零售渠道 | `deal … at|from|on Amazon / Best Buy / Newegg / Walmart` |
| 折扣量化 | `30% off` / `Save $200` / `coupon` / `promo code` / `24% Discount` |
| 降价句式 | `drops|falls|plummets|slashed|discounted … $199.99` |
| 半价 / 触底价 | `for Half Price` / `for just $32.99` / `lowest-ever price of just $56` / `its lowest price ever at $249.99` |
| 双条件兜底 | 标题同时含 `$价格` 与促销词（deal/sale/off/save/discount/coupon/bundle/half…） |

**不误杀**是这套规则的设计前提，所以刻意做了两处收窄：

- 促销词表**不含裸 `price` / `prices`**——`GPU prices hit $2,000 on the black market`、
  `DRAM prices rise 20% in Q4` 是正经产业新闻，只带价格没有促销词的一律放行；
- 单独出现 `deal` 不算命中（`TSMC signs a deal with Apple` 保留），必须叠加促销 / 渠道语境。

只对 `TITLE_BLOCK_SITES`（当前仅 `tomshardware`）生效，名单外 30+ 源完全不受影响。
以后要把同类站（如 tweaktown、servethehome 的促销稿）一起过滤，把站名加进这个集合即可，
不需要改判定逻辑。

> 2026-11-23 用当时 feed 的 15 条真实标题回归：7 条促销稿（Corsair 触控屏降价、Switch 2 黑五套装、
> Razer 半价、Keychron 触底价、YubiKey 30% off、罗技 24% Discount 等）全部命中跳过，
> 8 条产业 / 评测 / 趣味稿（TSMC 停供、AI 设计 CPU、Lenovo 评测等）无一误杀。

## 标题级非半导体过滤

etnews / kitguru / laoyaoba（爱集微）这三个源里混着大量游戏、家电、美妆、招聘、考试类内容。
被判为非半导体的条目在**标题阶段**直接跳过：不抓正文、不调正文模型、不入 Notion、不推送，
日志打印「标题判定为非半导体内容，跳过收录」，每批结束汇总跳过条数。

判断由**大模型批量完成**（`jiclaw_core.py` 的 `_prescreen_titles`）：把整批标题（20 条一批）
一次性交给模型，要求它只返回「不相关」的序号，因此 etnews 一轮 10 条**只花 1 次调用**，
而不是 10 次。判定标准写在 `_TITLE_PRESCREEN_PROMPT` 里，覆盖中/英/韩三语：

| 判为相关 | 判为不相关 |
|---|---|
| IC 设计、晶圆制造与代工、设备与材料、存储（DRAM/NAND/HBM）、先进封装与测试、EDA/IP、光刻、功率/模拟/射频/传感器芯片、光通讯器件 | 汽车整车、家电、消费电子整机（手机/笔记本/外设/显示器/扫地机）、游戏、娱乐、体育 |
| 半导体公司的财报、并购、产能、技术路线、供应链、人事变动 | 政治、社会、招聘、美食、旅游、楼市、考试；纯财经宏观；企业治理公告（组织机构调整、董事会决议、股东大会、关联交易） |

- **拿不准判不相关**，与正文级 `category` 的口径一致。
- **降级**：模型不可用（限流/无 Key）或输出无法解析时**整批放行**，交给正文级 `category`
  判定兜底。宁可多花一次正文调用，也不误杀真半导体新闻。
- 只对 `TITLE_PRESCREEN_SITES` 里的站生效，其余 30+ 源不受影响，仍走正文分类。

## 推送到 SEISMIQ

`push_to_seismiq.py` 把 `latest.json` 推到 `POST https://seismiq-api.jijibot.workers.dev/api/webhook`。
在工作流里位于汇总之后、commit 之前，失败不阻断抓取。

**鉴权**：主 token 存于 GitHub 仓库 Secret **`SEISMIQ_WEBHOOK_SECRET`**——名字容易误解，
里面存的其实是 `Authorization: Bearer <主token>` 的值，**不是** HMAC 签名密钥。
工作流把它注入到脚本的 `SEISMIQ_WEBHOOK_TOKEN` 环境变量；未配置时自动跳过，不报错。
本地运行用 `SEISMIQ_WEBHOOK_TOKEN` 环境变量传入，或放在已 gitignore 的 `.env` 里；
脚本不读取、不打印 token 值。只有 SEISMIQ 侧**确实开启了** HMAC 校验时，才另设
`SEISMIQ_HMAC_SECRET`，脚本会对每批 raw body 计算 `X-Webhook-Signature: sha256=<HMAC-SHA256>`；
不设就不发签名头。

```bash
python push_to_seismiq.py --dry-run          # 只打印 payload，核对映射
python push_to_seismiq.py --limit 2          # 小批试推
python push_to_seismiq.py                   # 全量（靠 dedupe_key 幂等）
python push_to_seismiq.py --include-news     # 显式开启资讯通道（默认关闭）
```

只验证真实写入、跳过 9 分钟抓取：

```bash
gh workflow run rss_to_notion.yml --ref main -f probe_only=true -f test_seismiq_write=true
```

核对「推了没推、收了几条」：

```
GET https://seismiq-api.jijibot.workers.dev/api/webhook/runs?limit=20
```

### 只写风险事件，正常新闻不写入

按接入要求，`push_to_seismiq.py` 默认**只写 `events[]`，完全不写 `news[]`**。
财报、并购、长协、扩产、技术发布等经营资讯一律不进 SEISMIQ。两道闸：

1. **风险门槛**：跳过 `is_risk_event=false` 和 `severity < 0.4` 的记录（`--min-severity` 可调）。
   `latest.json` 里混着被上游误标成风险的低严重度财报，靠这道闸挡住。
2. **灾种映射**：`/api/webhook/schema` 的 `event.type` 是**封闭枚举**
   `earthquake / wildfire / volcano / flood / storm / drought / epidemic / strike / conflict / power / plantfire`，
   且写入后会立即重算「事件 × 晶圆厂」影响。没有对应灾种的事件硬塞进 `events`
   会写不进去或误触发地理影响计算，所以直接跳过。

以当前真实数据为例：14 条 → 保留 2 条（松下湖口厂 CCL 爆炸 → `plantfire`、
美光桃园厂停工 → `strike`），其余 12 条跳过，日志按原因计数（`严重度不足` / `无对应灾种`）。
确实需要资讯通道时显式加 `--include-news`。

| jiclaw 类型 | SEISMIQ 灾种 | 说明 |
|------|--------|------|
| `labor_dispute` | `strike` | 劳资纠纷/罢工 |
| `geopolitical` | `conflict` | 地缘政治/冲突 |
| `water_shortage` | `drought` | 供水短缺 |
| `power_outage` | `power` | grid 模式；只从 `site` 明确识别园区时填 `grid_zone`，认不出就留空让服务端 fail-closed |
| `fire_explosion` | `plantfire` | 工厂火灾/爆炸；SEISMIQ 的厂区火灾专用模式（`wildfire` 只留给山火） |
| `natural_disaster` | 按标题关键词细分 | 地震/火山/洪水/台风/干旱/山火/疫情；猜不出则不写入 |
| 其余（含 `capacity_disruption`、`mna`、`earnings`） | 无 | 枚举里没有对应灾种，跳过 |

> SEISMIQ 已新增 `plantfire`（厂区火灾）灾种，工厂火灾/爆炸现在走这个专用模式，
> 不再借 `wildfire`（山火语义）。`title` 会加 `[厂区火灾]` 前缀、`metric` 注明
> 「事故: 厂区火灾/爆炸」，原始 `event_type` 仍完整保存在 `raw` 里。
> 山火/野火仍归 `wildfire`，不会被当成厂区火灾。
>
> 上游 LLM 曾把「松下湖口厂爆炸」按后果判成 `capacity_disruption`。现在两层兜底：
> 汇总时按标题把这类事件的主类型归一为 `fire_explosion`（原始类型留在 `event_types`），
> 推送时再按标题关键词识别一次，保证旧数据也不会漏推；「需求爆炸式增长」等比喻用法会先剔除。

`event` 字段：`dedupe_key = jiclaw:<dedup_key 或 post_id>`（稳定幂等）、`ext_id = post_id`、
`source_id = jiclaw`、`country` 用 `country_region`（如 `中国台湾`，与 SEISMIQ 的 `fabs.region` 对齐）、
`place` 用 `site`、`severity` 由 0–1 映射为 `Red(≥0.7) / Orange(≥0.4) / Green`、
`started_at` **只传完整的 `YYYY-MM-DD`**（`2026-11` 这类年月不是合法 ISO 日期，宁可不传），
`raw` 存一份完整结构化快照（含 `event_types` / `sources` / `affected_products`）。

三点刻意保守的设计：

1. **坐标有来源、可追溯**。抽取 prompt 允许模型在「厂区位置公开且唯一确定」时输出
   `lat/lon`，并明确禁止按城市中心估算；归一化会丢弃越界值和 `(0,0)` 占位。
   推送时 `--coords-file` 的人工核准坐标表优先级最高，其次才用模型坐标；
   两者都没有就不传，走 `country` 的 region 模式。
2. **`confidence` 默认 `assessed`**。事件是 LLM 从新闻里抽取的评估而非官方确证；
   SEISMIQ 会把 assessed 事件的影响等级封顶为「关注」，避免模型推断被当成确证事实放大告警。
   确有权威来源时可改 `--confidence fact`。
3. **不写 `kv`**。schema 里 kv 分组形态有歧义，且 `event.raw` 已保留完整数据，
   不往对方的 KV 表塞未经要求的内容。

`kv` 之外还有 `X-Webhook-Source: jiclaw` 头；每批最多 100 条（schema 上限 200 条 / 1 MB）。

## 公众号贴图候选队列（WorkBuddy 消费）

jiclaw 抓正文时会顺手数正文配图（`jiclaw_article_images.py`），把命中的文章登记成待写的公众号稿件。jiclaw 只负责登记，真正写稿与发布由 WorkBuddy 每天 06:30 / 11:00 / 17:00 / 20:00 四个批次轮询完成。

**入队条件与生成模板由 `article_rules.json` 决定**（见下节），`wechat_post_config.json` 只保留总开关：

| 字段 | 说明 | 当前值 |
|---|---|---|
| `collect_enabled` | jiclaw 是否登记候选 | `true` |
| `publish_enabled` | WorkBuddy 是否真的建稿发布 | `true` |
| `rules_are_authoritative` | 为 `true` 时以 `article_rules.json` 的 `profiles[].queue` 为准；为 `false` 或规则文件不可读时退回下面的 `sites` 白名单逻辑 | `true` |
| `article_rules_file` | 规则文件名 | `article_rules.json` |
| `sites` | **兜底白名单**，仅当规则文件缺失/损坏时生效；含 55 个域名 | 见文件 |
| `always_collect_sites` | 旧语义：免图全量且豁免上限；正常情况由规则的 `queue.mode=all` + `exempt_max_per_run` 决定 | `["imec-int.com"]` |
| `min_image_count` | 规则未指定时的默认配图阈值（`>=` 语义） | `4` |
| `max_per_run` | 单次抓取最多新增几条候选（豁免上限的 imec 不计入） | `3` |
| `max_items` | 队列最多保留多少条，超出留最新 | `300` |

规则里 `queue.mode` 三种：`all`（不看图片数，所有新文章入队；`exempt_max_per_run=true` 时不受上限约束）、`image_threshold`（配图数达到 `min_image_count`）、`manual`（不自动入队）。SemiWiki 另设 `low_image_override`：标题含 Interview / CEO / Q&A 时把阈值降到 1，让只有一张封面的访谈稿也能进队列并走结构化精读模板。

**队列**：`risk_events/wechat_queue.json`，由 `jiclaw_wechat_queue.py` 生成。workflow 的 `git add risk_events/` 会把它自动 commit 回仓库。

**下游读取地址（国内网络优先用第一个）**：

```
https://semivoice.com/api/wechat-queue     # 首选：Cloudflare 边缘转取，国内直连
https://raw.githubusercontent.com/SensyCheung/jiclaw/main/risk_events/wechat_queue.json
```

`semivoice.com` 那个是 SemiVoice 站的 Pages Function（`functions/api/wechat-queue.ts`），在 Cloudflare 边缘读本仓库的三个 JSON（配置 / 队列 / 规则）后合并返回 `{ok, fetched_at, sources, errors, config, queue, rules}`，边缘缓存 60 秒。`rules` 是可选字段：第三个文件读不到只记一条 `rules(optional)` 警告，不影响 `ok`，消费端退回本地规则文件。加它的原因很实际：国内访问 raw 不稳定，实测会间歇性返回 404，`cdn.jsdelivr.net` 直连不通，`fastly.jsdelivr.net` 与 `gh-proxy.com` 可用但属第三方、随时可能失效。上游 404（文件还没 push）时该接口返回 `ok:false` 而不是空队列，消费端据此跳过本轮，不会把「没读到」当成「没有候选」。

> 若要给 `semivoice.com` 换成别的域名或自建 Worker，只需在 `functions/api/wechat-queue.ts` 顶部改 `RAW_BASE` / `MIRROR_BASE`，消费端地址不变。

`items[]` 每条含 `url / title / image_count / site / always_publish / profile_id / template / auto_publish / status / discovered_at`。`always_publish=true` 只表示「不看图片数」，**不是 imec 专属**（Electronics Weekly 也是 `mode=all`）；抓取方式与模板一律以 `profile_id` / `template` 为准，别把所有 `always_publish` 条目套成 imec 的 Next.js 规则。`auto_publish=false` 表示按规则只生成稿件、不发布。`status` 恒为 `pending`：仓库侧不回写状态，WorkBuddy 用自己的本地 `processed.json` 按 URL 去重，避免重复发稿。去重前需归一化 URL（忽略 scheme、`www.`、末尾斜杠、fragment），否则 `https://www.imec-int.com/...` 与 `https://imec-int.com/...` 会被当成两篇。`config_snapshot` 只是配置快照，判断开关时**以 `wechat_post_config.json` 为准**（配置改了要等下一次 Actions 才刷新快照）。

**计数口径**：只数正文容器（`entry-content` 等）里的内容图，排除 logo / 广告 / 社交分享图标 / `.svg` / 懒加载占位，并按 URL 去重。2026-11-12 修过一个实测 bug：SemiWiki 正文里内嵌 4 个 `share_*.svg`，旧口径让每篇恒定多算 4 张，1 张图的文章也会误判成 5 张。SemiWiki 的题图（og:image）在正文容器外，不算正文配图：实测曲线 OPC 6 图、电源完整性 1 图、SOI 正文 2 图（另有一张题图）。

**接入点**：`jiclaw_core.py` 在取到 `image_count` 后调用 `record_candidate()`，零额外网络请求；没抓过正文的源是 `image_count=0`，普通站点不命中阈值，免图站点不受影响。登记失败只打印日志，不影响正文、摘要与 Notion 入库。配置缺失时用默认值，损坏时本轮跳过登记。

**为什么免图站点要豁免 `max_per_run`**：`_process_items` 里「已存在于 Notion 的文章」会被直接 `continue`，只有第一次见到的新文章才会走到 `record_candidate()`。如果免图站点的新文章被单次上限挡住，它本轮仍会写入 Notion，下一轮就再也不会被登记 —— 属于永久漏稿，而不是延迟。所以免图站点不受上限约束；消费端每小时处理条数造成的只是延迟，不会漏。

## 雪球同步（A 股相关）

把与 A 股上市公司相关的风险事件，改写成雪球短帖自动发布。实现在 `jiclaw_xueqiu.py`，筛选规则在 `ashare_config.py`。

**筛选口径**（`match_ashare`）两路命中，任一成立即算 A 股相关：

1. 市场词：标题里出现 `A股 / 沪深 / 上证 / 深证 / 创业板 / 科创板 / 北交所 / 深交所 / 上交所`；
2. 公司名：命中 `A_SHARE_COMPANIES` 里的 A 股（含 A+H）半导体 / 电子公司简称。

刻意**不**把「股价」「市值」「IPO」「并购」单独当关键词——这些词在美股、港股新闻里同样高频，单拎出来会把 AMD、Intel 的稿子误判成 A 股题材。按当前 160 条事件实测，命中 13 条（约 1.9 条/周）。

**内容口径**：纯信息摘要，不写观点、不预测股价、不给买卖建议。生成的帖子形如：

```
【一句话概括事件】

220-320 字事实摘要，2-3 段……

原文：<url>
（信息整理，不构成投资建议）
```

模型不可用时退化为「标题 + 正文摘录」，摘录会先清洗掉导航与互动按钮（作者、来源、点赞、AI解读、`#话题#`）。合集类文章（标题用「；」「！」串多件事）只写命中 A 股公司的那一条。

**去重**：`risk_events/xueqiu_posted.json`，按 `post_id` 记录已发的雪球 `status_id`，由 workflow 的 commit 步骤回写仓库。只处理最近 `--since-days`（默认 3 天）内发布的事件，避免首次接入时把历史文章一次性刷屏。

**发布接口**：雪球没有官方开放 API，发帖走社区逆向的 `POST /statuses/update.json` + cookie（`xq_a_token`）。cookie 数周至数月失效一次，失效后重新从浏览器复制写入 Secret `XUEQIU_COOKIE` 即可。部分账号还需要表单里的 `session_token`，用 Secret `XUEQIU_SESSION_TOKEN` 传（可选）。

**运行方式**：

```bash
python jiclaw_xueqiu.py --probe          # 只验证 cookie
python jiclaw_xueqiu.py --dry-run        # 只生成并打印，不发（不需要 cookie）
python jiclaw_xueqiu.py --limit 2        # 真发，最多 2 条
python jiclaw_xueqiu.py --only <post_id> # 只处理指定事件
```

workflow 里的 `Sync to Xueqiu` 步骤在 `Build risk feed` 之后运行，dispatch 参数：

| 参数 | 说明 |
|---|---|
| `xueqiu_sync=auto` | 默认。配了 `XUEQIU_COOKIE` 就真发，没配静默跳过 |
| `xueqiu_sync=dry` | 只生成并打印，不发布（不需要 cookie，可在 Actions 日志里预览） |
| `xueqiu_sync=off` | 本次跳过 |
| `xueqiu_limit` | 单次最多几条，默认 2；发在主号上不建议调高 |

## 来源规则与生成模板（article_rules.json）

2026-11-14 起，公众号生成不再只有「SemiWiki 贴图稿」一种形式。本仓库根目录的 `article_rules.json` 是**单一权威规则文件**（工作区副本在 `D:\API\2026-11-10-22-36-45\.workbuddy\wechat-queue\article_rules.json`，改完要同步两边并 push），包含四部分：

- `global`：标题 ≤30 字、摘要 ≤100 字、blocks 必须是对象、图片压缩规格、异步发布口径、内容硬规则、禁用项、输出三件套、版式参数
- `decision_tree`：从上往下命中的选模板顺序
- `templates`：9 个模板，每个都写了章节骨架、导语/结尾写法、配图策略、目标字数、已发布案例 —— `T1` 逐图贴图稿、`T2` 结构化精读、`T3` 新闻稿解读、`T4` 短讯拆解、`T5` 官方图集+参数+视频、`T6` 市场数据要点、`T7` 评测规格精读、`T8` 付费墙简讯、`T9` 研究要点
- `profiles`：13 组来源画像（按 host 后缀匹配，覆盖 workflow 里全部 21 个 RSS + 17 个爬虫源），每组写清内容特色、抓取方式、图片陷阱、模板路由、`queue.mode`、`auto_publish`、版权归属

jiclaw 的 `record_candidate()` 查 `profiles` 给队列条目写入 `profile_id` / `template` / `auto_publish`；WorkBuddy 消费时直接按 `template` 的 `chapter_skeleton` 成稿，读不到字段才按 host 反查规则。规则文件缺失时自动退回旧的 `sites` 白名单逻辑，队列不会停摆。

**收录 ≠ 自动发布**：所有 38 个源都有画像和模板，但默认只有 imec（用户明确要求全量）、SemiWiki、Electronics Weekly、企业新闻室、评测/技术博客、科研新闻会自动发；市场数据、付费墙、亚洲产业媒体、中文聚合、产品页是 `auto_publish=false` 或 `queue.mode=manual`，只登记或只生成稿件。想放开某个来源，把它的 `auto_publish` 改成 `true`、`queue.mode` 改成 `all` 即可。人读手册见工作区的 `海外文章生成规则与模板.md`，HTML 版式骨架见 `templates/skeleton.html`。

## 功能特点

| 功能 | 说明 |
|------|------|
| RSS 抓取 | 支持多个 RSS 源 |
| 网页爬虫 | 支持无 RSS 网站（如 semi-insights.com） |
| Twitter 抓取 | 通过 twstalker.com 抓取，自动过滤转推 |
| AI 摘要 | 使用智谱 AI 生成中英文摘要、标签，并判断是否为半导体行业文章 |
| 风险事件抽取 | 同一次调用顺带抽取 event_type / severity / entity / site 等结构化字段，落 JSONL 供下游平台消费 |
| Notion 集成 | 自动写入 Notion 数据库 |
| Telegram 推送 | 中文原文一律推到 others 群；外文原文再按行业分类：半导体→主群组，非半导体→others 群（未配置则剔除） |
| Discord 推送 | Notion 上传成功后自动推送到 Discord |
| 去重 | 基于 URL 哈希值去重 |
| 循环运行 | 可配置间隔时间持续抓取 |

## 依赖

```bash
pip install feedparser requests beautifulsoup4 openai playwright playwright-stealth psutil
```

## 注意事项

1. **Twitter 抓取**：使用 twstalker.com 作为数据源，会自动通过 Cloudflare 验证
2. **转推过滤**：自动过滤掉 retweet 内容，只获取原创推文
3. **运行间隔**：GitHub Action 免费版建议间隔不低于 5-15 分钟
4. **浏览器缓存**：Playwright 会使用临时用户数据目录，每次运行都是干净的
