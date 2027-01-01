"""
jiclaw_scraper.py - 无 RSS 网站的爬虫模块
通过网页爬虫获取文章列表
"""

import re
import os
import json
import time
import hashlib
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from scraper_config import SCRAPER_CONFIG


# 代理配置：从环境变量读取，例如：HTTP_PROXY="http://127.0.0.1:7890"
HTTP_PROXY = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
HTTPS_PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")

PROXIES = None
if HTTP_PROXY or HTTPS_PROXY:
    PROXIES = {
        "http": HTTP_PROXY,
        "https": HTTPS_PROXY,
    }


def get_proxies() -> dict:
    """获取代理配置"""
    return PROXIES


def normalize_date(date_str: str, date_format: str = None) -> str:
    """
    将各种日期格式转换为 ISO 8601 格式 (YYYY-MM-DDTHH:MM:SS.000Z)
    会自动处理时区转换

    注意：
    - 在本地运行时（北京时间），需要减去 8 小时转换为 UTC
    - 在 GitHub Action 中运行时（已是 UTC），不需要转换
    - 通过 TIMEZONE_OFFSET 环境变量控制（小时数），默认为 0（UTC）
    - 本地运行时设置 TIMEZONE_OFFSET=8
    - 如果日期只有日期部分（没有时分秒），则使用当前抓取时间的时分秒
    """
    if not date_str:
        return None

    date_str = date_str.strip()

    # 获取时区偏移（小时数），默认为 0（UTC）
    # 本地运行时设置 TIMEZONE_OFFSET=8（北京时间）
    timezone_offset = int(os.environ.get("TIMEZONE_OFFSET", "0"))

    # 获取当前时间（用于补充时分秒）
    now = datetime.now()

    # 如果是 ISO 8601 格式（如 2026-03-08T16:00:43+08:00），转换为 UTC
    if "T" in date_str:
        try:
            # 处理时区
            if "+" in date_str:
                # 分离日期时间和时区
                dt_part, tz_part = date_str.split("+")
                dt = datetime.fromisoformat(dt_part)
                # 解析时区偏移
                if ":" in tz_part:
                    tz_hours, tz_mins = map(int, tz_part.split(":"))
                else:
                    tz_hours = int(tz_part[:2])
                    tz_mins = int(tz_part[2:]) if len(tz_part) > 2 else 0
                # 转换为 UTC（减去时区偏移）
                from datetime import timedelta
                utc_dt = dt - timedelta(hours=tz_hours, minutes=tz_mins)
                return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            elif date_str.endswith("Z"):
                # 已经是 UTC
                dt = datetime.fromisoformat(date_str.replace("Z", ""))
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            else:
                # 没有时区信息，假设为 UTC
                dt = datetime.fromisoformat(date_str)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except Exception as e:
            print(f"日期解析失败：{date_str}, 错误：{e}")
            pass

    # 处理相对时间（如 "3 分钟前", "2 小时前", "1 天前"）
    if "分钟前" in date_str or "小时前" in date_str or "天前" in date_str or "秒前" in date_str:
        from datetime import timedelta

        if "分钟前" in date_str:
            try:
                minutes = int(date_str.replace("分钟前", "").strip())
                dt = now - timedelta(minutes=minutes)
                # 如果设置了时区偏移，转换为 UTC
                if timezone_offset > 0:
                    dt = dt - timedelta(hours=timezone_offset)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except:
                pass
        elif "小时前" in date_str:
            try:
                hours = int(date_str.replace("小时前", "").strip())
                dt = now - timedelta(hours=hours)
                # 如果设置了时区偏移，转换为 UTC
                if timezone_offset > 0:
                    dt = dt - timedelta(hours=timezone_offset)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except:
                pass
        elif "天前" in date_str:
            try:
                days = int(date_str.replace("天前", "").strip())
                dt = now - timedelta(days=days)
                # 如果设置了时区偏移，转换为 UTC
                if timezone_offset > 0:
                    dt = dt - timedelta(hours=timezone_offset)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except:
                pass
        elif "秒前" in date_str:
            try:
                seconds = int(date_str.replace("秒前", "").strip())
                dt = now - timedelta(seconds=seconds)
                # 如果设置了时区偏移，转换为 UTC
                if timezone_offset > 0:
                    dt = dt - timedelta(hours=timezone_offset)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except:
                pass

        # 默认返回当前时间（根据时区偏移调整）
        if timezone_offset > 0:
            return (now - timedelta(hours=timezone_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        return now.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    # 尝试配置的格式
    if date_format:
        try:
            dt = datetime.strptime(date_str, date_format)
            # 如果只有日期部分（没有时分秒），使用当前时间的时分秒
            if date_format.count('H') == 0:  # 格式中没有时分秒
                dt = dt.replace(hour=now.hour, minute=now.minute, second=now.second)
            # 如果设置了时区偏移，转换为 UTC
            if timezone_offset > 0:
                from datetime import timedelta
                dt = dt - timedelta(hours=timezone_offset)
            return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except ValueError:
            pass

        # 尝试备用格式（英文月份缩写）
        alternate_formats = [
            "%b %d, %Y",  # Mar 10, 2026
            "%B %d, %Y",  # March 10, 2026
            "%d %B, %Y",  # 10 March, 2026
            "%d %b, %Y",  # 10 Mar, 2026
        ]
        for alt_fmt in alternate_formats:
            try:
                dt = datetime.strptime(date_str, alt_fmt)
                # 如果只有日期部分（没有时分秒），使用当前时间的时分秒
                if alt_fmt.count('H') == 0:
                    dt = dt.replace(hour=now.hour, minute=now.minute, second=now.second)
                if timezone_offset > 0:
                    from datetime import timedelta
                    dt = dt - timedelta(hours=timezone_offset)
                return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except ValueError:
                continue

    # 尝试常见格式
    formats = [
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y年%m月%d日",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            # 如果只有日期部分（没有时分秒），使用当前时间的时分秒
            if fmt.count('H') == 0:
                dt = dt.replace(hour=now.hour, minute=now.minute, second=now.second)
            # 如果设置了时区偏移，转换为 UTC
            if timezone_offset > 0:
                from datetime import timedelta
                dt = dt - timedelta(hours=timezone_offset)
            return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except ValueError:
            continue

    # 如果都失败，返回 None
    return None


def scrape_semi_insights(url: str, limit: int = 10) -> list[dict]:
    """
    爬取半导体产业观察 (semi-insights.com) 的文章列表
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        # 禁用系统默认代理，使用自定义代理配置
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}  # 禁用代理直连
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 定位到包含新闻列表的 ul
        news_list = soup.select("ul.info-news-c li.clearfix.bor")
        
        if not news_list:
            print("未找到新闻列表，尝试其他选择器...")
            # 备用选择器
            news_list = soup.select("ul.info-news-c li")

        for item in news_list[:limit]:
            # 提取 Title 和 URL (在 h5 标签下的 a 标签)
            title_tag = item.select_one("h5.h5 a")
            if title_tag:
                title = title_tag.get_text(strip=True)
                link = title_tag.get("href")

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取发布时间 (尝试多种选择器)
                date_str = ""
                for selector in ["span.date", ".date", ".time", "span.time"]:
                    date_tag = item.select_one(selector)
                    if date_tag:
                        date_str = date_tag.get_text(strip=True)
                        break
                
                # 从配置获取日期格式
                date_format = "%Y.%m.%d"  # semi-insights 的日期格式
                published_date = normalize_date(date_str, date_format)

                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",  # 爬虫初始无摘要
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取 semi-insights 失败：{e}")
        return []


def scrape_lumentum(url: str, limit: int = 10, use_proxy: bool = False) -> list[dict]:
    """
    爬取 Lumentum (lumentum.com/en/newsroom/news-releases) 的文章列表
    使用 Playwright 处理 JavaScript 动态加载内容
    
    Args:
        url: 网站 URL
        limit: 获取文章数量上限
        use_proxy: 是否使用代理（默认 False，Lumentum 不需要代理）
    """
    from playwright.sync_api import sync_playwright
    
    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器
            browser = p.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
            )
            
            # Lumentum 不需要代理，明确禁用
            page = browser.new_page()
            page.set_viewport_size({"width": 1920, "height": 1080})
            
            # 隐藏 WebDriver 特征
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """)
            
            print(f"  正在访问 {url}...")
            # 使用较宽松的加载策略
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            # 等待动态内容加载
            print("  等待动态内容加载...")
            page.wait_for_timeout(8000)
            
            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(3000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(2000)
            except:
                pass
            
            # 获取页面 HTML
            html_content = page.content()
            browser.close()
        
        print(f"  页面大小：{len(html_content)} 字节")
        
        soup = BeautifulSoup(html_content, "html.parser")
        
        # 调试：查找所有 class
        all_classes = set()
        for elem in soup.find_all(class_=True):
            for cls in elem['class']:
                all_classes.add(cls)
        
        # 查找可能包含新闻的 class
        news_classes = [c for c in all_classes if any(k in c.lower() for k in ['news', 'press', 'release', 'article', 'item', 'card'])]
        print(f"  找到的新闻相关 class: {news_classes[:20]}")
        
        # 查找文章列表 - 尝试多种选择器
        articles = []
        selectors = [
            "div.news-item",
            "article.news",
            "div.press-release",
            "li.news-item",
            "div.listing-item",
            "div.item",
            "div.card",
            "a[href*='/news/']",
        ]
        
        for selector in selectors:
            articles = soup.select(selector)
            if articles:
                print(f"  使用选择器 {selector} 找到 {len(articles)} 篇文章")
                break
        
        if not articles:
            print("  articles 为空，使用备用方案...")
            # 尝试查找所有包含新闻链接的元素
            news_links = soup.select("a[href*='/news/'], a[href*='/press/']")
            if news_links:
                print(f"  找到 {len(news_links)} 个新闻链接")
                for link in news_links[:limit]:
                    title = link.get_text(strip=True)
                    href = link.get("href", "")
                    if href:
                        href = urljoin(url, href)
                    
                    # 查找日期（向上查找父元素或兄弟元素）
                    date_str = ""
                    published_date = None
                    parent = link.find_parent()
                    
                    # 尝试在父元素、祖父元素中查找
                    for ancestor in [parent, parent.find_parent() if parent else None]:
                        if ancestor:
                            for selector in ["span.eyebrow", ".eyebrow", "time", ".date", "span.text-black"]:
                                date_tag = ancestor.select_one(selector)
                                if date_tag:
                                    date_str = date_tag.get_text(strip=True)
                                    # 检查是否是日期格式（包含月份名称）
                                    import re
                                    if re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)', date_str, re.IGNORECASE):
                                        print(f"    链接：{title[:30]}... | 日期：{date_str}")
                                        published_date = normalize_date(date_str, "%B %d, %Y")
                                        break
                            if date_str:
                                break
                    
                    if not date_str:
                        # 尝试从标题中提取日期
                        import re
                        date_match = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}', title, re.IGNORECASE)
                        if date_match:
                            date_str = date_match.group()
                            print(f"    从标题提取日期：{date_str}")
                            published_date = normalize_date(date_str, "%B %d, %Y")
                            print(f"    转换后：{published_date}")
                            # 从标题中移除日期部分
                            title = re.sub(date_match.group(), '', title).strip()
                        else:
                            print(f"    链接：{title[:50]}... | 日期：未找到 (标题中未匹配到日期)")
                    else:
                        print(f"    链接：{title[:50]}... | 日期：{date_str} -> {published_date}")
                    
                    if title and len(title) > 5:
                        results.append({
                            "title": title[:100],
                            "link": href,
                            "summary": "",
                            "published": date_str,
                            "published_date": published_date,
                        })
                if results:
                    print(f"  成功获取 {len(results)} 篇文章")
                    return results
            
            # 备用方案：查找所有链接，过滤出新闻
            print("  尝试查找所有链接...")
            all_links = soup.select("a[href]")
            for link in all_links:
                href = link.get("href", "")
                title = link.get_text(strip=True)

                # 过滤新闻链接
                if '/news/' in href or '/press/' in href or 'news' in title.lower() or 'press' in title.lower():
                    if href:
                        href = urljoin(url, href)
                    
                    # 查找日期
                    date_str = ""
                    published_date = None
                    
                    # 尝试从标题中提取日期
                    import re
                    date_match = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}', title, re.IGNORECASE)
                    if date_match:
                        date_str = date_match.group()
                        print(f"    从标题提取日期：{date_str}")
                        published_date = normalize_date(date_str, "%B %d, %Y")
                        print(f"    转换后：{published_date}")
                        # 从标题中移除日期部分
                        title = re.sub(date_match.group(), '', title).strip()
                    
                    if title and len(title) > 5:
                        results.append({
                            "title": title[:100],
                            "link": href,
                            "summary": "",
                            "published": date_str,
                            "published_date": published_date,
                        })
            
            if results:
                print(f"  成功获取 {len(results)} 篇文章")
                return results
            
            print("  未找到文章")
            return []

        for article in articles[:limit]:
            print(f"  处理文章容器...")
            # 提取标题和链接
            title_tag = article.select_one("a")
            if title_tag:
                title = title_tag.get_text(strip=True)
                link = title_tag.get("href")

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取日期
                date_tag = article.select_one("time")
                if not date_tag:
                    date_tag = article.select_one(".date, .publish-date, span.date")
                if not date_tag:
                    # Lumentum 的日期格式：<span class="text-black block mb-6 mt-4 eyebrow">March 10, 2026</span>
                    date_tag = article.select_one("span.eyebrow")
                if not date_tag:
                    # 尝试在父元素或子元素中查找
                    date_tag = article.select_one(".eyebrow")
                if not date_tag:
                    # 尝试在整个 article 中查找
                    date_tag = article.select_one("span.text-black")

                date_str = ""
                if date_tag:
                    date_str = date_tag.get_text(strip=True)
                    print(f"    找到日期：{date_str}")
                    
                    # 尝试多种格式解析
                    published_date = normalize_date(date_str, "%B %d, %Y")
                    print(f"    转换后：{published_date}")
                else:
                    print(f"    未找到日期")

                if title and len(title) > 5:
                    results.append(
                        {
                            "title": title[:100],
                            "link": link,
                            "summary": "",
                            "published": date_str,
                            "published_date": published_date,
                        }
                    )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Lumentum 失败：{e}")
        return []


def scrape_lam_research(url: str, limit: int = 10, use_proxy: bool = False) -> list[dict]:
    """
    爬取 Lam Research (newsroom.lamresearch.com/blog) 的文章列表
    结构：ul.wd_list -> li.wd_item
    - 标题和链接：div.wd_title -> a
    - 发布时间：div.wd_date
    
    Args:
        url: 网站 URL
        limit: 获取文章数量上限
        use_proxy: 是否使用代理（默认 False）
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        session = requests.Session()
        
        # 根据 use_proxy 参数决定是否使用代理
        if use_proxy:
            import urllib.request
            proxies = urllib.request.getproxies()
            if proxies.get('http') or proxies.get('https'):
                print(f"  使用系统代理：{proxies.get('https') or proxies.get('http')}")
                session.proxies.update(proxies)
            else:
                print("  未检测到系统代理")
        else:
            # 不使用代理，直接连接
            session.proxies = {'http': '', 'https': ''}
            print("  不使用代理，直接连接")
        
        print(f"  正在访问 {url}...")
        response = session.get(
            url,
            headers=headers,
            timeout=60
        )
        response.encoding = "utf-8"
        
        print(f"  响应状态码：{response.status_code}")
        print(f"  响应大小：{len(response.text)} 字节")

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：ul.wd_item_list -> li.wd_item
        articles = soup.select("ul.wd_item_list li.wd_item")
        print(f"  找到 {len(articles)} 篇文章")

        for article in articles[:limit]:
            # 提取标题和链接：div.wd_title -> a
            title_tag = article.select_one("div.wd_title a")
            if title_tag:
                title = title_tag.get_text(strip=True)
                link = title_tag.get("href")

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取日期：div.wd_date
                date_tag = article.select_one("div.wd_date")
                date_str = ""
                if date_tag:
                    date_str = date_tag.get_text(strip=True)
                    print(f"  原始日期：{date_str}")

                # 标准化日期（英文月份格式：March 09, 2026）
                published_date = normalize_date(date_str, "%B %d, %Y")
                print(f"  转换后日期：{published_date}")

                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取 Lam Research 失败：{e}")
        print("  提示：如果访问超时，请设置代理环境变量:")
        print("  set HTTP_PROXY=http://你的代理 IP:端口")
        print("  set HTTPS_PROXY=http://你的代理 IP:端口")
        return []


def scrape_aijiwei(url: str, limit: int = 10) -> list[dict]:
    """
    爬取爱集微 (laoyaoba.com/jwnews) 的文章列表
    内容在 div id=news-list 中的 li.card 元素
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找新闻列表：div#news-list
        news_list = soup.find("div", id="news-list")
        if not news_list:
            print("未找到 news-list 容器")
            return []

        # 查找新闻项：li.card
        news_items = news_list.select("li.card")

        for item in news_items[:limit]:
            # 提取链接：data-href 属性
            link = item.get("data-href", "")
            if link:
                link = urljoin(url, link)
            
            # 提取标题：p.title
            title_tag = item.select_one("p.title")
            title = title_tag.get_text(strip=True) if title_tag else ""
            
            # 提取时间：div.time
            time_tag = item.select_one("div.time")
            date_str = ""
            if time_tag:
                date_str = time_tag.get_text(strip=True)
            
            # 标准化日期（处理相对时间）
            published_date = normalize_date(date_str)

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取爱集微失败：{e}")
        return []


def _parse_icsmart_html(html: str, url: str, limit: int = 10) -> list[dict]:
    """解析芯智讯首页 HTML（requests 直连与 Playwright 渲染共用）。"""
    soup = BeautifulSoup(html, "html.parser")
    # 查找文章列表：div.entries -> article
    articles = soup.select("div.entries article")

    results = []
    for article in articles[:limit]:
        # 提取标题和链接：h2.entry-title -> a
        title_tag = article.select_one("h2.entry-title a")
        if not title_tag:
            continue
        title = title_tag.get_text(strip=True)
        link = title_tag.get("href")
        if link:
            link = urljoin(url, link)

        # 提取日期：time.ct-meta-element-date datetime 属性
        date_tag = article.select_one("time.ct-meta-element-date")
        date_str = ""
        if date_tag:
            date_str = date_tag.get("datetime", "") or date_tag.get_text(strip=True)

        published_date = normalize_date(date_str, "%Y年%m月%d日")
        if title and link:
            results.append(
                {
                    "title": title,
                    "link": link,
                    "summary": "",
                    "published": date_str,
                    "published_date": published_date,
                }
            )
    return results


def scrape_icsmart(url: str, limit: int = 10) -> list[dict]:
    """
    爬取芯智讯 (icsmart.cn) 的文章列表。

    2026-12 起站点前置了 JS 挑战型 WAF：requests 直连一律 403，返回一段
    `window.location.href = "/"` 的空壳，需执行 JS 拿到 cookie 后才放行。
    因此先试 requests（快、省资源），拿不到文章再回退 Playwright 渲染。
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }

    # 1) 轻量路径：直连 requests
    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None},
        )
        response.encoding = "utf-8"
        if response.status_code == 200:
            results = _parse_icsmart_html(response.text, url, limit)
            if results:
                return results
            print("  直连返回 200 但未解析到文章，改用浏览器渲染")
        else:
            print(f"  直连状态码 {response.status_code}（JS 挑战），改用浏览器渲染")
    except Exception as e:
        print(f"  直连失败：{e}，改用浏览器渲染")

    # 2) 回退：Playwright 执行 JS 过 WAF
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            page = browser.new_page(
                user_agent=headers["User-Agent"],
                locale="zh-CN",
                viewport={"width": 1366, "height": 900},
            )
            page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(6000)

            html = page.content()
            results = _parse_icsmart_html(html, url, limit)
            if not results:
                # JS 挑战有时要跳转一次才落 cookie，重载再取
                print("  首次渲染未取到文章，重载重试…")
                page.reload(wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(6000)
                html = page.content()
                results = _parse_icsmart_html(html, url, limit)
            browser.close()

        print(f"  浏览器渲染页面 {len(html)} 字节，解析出 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 icsmart 失败：{e}")
        return []


def scrape_nvidia(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Nvidia News (nvidianews.nvidia.com) 的文章列表
    结构：div.tiles -> article.tiles-item
    - 标题和链接：h3.tiles-item-text-title -> a
    - 发布时间：div.tiles-item-text-date

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：div.tiles -> article.tiles-item
        articles = soup.select("div.tiles article.tiles-item")

        for article in articles[:limit]:
            # 提取标题和链接：h3.tiles-item-text-title -> a
            title_tag = article.select_one("h3.tiles-item-text-title a")
            if title_tag:
                title = title_tag.get_text(strip=True)
                link = title_tag.get("href")

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取日期：div.tiles-item-text-date
                date_tag = article.select_one("div.tiles-item-text-date")
                date_str = ""
                if date_tag:
                    date_str = date_tag.get_text(strip=True)

                # 标准化日期（英文月份格式：March 12, 2026）
                published_date = normalize_date(date_str, "%B %d, %Y")

                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取 Nvidia 失败：{e}")
        return []


def scrape_nvidia_dev(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Nvidia Developer Blog (developer.nvidia.com/blog) 的文章列表
    结构：div.carousel-row__slide.js-post-card
    - 标题和链接：h3.carousel-row-slide__heading -> a 或父元素中的链接
    - 发布时间：span.post-published-date

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：div.carousel-row__slide.js-post-card
        articles = soup.select("div.carousel-row__slide.js-post-card")

        for article in articles[:limit]:
            # 提取标题和链接
            # 链接在 a.carousel-row-slide__link 中，标题在 h3.carousel-row-slide__heading 中
            link_tag = article.select_one("a.carousel-row-slide__link")
            title_tag = article.select_one("h3.carousel-row-slide__heading")

            if link_tag and title_tag:
                link = link_tag.get("href")
                title = title_tag.get_text(strip=True)

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取日期：span.post-published-date
                date_tag = article.select_one("span.post-published-date")
                date_str = ""
                if date_tag:
                    date_str = date_tag.get_text(strip=True)

                # 标准化日期（英文月份缩写格式：Mar 12, 2026）
                published_date = normalize_date(date_str, "%b %d, %Y")

                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取 Nvidia Dev 失败：{e}")
        return []


def scrape_intel(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Intel Newsroom (newsroom.intel.com) 的文章列表
    结构：div.post-result-item-container
    - 标题：h2
    - 链接：a.post-result-item
    - 发布时间：p.item-post-date

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：div.post-result-item-container
        articles = soup.select("div.post-result-item-container")

        for article in articles[:limit]:
            # 提取标题：h2
            title_tag = article.select_one("h2")
            title = title_tag.get_text(strip=True) if title_tag else ""

            # 提取链接：a.post-result-item
            link_tag = article.select_one("a.post-result-item")
            link = link_tag.get("href") if link_tag else ""

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：p.item-post-date
            date_tag = article.select_one("p.item-post-date")
            date_str = ""
            if date_tag:
                date_str = date_tag.get_text(strip=True)

            # 标准化日期（英文月份格式：March 12, 2026）
            published_date = normalize_date(date_str, "%B %d, %Y")

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取 Intel 失败：{e}")
        return []


def scrape_coherent(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Coherent Press Releases (coherent.com/news/press-releases) 的文章列表
    使用 Playwright 处理 JavaScript 动态加载内容
    结构：li.ais-InfiniteHits-item
    - 标题：h3
    - 链接：a (包裹整个卡片)
    - 发布时间：p (日期格式：03/12/2026)

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    from playwright.sync_api import sync_playwright

    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器
            browser = p.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
            )

            page = browser.new_page()
            page.set_viewport_size({"width": 1920, "height": 1080})

            # 隐藏 WebDriver 特征
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """)

            print(f"  正在访问 {url}...")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)

            # 等待动态内容加载
            print("  等待动态内容加载...")
            page.wait_for_timeout(8000)

            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(3000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(2000)
            except:
                pass

            # 获取页面 HTML
            html_content = page.content()
            browser.close()

        print(f"  页面大小：{len(html_content)} 字节")

        soup = BeautifulSoup(html_content, "html.parser")

        # 查找文章列表：li.ais-InfiniteHits-item
        articles = soup.select("li.ais-InfiniteHits-item")
        print(f"  找到 {len(articles)} 篇文章")

        for article in articles[:limit]:
            # 提取链接：a 标签
            link_tag = article.select_one("a")
            if not link_tag:
                continue

            link = link_tag.get("href", "")
            if link:
                link = urljoin(url, link)

            # 提取标题：h3
            title_tag = article.select_one("h3")
            title = title_tag.get_text(strip=True) if title_tag else ""

            # 提取日期：p 标签 (第一个 p 标签通常是日期)
            # 在 card__content  div 中的第一个 p
            date_tag = article.select_one("div.card__content > p")
            date_str = ""
            if date_tag:
                date_str = date_tag.get_text(strip=True)

            # 标准化日期（格式：03/12/2026）
            published_date = normalize_date(date_str, "%m/%d/%Y")

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Coherent 失败：{e}")
        return []


def scrape_iccsz(url: str, limit: int = 10) -> list[dict]:
    """
    爬取讯石光通讯 (iccsz.com) 的文章列表
    结构：ul.main_list li
    - 标题和链接：a
    - 发布时间：span.news_date (日期格式：(2026-03-13))

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=10,
            proxies={"http": None, "https": None}
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：ul.main_list li
        articles = soup.select("ul.main_list li")

        for article in articles[:limit]:
            # 提取标题和链接：a
            title_tag = article.select_one("a")
            if not title_tag:
                continue

            title = title_tag.get_text(strip=True)
            link = title_tag.get("href", "")

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：span.news_date
            date_tag = article.select_one("span.news_date")
            date_str = ""
            if date_tag:
                date_str = date_tag.get_text(strip=True)
                # 去除括号，例如：(2026-03-13) -> 2026-03-13
                date_str = date_str.strip("() （）")

            # 标准化日期（格式：2026-03-13）
            published_date = normalize_date(date_str, "%Y-%m-%d")

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        return results

    except Exception as e:
        print(f"爬取讯石光通讯失败：{e}")
        return []


def scrape_broadcom(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Broadcom News (broadcom.com/company/news) 的文章列表
    使用 Playwright 处理 JavaScript 动态加载内容
    结构：li
    - 标题和链接：a.lnk
    - 发布时间：span.news-date (日期格式：03/12/2026)

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    from playwright.sync_api import sync_playwright

    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器
            browser = p.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
            )

            page = browser.new_page()
            page.set_viewport_size({"width": 1920, "height": 1080})

            # 隐藏 WebDriver 特征
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """)

            print(f"  正在访问 {url}...")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)

            # 等待动态内容加载
            print("  等待动态内容加载...")
            page.wait_for_timeout(8000)

            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(3000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(2000)
            except:
                pass

            # 获取页面 HTML
            html_content = page.content()
            browser.close()

        print(f"  页面大小：{len(html_content)} 字节")

        soup = BeautifulSoup(html_content, "html.parser")

        # 查找文章列表：ul.news-list > li
        news_list = soup.select_one("ul.news-list")
        if not news_list:
            print("  未找到 ul.news-list")
            return []

        articles = news_list.select("li")
        print(f"  找到 {len(articles)} 篇新闻文章")

        for article in articles[:limit]:
            # 提取链接和标题：a.lnk
            link_tag = article.select_one("a.lnk")
            if not link_tag:
                continue

            link = link_tag.get("href", "")
            title = link_tag.get_text(strip=True)

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：span.news-date
            date_tag = article.select_one("span.news-date")
            date_str = ""
            if date_tag:
                date_str = date_tag.get_text(strip=True)

            # 标准化日期（格式：03/12/2026）
            published_date = normalize_date(date_str, "%m/%d/%Y")

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Broadcom 失败：{e}")
        return []


def scrape_broadcom_blog(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Broadcom Blog (broadcom.com/blog) 的文章列表
    使用 Playwright 处理 JavaScript 动态加载内容
    结构：div.featuredPromo.container
    - 标题：h3
    - 链接：a.lnk
    - 发布时间：div.pub_date (日期格式：November 12, 2025)

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    from playwright.sync_api import sync_playwright

    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器
            browser = p.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
            )

            page = browser.new_page()
            page.set_viewport_size({"width": 1920, "height": 1080})

            # 隐藏 WebDriver 特征
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            """)

            print(f"  正在访问 {url}...")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)

            # 等待动态内容加载
            print("  等待动态内容加载...")
            page.wait_for_timeout(8000)

            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(3000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(2000)
            except:
                pass

            # 获取页面 HTML
            html_content = page.content()
            browser.close()

        print(f"  页面大小：{len(html_content)} 字节")

        soup = BeautifulSoup(html_content, "html.parser")

        # 查找文章列表：div.featuredPromo.container
        articles = soup.select("div.featuredPromo.container")
        print(f"  找到 {len(articles)} 篇博客文章")

        for article in articles[:limit]:
            # 提取标题：h3
            title_tag = article.select_one("h3")
            title = title_tag.get_text(strip=True) if title_tag else ""

            # 提取链接：a.lnk
            link_tag = article.select_one("a.lnk")
            link = link_tag.get("href", "") if link_tag else ""

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：div.pub_date
            date_tag = article.select_one("div.pub_date")
            date_str = ""
            if date_tag:
                date_str = date_tag.get_text(strip=True)

            # 标准化日期（格式：November 12, 2025）
            published_date = normalize_date(date_str, "%B %d, %Y")

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Broadcom Blog 失败：{e}")
        return []


def scrape_bits_chips(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Bits & Chips (bits-chips.com) 的文章列表
    结构：div[class*="type-"].post-* -> h2.post-title -> a
    - 标题和链接：h2.post-title -> a
    - 发布时间：time.entry-date-published

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    results = []

    try:
        # 使用系统代理配置
        session = requests.Session()
        http_proxy = os.environ.get('HTTP_PROXY') or os.environ.get('http_proxy') or ''
        https_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy') or ''
        
        # 只在代理地址有效时使用
        if http_proxy and http_proxy.startswith('http'):
            session.proxies.update({'http': http_proxy})
        if https_proxy and https_proxy.startswith('http'):
            session.proxies.update({'https': https_proxy})
        
        print(f"  使用代理：{https_proxy or http_proxy or '无'}")
        
        response = session.get(
            url,
            headers=headers,
            timeout=15
        )
        response.encoding = "utf-8"

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        soup = BeautifulSoup(response.text, "html.parser")

        # 查找文章列表：div[class*="type-"] 并且包含 post-* class
        # 例如：div.type-platform_article.post-232116
        articles = soup.select('div[class*="type-"][class*="post-"]')
        print(f"  找到 {len(articles)} 篇文章")

        for article in articles[:limit]:
            # 提取标题和链接：h2.post-title -> a
            title_tag = article.select_one("h2.post-title a, h2.gb-headline-text a")
            if not title_tag:
                continue

            title = title_tag.get_text(strip=True)
            link = title_tag.get("href", "")

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：time.entry-date-published
            date_tag = article.select_one("time.entry-date-published, time")
            date_str = ""
            published_date = None
            if date_tag:
                date_str = date_tag.get_text(strip=True)
                # 标准化日期（格式：2 April 2026）
                published_date = normalize_date(date_str, "%d %B %Y")

            if title and link and len(title) > 10:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Bits & Chips 失败：{e}")
        return []


def scrape_barrons(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Barrons Technology (barrons.com/topics/technology) 的文章列表
    尝试多种方式：
    1. 使用 Google Cache 或其他缓存服务
    2. 使用 Playwright 处理 JavaScript 动态加载和反爬保护
    
    结构：div.c-teaselist__item -> h3.c-teaser__title -> a
    - 标题和链接：h3.c-teaser__title -> a
    - 发布时间：time 标签

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    from playwright.sync_api import sync_playwright

    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器（使用 stealth 模式绕过反爬）
            browser = p.chromium.launch(
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-accelerated-2d-canvas',
                    '--disable-gpu',
                    '--window-size=1920,1080',
                ]
            )

            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
                # 设置额外的 headers
                extra_http_headers={
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Upgrade-Insecure-Requests': '1',
                    'Sec-Fetch-Dest': 'document',
                    'Sec-Fetch-Mode': 'navigate',
                    'Sec-Fetch-Site': 'none',
                    'Sec-Fetch-User': '?1',
                    'Cache-Control': 'max-age=0',
                }
            )
            
            # 添加 stealth 脚本
            page = context.new_page()
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                Object.defineProperty(document, 'hidden', {get: () => false});
                Object.defineProperty(document, 'visibilityState', {get: () => 'visible'});
                window.chrome = { runtime: {} };
            """)

            print(f"  正在访问 {url}...")
            # 使用 networkidle 等待所有资源加载完成
            page.goto(url, wait_until="networkidle", timeout=120000)

            # 等待更长时间让 CAPTCHA 通过（如果需要）
            print("  等待页面加载...")
            page.wait_for_timeout(30000)

            # 检查是否有 DataDome CAPTCHA
            current_url = page.url
            if 'captcha-delivery.com' in current_url or 'DataDome' in page.content():
                print("  检测到 DataDome CAPTCHA，尝试等待自动通过...")
                page.wait_for_timeout(30000)
            
            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(10000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(5000)
            except:
                pass

            # 获取页面 HTML
            html_content = page.content()
            browser.close()

        print(f"  页面大小：{len(html_content)} 字节")
        
        # 调试：保存 HTML 以便分析
        with open("debug_barrons.html", "w", encoding="utf-8") as f:
            f.write(html_content)
        print("  已保存调试 HTML 到 debug_barrons.html")

        soup = BeautifulSoup(html_content, "html.parser")
        
        # 调试：查找所有 class
        all_classes = set()
        for elem in soup.find_all(class_=True):
            for cls in elem['class']:
                all_classes.add(cls)
        
        # 查找可能包含新闻的 class
        news_classes = [c for c in all_classes if any(k in c.lower() for k in ['teaser', 'article', 'story', 'news', 'card', 'list'])]
        print(f"  找到的新闻相关 class: {news_classes[:20]}")

        # 查找文章列表：div.c-teaselist__item
        articles = soup.select("div.c-teaselist__item")
        print(f"  找到 {len(articles)} 篇文章")
        
        # 如果没找到，尝试其他选择器
        if not articles:
            print("  尝试其他选择器...")
            selectors = [
                "div.c-teaser",
                "article",
                "div.teaser",
                "div[class*='teaser']",
                "div[class*='article']",
                "a[href*='/news/']",
                "a[href*='/article/']",
            ]
            for selector in selectors:
                articles = soup.select(selector)
                if articles:
                    print(f"  使用选择器 {selector} 找到 {len(articles)} 篇文章")
                    break

        for article in articles[:limit]:
            # 提取标题和链接：h3.c-teaser__title -> a
            title_tag = article.select_one("h3.c-teaser__title a")
            if not title_tag:
                # 尝试直接找 a 标签
                title_tag = article.select_one("a")
            
            if title_tag:
                title = title_tag.get_text(strip=True)
                link = title_tag.get("href", "")

                # 处理相对链接
                if link:
                    link = urljoin(url, link)

                # 提取日期：time 标签
                date_tag = article.select_one("time")
                date_str = ""
                published_date = None
                if date_tag:
                    date_str = date_tag.get_text(strip=True)
                    # 标准化日期（格式：Mar 15, 2026）
                    published_date = normalize_date(date_str, "%b %d, %Y")

                if title and link and len(title) > 10:
                    results.append(
                        {
                            "title": title,
                            "link": link,
                            "summary": "",
                            "published": date_str,
                            "published_date": published_date,
                        }
                    )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Barrons 失败：{e}")
        import traceback
        traceback.print_exc()
        return []


def scrape_tweaktown(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Tweaktown (tweaktown.com/news/storage) 的文章列表
    使用 Playwright 处理 JavaScript 动态加载内容（带 stealth 绕过 Cloudflare）
    结构：article.latestpost
    - 标题和链接：h2 -> a
    - 发布时间：div.content-latestpost-infobar (格式：Mar 15, 2026 11:29 PM CDT)

    Args:
        url: 网站 URL
        limit: 获取文章数量上限
    """
    from playwright.sync_api import sync_playwright

    results = []

    try:
        with sync_playwright() as p:
            # 启动浏览器（使用 stealth 模式绕过 Cloudflare）
            browser = p.chromium.launch(
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-accelerated-2d-canvas',
                    '--disable-gpu',
                    '--window-size=1920,1080',
                ]
            )

            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
            )
            page = context.new_page()

            # stealth 设置
            page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                Object.defineProperty(document, 'hidden', {get: () => false});
                Object.defineProperty(document, 'visibilityState', {get: () => 'visible'});
            """)

            print(f"  正在访问 {url}...")
            page.goto(url, wait_until="domcontentloaded", timeout=120000)

            # 等待动态内容加载
            print("  等待动态内容加载...")
            page.wait_for_timeout(15000)

            # 尝试滚动页面触发更多内容加载
            try:
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(5000)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(3000)
            except:
                pass

            # 获取页面 HTML
            html_content = page.content()
            browser.close()

        print(f"  页面大小：{len(html_content)} 字节")

        soup = BeautifulSoup(html_content, "html.parser")

        # 查找文章列表：article.latestpost
        articles = soup.select("article.latestpost")
        print(f"  找到 {len(articles)} 篇文章")

        for article in articles[:limit]:
            # 提取标题和链接：h2 -> a
            title_tag = article.select_one("h2 a")
            if not title_tag:
                continue

            title = title_tag.get_text(strip=True)
            link = title_tag.get("href", "")

            # 处理相对链接
            if link:
                link = urljoin(url, link)

            # 提取日期：div.content-latestpost-infobar
            # 格式示例：Mar 15, 2026 11:29 PM CDT
            date_tag = article.select_one("div.content-latestpost-infobar")
            date_str = ""
            published_date = None
            if date_tag:
                date_text = date_tag.get_text(strip=True)
                # 提取日期部分（作者名之后的日期）
                # 格式：Author Name | Mar 15, 2026 11:29 PM CDT
                if "|" in date_text:
                    date_str = date_text.split("|")[-1].strip()
                    # 移除时区缩写（如 CDT, PST 等）
                    import re
                    date_str = re.sub(r'\s+(CDT|PST|PDT|EST|EDT|CST|GMT|UTC)$', '', date_str, flags=re.IGNORECASE)
                    # 提取日期和时分部分
                    date_match = re.match(r'(\w+\s+\d{1,2},?\s+\d{4})\s+(\d{1,2}:\d{2})\s*(AM|PM)?', date_str, re.IGNORECASE)
                    if date_match:
                        date_part = date_match.group(1)  # Mar 15, 2026
                        time_part = date_match.group(2)  # 11:29
                        am_pm = date_match.group(3) or "AM"  # PM
                        
                        # 转换 12 小时制为 24 小时制
                        hour, minute = map(int, time_part.split(":"))
                        if am_pm.upper() == "PM" and hour != 12:
                            hour += 12
                        elif am_pm.upper() == "AM" and hour == 12:
                            hour = 0
                        
                        # 解析日期
                        published_date = normalize_date(date_part, "%b %d, %Y")
                        # 手动添加时分秒
                        if published_date:
                            published_date = published_date.replace(
                                published_date.split("T")[1].split(".")[0],
                                f"{hour:02d}:{minute:02d}:00"
                            )

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": "",
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 Tweaktown 失败：{e}")
        return []


def scrape_imec(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 imec Reading Room (imec-int.com/en/reading-room) 的文章列表

    该站是 Next.js 前端 + Drupal 后端，列表不渲染在 HTML 里，
    直接从页面数据接口取 JSON：/api/page?route=%2Fen%2Freading-room
    返回的 blocks 里找 _type == "reading_room" 的块，items 即为文章列表。

    每个 item 字段：
    - title: 标题
    - url:   相对链接（/en/press/xxx 或 /en/articles/xxx）
    - date:  "2026-10-30 13:00:00"（布鲁塞尔当地时间）
    - _type: press / article / podcast 等

    Args:
        url: 网站 URL（配置文件里的阅读页地址，用于解析 host 和 route）
        limit: 获取文章数量上限
    """
    from urllib.parse import urlparse, quote

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }

    results = []

    try:
        parsed = urlparse(url)
        site_base = f"{parsed.scheme}://{parsed.netloc}"
        route = parsed.path or "/en/reading-room"

        # Drupal 数据接口（与前端渲染用的是同一个）
        api_url = (
            "https://drupal.imec-int.com/api/page?route=" + quote(route, safe="")
        )

        response = requests.get(
            api_url,
            headers=headers,
            timeout=20,
            proxies={"http": None, "https": None},
        )

        if response.status_code != 200:
            print(f"请求失败，状态码：{response.status_code}")
            return []

        data = response.json()
        blocks = data.get("blocks") or []

        items = []
        for block in blocks:
            if block.get("_type") == "reading_room":
                items = block.get("items") or []
                break

        print(f"  找到 {len(items)} 篇文章")

        for item in items[:limit]:
            # 播客/专题页不是文章，跳过
            if item.get("_type") in ("podcast", "dossier"):
                continue

            title = (item.get("title") or "").strip()
            link = item.get("url") or ""
            if link:
                link = urljoin(site_base, link)

            date_str = (item.get("date") or "").strip()
            published_date = None
            if date_str:
                # "2026-10-30 13:00:00" -> ISO，normalize_date 要求带 T
                published_date = normalize_date(date_str.replace(" ", "T"))

            summary = item.get("description") or ""

            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": summary,
                        "published": date_str,
                        "published_date": published_date,
                    }
                )

        print(f"  成功获取 {len(results)} 篇文章")
        return results

    except Exception as e:
        print(f"爬取 imec 失败：{e}")
        return []


_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _parse_english_date(text: str) -> str:
    """从英文文本里抓 "November 04, 2026" / "4 November 2026" 这类日期。"""
    if not text:
        return ""

    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", text)
    if m and m.group(1).lower() in _MONTHS:
        month = _MONTHS[m.group(1).lower()]
        return f"{m.group(3)}-{month:02d}-{int(m.group(2)):02d}"

    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})", text)
    if m and m.group(2).lower() in _MONTHS:
        month = _MONTHS[m.group(2).lower()]
        return f"{m.group(3)}-{month:02d}-{int(m.group(1)):02d}"

    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return m.group(0)

    return ""


def _qualcomm_items_from_sitemap(limit: int = 10) -> list[dict]:
    """兜底方案：从 sitemap 取最新的新闻稿链接，再用 og:title 补标题。

    Qualcomm 站是 SPA，正文/列表都要 JS 渲染；sitemap 更新有滞后，
    但比完全抓不到好，而且 Notion 按链接去重，重复项会被自动跳过。
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }

    resp = requests.get(
        "https://www.qualcomm.com/sitemap.xml",
        headers=headers,
        timeout=30,
        proxies={"http": None, "https": None},
    )
    if resp.status_code != 200:
        print(f"  sitemap 请求失败：{resp.status_code}")
        return []

    entries = re.findall(
        r"<url><loc>(.*?)</loc><lastmod>(.*?)</lastmod>", resp.text
    )
    releases = [(u, d) for u, d in entries if "/news/releases/" in u]
    releases.sort(key=lambda x: x[1], reverse=True)

    results = []
    for link, lastmod in releases[: limit * 2]:
        if len(results) >= limit:
            break
        try:
            page_resp = requests.get(
                link, headers=headers, timeout=20, proxies={"http": None, "https": None}
            )
            if page_resp.status_code != 200:
                continue
            m = re.search(
                r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', page_resp.text
            )
            if not m:
                continue
            title = m.group(1).strip()
            # og:title 常带 " | Qualcomm" 站点后缀，去掉
            title = re.sub(r"\s*\|\s*Qualcomm\s*$", "", title, flags=re.I).strip()
            if len(title) < 10:
                continue
            results.append(
                {
                    "title": title,
                    "link": link,
                    "summary": "",
                    "published": lastmod,
                    "published_date": normalize_date(lastmod),
                }
            )
        except Exception:
            continue

    return results


def scrape_qualcomm(url: str, limit: int = 10) -> list[dict]:
    """
    爬取 Qualcomm 新闻稿列表 (qualcomm.com/news/releases)

    站点是 AEM + React SPA，列表由 Coveo 搜索结果组件渲染，
    静态 HTML 里只有 "You need to enable JavaScript to run this app"。

    抓取策略：
    1. 主路径：sitemap.xml（带 lastmod）+ 每篇页面的 og:title，无需渲染，快且稳定
    2. 兜底：Playwright 渲染列表页，抽取 a[href*="/news/releases/"]（sitemap 无结果时）
    
    Args:
        url: 新闻列表页地址
        limit: 获取文章数量上限
    """
    # 优先走 sitemap：无需渲染，快且稳定（sitemap 带 lastmod，更新也算及时）
    results = _qualcomm_items_from_sitemap(limit)
    if results:
        print(f"  sitemap 获取 {len(results)} 篇，跳过 Playwright")
        return results

    print("  sitemap 无结果，改用 Playwright 渲染列表")

    from playwright.sync_api import sync_playwright

    results = []
    seen = set()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--window-size=1920,1080",
                ],
            )

            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                locale="en-US",
            )

            page = context.new_page()
            page.add_init_script(
                """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                """
            )

            page.goto(url, wait_until="domcontentloaded", timeout=120000)

            # 等 Coveo 列表渲染出来
            try:
                page.wait_for_selector(
                    'a[href*="/news/releases/"]', timeout=45000
                )
            except Exception:
                print("  等待新闻列表超时，尝试继续解析")

            page.wait_for_timeout(3000)

            raw = page.eval_on_selector_all(
                'a[href*="/news/releases/"]',
                """
                els => els.map(e => {
                    const box = e.closest('li, article, div[class*="result"]') || e.parentElement;
                    return {
                        href: e.href,
                        text: (e.innerText || e.textContent || '').trim(),
                        box: box ? (box.innerText || '') : ''
                    };
                })
                """,
            )

            browser.close()

        print(f"  页面解析到 {len(raw)} 个候选链接")

        for item in raw:
            href = (item.get("href") or "").split("?")[0]
            title = (item.get("text") or "").strip().replace("\n", " ")

            if not href or href in seen:
                continue
            # 过滤列表页/分页链接和非新闻稿
            if not re.search(r"/news/releases/\d{4}/\d{2}/", href):
                continue
            if len(title) < 10:
                continue

            seen.add(href)
            box = item.get("box") or ""
            date_str = _parse_english_date(box) or _parse_english_date(href)
            published_date = normalize_date(date_str) if date_str else None

            results.append(
                {
                    "title": title,
                    "link": href,
                    "summary": "",
                    "published": date_str,
                    "published_date": published_date,
                }
            )

            if len(results) >= limit:
                break

    except Exception as e:
        print(f"Playwright 爬取 Qualcomm 失败：{e}")

    print(f"  成功获取 {len(results)} 篇文章")
    return results


# ---------------------------------------------------------------- usbdev.ru

# 更新日志表格里的动作标记：[+] 新增、[U] 更新、[F] 修正、[-] 删除、[!] 事件
_UPDATE_MARKERS = {"+": "新增", "U": "更新", "F": "修正", "-": "删除", "!": "事件"}

_USBDEV_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


def _usbdev_proxies() -> dict:
    """取 usbdev.ru 的出口代理。

    站点只对俄罗斯 IP 放行：中国大陆直连、真实 Chromium、Cloudflare 类代理出口
    实测全是 403（连 robots.txt 都 403），只有俄区住宅 IP 能拿到 200。
    所以 GitHub Actions（Azure 机房 IP）必须走代理。
    优先读 USBDEV_PROXY，其次沿用通用 HTTP(S)_PROXY。
    """
    for env in ("USBDEV_PROXY", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.environ.get(env)
        if val and "://" in val:
            return {"http": val, "https": val}
    return None


def _parse_usbdev_entries(soup) -> list[tuple]:
    """从 /news/ 页解析「日期 + 动作 + 对象」三列表格。

    返回 [(ISO 日期, 动作标记, 对象名), ...]，保持页面顺序。
    页面本身存在插入乱序（如 10-01 之后又是 10-31），排序交给调用方。
    """
    rows = soup.select("article table tr") or soup.select("table tr")
    entries = []
    for tr in rows:
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(tds) < 3:
            continue
        m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", tds[0])
        if not m:
            continue  # 表头行
        day, month, year = m.groups()
        name = tds[2].strip()
        marker = tds[1].strip().strip("[]").strip()
        if not name:
            continue
        entries.append((f"{year}-{int(month):02d}-{int(day):02d}", marker, name))
    return entries


def scrape_usbdev(url: str, limit: int = 10) -> list[dict]:
    """爬取 USBDev.ru 的「文件更新日志」(usbdev.ru/news/)。

    这个站不是新闻站：WordPress 文章停在 2020 年，/feed/ 里只有一个 2020 年的 item，
    唯一在更新的是 /news/ 页的更新日志表格，格式为
    `05.10.2026 | [+] | SanDisk SSD Dashboard v5.3.2.4`，没有链接、没有正文。

    所以默认按天聚合成一条（mode="digest"）：
    - title:   "USBDev.ru update log — 2026-10-31 (2 items)"
    - summary: 当天全部条目，带 新增/更新 标记
    - link:    .../news/#2026-10-31（供 Notion 去重）
    limit 表示取最近多少天。

    mode="item" 时改为表格每一行一条（limit 表示条数），便于单独过滤某个工具。
    站点只放行俄罗斯 IP，出口代理见 _usbdev_proxies()。
    """
    proxies = _usbdev_proxies()

    print(f"  出口：{'代理 ' + list(proxies.values())[0] if proxies else '直连（境外 IP 会被 403）'}")

    try:
        resp = None
        # 免费/共享代理常出现连接被掐断，重试几次再放弃
        for attempt in range(3):
            try:
                resp = requests.get(
                    url,
                    headers=_USBDEV_HEADERS,
                    timeout=40,
                    proxies=proxies if proxies else {"http": None, "https": None},
                    verify=os.environ.get("USBDEV_INSECURE") != "1",
                )
                break
            except Exception as e:
                if attempt == 2:
                    raise
                print(f"  第 {attempt + 1} 次请求失败（{type(e).__name__}），重试...")
                time.sleep(3)
    except Exception as e:
        print(f"  请求失败：{e}")
        return []

    if resp.status_code == 403:
        if proxies:
            print("  HTTP 403：代理出口 IP 仍被拒绝，换一个俄罗斯出口再试")
        else:
            print("  HTTP 403：该站只允许俄罗斯 IP 访问，请设置 USBDEV_PROXY 后重试")
        return []

    if resp.status_code != 200:
        print(f"请求失败，状态码：{resp.status_code}")
        return []

    resp.encoding = resp.apparent_encoding or "utf-8"
    soup = BeautifulSoup(resp.text, "html.parser")

    entries = _parse_usbdev_entries(soup)
    print(f"  表格解析到 {len(entries)} 条记录")
    if not entries:
        print("  未解析到记录，页面结构可能已变")
        return []

    mode = SCRAPER_CONFIG.get("usbdev", {}).get("mode", "digest")
    results = []

    if mode == "item":
        for iso, marker, name in sorted(entries, key=lambda e: e[0], reverse=True)[:limit]:
            slug = hashlib.md5(f"{iso}-{name}".encode("utf-8")).hexdigest()[:8]
            results.append(
                {
                    "title": f"[USBDev] {name}",
                    "link": f"{url}#{iso}-{slug}",
                    "summary": f"{iso} {_UPDATE_MARKERS.get(marker, marker)}：{name}",
                    "published": iso,
                    "published_date": normalize_date(iso),
                }
            )
        print(f"  成功获取 {len(results)} 条记录")
        return results

    # digest：按天聚合，一天一条
    grouped = {}
    for iso, marker, name in entries:
        grouped.setdefault(iso, []).append((marker, name))

    for iso in sorted(grouped, reverse=True)[:limit]:
        day_items = grouped[iso]
        lines = []
        for marker, name in day_items:
            lines.append(f"- [{_UPDATE_MARKERS.get(marker, marker)}] {name}")
        results.append(
            {
                "title": (
                    f"USBDev.ru update log — {iso} "
                    f"({len(day_items)} item{'s' if len(day_items) > 1 else ''})"
                ),
                "link": f"{url}#{iso}",
                "summary": "\n".join(lines),
                "published": iso,
                "published_date": normalize_date(iso),
            }
        )

    print(f"  成功获取 {len(results)} 天 / 共 {sum(len(v) for v in grouped.values())} 条记录")
    return results


_ARM_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}
_ARM_FIELDS = "id,date_gmt,link,title,excerpt,featured_media"


def _arm_text(html: str) -> str:
    """把 WP REST 的 rendered HTML 转成纯文本（标题/摘要里带 &amp; 和零宽字符）。"""
    text = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def scrape_arm(url: str, limit: int = 10) -> list[dict]:
    """爬取 Arm Newsroom 的官方新闻稿与博客（newsroom.arm.com）。

    走 WordPress REST API，和 RSSHub 的 /arm/news、/arm/blog 两条路由读的是同一组接口：
    - news → /wp-json/wp/v2/news（官方新闻稿：财报、产品、合作）
    - blog → /wp-json/wp/v2/posts（技术博客）
    两个板块各自取最新若干条，按日期合并后再截到 limit。

    之所以不订阅 RSSHub：该路由 2026-11-13 才合入 RSSHub master，自建实例的版本更早
    （/arm/* 返回 404）；而 newsroom.arm.com 本身在中国大陆和 Actions 都能直连。
    实例升级后也可以换回 RSSHub 的两条 URL，二选一即可，别同时开（会重复处理）。
    """
    cfg = SCRAPER_CONFIG.get("arm", {})
    endpoints = cfg.get("endpoints") or {}
    if not endpoints:
        print("  arm 配置缺少 endpoints，跳过")
        return []

    per_page = max(1, min(int(cfg.get("per_page") or 20), 100))
    topics = cfg.get("topics") or []  # 可选：WP 专题 id 列表，留空=全部专题

    results = []
    seen = set()

    for section, api in endpoints.items():
        params = {
            "per_page": min(per_page, max(limit, 10)),
            "_fields": _ARM_FIELDS,
        }
        if topics:
            params["topics"] = ",".join(str(t) for t in topics)

        try:
            resp = requests.get(
                api,
                headers=_ARM_HEADERS,
                params=params,
                timeout=30,
                proxies={"http": None, "https": None},
            )
        except Exception as e:
            print(f"  [{section}] 请求失败：{type(e).__name__}: {str(e)[:100]}")
            continue

        if resp.status_code != 200:
            print(f"  [{section}] HTTP {resp.status_code}：{resp.text[:120]}")
            continue

        try:
            posts = resp.json()
        except Exception:
            print(f"  [{section}] 返回不是 JSON，接口可能已变")
            continue

        print(f"  [{section}] 接口返回 {len(posts)} 条")

        for post in posts:
            link = (post.get("link") or "").strip()
            if not link or link in seen:
                continue
            title = _arm_text((post.get("title") or {}).get("rendered"))
            if not title:
                continue
            seen.add(link)
            summary = _arm_text((post.get("excerpt") or {}).get("rendered"))
            date_gmt = (post.get("date_gmt") or "").strip()
            results.append(
                {
                    "title": title,
                    "link": link,
                    "summary": summary or title,
                    "published": date_gmt,
                    "published_date": normalize_date(date_gmt),
                }
            )

    if not results:
        print("  未获取到任何条目")
        return []

    results.sort(key=lambda i: i.get("published_date") or "", reverse=True)
    print(f"  合并去重后 {len(results)} 条，取最新 {min(limit, len(results))} 条")
    return results[:limit]


def scrape_architectlabs(url: str, limit: int = 10) -> list[dict]:
    """爬取 Architect Labs 官方博客（architectlabs.com/blog）的文章列表。

    该站无 RSS（/feed.xml、/rss.xml、/index.xml 全部 404），是 Next.js 静态站，
    但列表页 HTML 里直接渲染了全部文章条目，无需 Playwright：
    - 条目：a.group.block
    - 标题：h3
    - 链接：a 的 href（相对路径 /blog/xxx）
    - 日期：<time> 标签（格式 "November 18, 2026"）

    这是 AI 端到端设计 CPU 的一手信源（Frostbite / Redwood 都首发在这里），
    更新很慢，主要价值是抢首发而非走量。

    Args:
        url: 博客列表页 URL
        limit: 获取文章数量上限
    """
    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    results = []

    try:
        response = requests.get(url, headers=headers, timeout=25)
        if response.status_code != 200:
            print(f"  请求失败，状态码：{response.status_code}")
            return []
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    cards = soup.select("a.group.block[href^='/blog/']")
    print(f"  找到 {len(cards)} 个条目")

    base = "https://architectlabs.com"
    for card in cards[:limit]:
        title_tag = card.find("h3")
        title = title_tag.get_text(" ", strip=True) if title_tag else ""
        href = card.get("href", "")
        if not title or not href:
            continue

        link = href if href.startswith("http") else base + href
        time_tag = card.find("time")
        date_text = time_tag.get_text(" ", strip=True) if time_tag else ""

        results.append({
            "title": title,
            "link": link,
            "summary": title,
            "published": date_text,
            "published_date": normalize_date(date_text, "%B %d, %Y"),
        })

    results.sort(key=lambda i: i.get("published_date") or "", reverse=True)
    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def scrape_minimax(url: str, limit: int = 10) -> list[dict]:
    """爬取 MiniMax 官方 Research/Blog 列表（minimax.io/blog）。

    该站无 RSS（/feed 返回的是 HTML 页面而不是 XML），是 Next.js 站，
    但列表页 HTML 里直接渲染了全部研究条目，无需 Playwright：
    - 条目：a[class*='BlogList_card']（类名带 CSS Modules hash，用前缀匹配）
    - 卡片文本形如 "{标题} {YYYY-MM-DD} Learn More >"，日期直接从文本里正则取
    - 链接：a 的 href（相对路径 /blog/xxx）

    这是 MiniMax 发布新模型/技术报告的一手信源（M4 技术报告首发在这里），
    价值在于抢「国产算力适配」这类消息的源头，而不是等中文媒体二手转述。

    Args:
        url: 博客列表页 URL
        limit: 获取文章数量上限
    """
    import re

    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    results = []

    try:
        response = requests.get(url, headers=headers, timeout=25)
        if response.status_code != 200:
            print(f"  请求失败，状态码：{response.status_code}")
            return []
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    cards = soup.select("a[class*='BlogList_card'][href^='/blog/']")
    print(f"  找到 {len(cards)} 个条目")

    base = "https://www.minimax.io"
    for card in cards[:limit]:
        text = card.get_text(" ", strip=True)
        href = card.get("href", "")
        if not text or not href:
            continue

        date_match = re.search(r"(\d{4}-\d{2}-\d{2})", text)
        date_text = date_match.group(1) if date_match else ""

        # 卡片文本是 "{标题} {日期} Learn More >"，截掉日期及其后的尾巴
        title = text.split(date_text)[0] if date_text else text
        title = re.sub(r"\s*(Learn More\s*>?|NEW)\s*$", "", title).strip()
        if not title:
            continue

        link = href if href.startswith("http") else base + href

        results.append({
            "title": title,
            "link": link,
            "summary": title,
            "published": date_text,
            "published_date": normalize_date(date_text, "%Y-%m-%d") or date_text,
        })

    results.sort(key=lambda i: i.get("published_date") or "", reverse=True)
    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def _lexical_plain_text(node, out):
    """递归抽取 Payload CMS Lexical 富文本 JSON 里的所有 text 节点。"""
    if isinstance(node, dict):
        if isinstance(node.get("text"), str):
            out.append(node["text"])
        for value in node.values():
            _lexical_plain_text(value, out)
    elif isinstance(node, list):
        for value in node:
            _lexical_plain_text(value, out)


def scrape_zhipu(url: str, limit: int = 10) -> list[dict]:
    """爬取智谱 / Z.ai 官方博客（走官网 CMS API，不解析 Next.js 流式 HTML）。

    - API: https://www.zhipuai.cn/api/articles?limit=N
    - 字段: title_zh / title_en / createAt / externalUrl_en / content_zh(Lexical JSON)
    - 官网页面 self.__next_f.push 里是 RSC 转义数据，直接解析 HTML 拿不到链接，
      所以走 API；正文是 Lexical JSON，用 _lexical_plain_text 抽成纯文本塞进 summary，
      因为 z.ai 文章页对静态抓取返回空正文（SPA），主流程会回退到这个 summary。
    - 没有 externalUrl_en 的条目跳过（无法构造可靠链接，宁缺毋滥）。
    """
    api = "https://www.zhipuai.cn/api/articles"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    try:
        resp = requests.get(api, params={"limit": max(limit * 2, 30)},
                            headers=headers, timeout=25)
        docs = resp.json().get("docs", []) if resp.status_code == 200 else []
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    results = []
    for doc in docs:
        if doc.get("category") != "blog":
            continue
        link = doc.get("externalUrl_en") or ""
        if not link.startswith("http"):
            continue
        title = doc.get("title_zh") or doc.get("title_en") or ""
        if not title:
            continue

        texts = []
        _lexical_plain_text(doc.get("content_zh") or doc.get("content_en"), texts)
        body = " ".join(t.strip() for t in texts if t.strip())[:8000]

        date_raw = str(doc.get("createAt") or "")[:10]
        results.append({
            "title": title,
            "link": link,
            "summary": body or title,
            "published": date_raw,
            "published_date": normalize_date(date_raw, "%Y-%m-%d") or date_raw,
        })
        if len(results) >= limit:
            break

    results.sort(key=lambda i: i.get("published_date") or "", reverse=True)
    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def scrape_kimi(url: str, limit: int = 10) -> list[dict]:
    """爬取月之暗面 Kimi 研究博客（kimi.com/en/blog）。

    - 列表页 HTML 直接渲染：`.cards-list .menu-card` 是正文卡片，
      `.blog-featured-card-slot` 里是同一条的重复 featured，取 cards-list 可避开。
    - 卡片内：`a[href^='/en/blog/']` 链接、h2/h3 标题、`p.card-date` 日期（YYYY-MM-DD）。
    - 文章页正文静态可抓，无需 Playwright。
    """
    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    try:
        resp = requests.get(url, headers=headers, timeout=25)
        if resp.status_code != 200:
            print(f"  请求失败，状态码：{resp.status_code}")
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    cards = soup.select(".cards-list .menu-card")
    print(f"  找到 {len(cards)} 个条目")

    base = "https://www.kimi.com"
    results = []
    for card in cards[:limit]:
        a = card.find("a", href=lambda h: h and h.startswith("/en/blog/"))
        if not a:
            continue
        heading = card.find(["h2", "h3", "h4"])
        title = heading.get_text(" ", strip=True) if heading else (a.get("aria-label") or "")
        date_tag = card.select_one(".card-date")
        date_text = date_tag.get_text(" ", strip=True) if date_tag else ""
        if not title:
            continue

        href = a["href"]
        link = href if href.startswith("http") else base + href
        results.append({
            "title": title,
            "link": link,
            "summary": title,
            "published": date_text,
            "published_date": normalize_date(date_text, "%Y-%m-%d") or date_text,
        })

    results.sort(key=lambda i: i.get("published_date") or "", reverse=True)
    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def scrape_qwen(url: str, limit: int = 10) -> list[dict]:
    """爬取阿里通义千问官方博客（走 qwen.ai 文章 API）。

    - qwen.ai/blog 是纯 SPA，静态 HTML 里没有文章链接；qwenlm.github.io 的
      index.xml 虽然可用但停在 2025-09，已不适合做信源。
    - 从前端 bundle 找到 API: /api/v2/article/retrieval?type=qwen_ai&language=...
      返回 41 篇，字段 title / path / content(完整 HTML) / extra.date。
    - 文章页 `https://qwen.ai/blog?id={path}` 有 SSR，但通用正文抽取拿不到，
      所以这里把 content 抽成纯文本放 summary，主流程抓不到正文时会回退用它。
    - 取 en-US 版本：标题已是英文，和库里其他英文源一致，title_cn 由 LLM 翻。
    """
    from bs4 import BeautifulSoup

    api = "https://qwen.ai/api/v2/article/retrieval"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": "https://qwen.ai/blog",
    }
    try:
        resp = requests.get(
            api, params={"type": "qwen_ai", "language": "en-US"},
            headers=headers, timeout=25,
        )
        articles = (resp.json().get("data") or {}).get("articles", []) if resp.status_code == 200 else []
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    def _date_of(a):
        return str((a.get("extra") or {}).get("date") or "")[:10]

    results = []
    for a in sorted(articles, key=_date_of, reverse=True)[:limit]:
        path = a.get("path") or ""
        title = a.get("title") or ""
        if not path or not title:
            continue
        html = a.get("content") or ""
        if html:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            body = soup.get_text(" ", strip=True)[:8000]
        else:
            body = (a.get("extra") or {}).get("introduction") or title

        date_text = _date_of(a)
        results.append({
            "title": title,
            "link": f"https://qwen.ai/blog?id={path}",
            "summary": body or title,
            "published": date_text,
            "published_date": normalize_date(date_text, "%Y-%m-%d") or date_text,
        })

    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def scrape_deepseek(url: str, limit: int = 10) -> list[dict]:
    """爬取 DeepSeek 官网研究与动态（www.deepseek.com/zh/news/）。

    - 列表页 HTML 直接渲染：`a.ds-news-hero-card` / 其他 `/news/xxx/` 链接。
      卡片内 h2 是标题、`.ds-text-description` 是日期、`p.ds-text-body-sm` 是摘要。
    - 页面没声明 charset，requests 会误判成 ISO-8859-1，必须显式按 utf-8 解码，
      否则正文全是乱码（同 jiclaw_core.fetch_article_content 里的对应修复）。
    - 只收带日期的条目：页面下方还有几个无日期的旧模型导航卡，不是新动态。
    """
    import re

    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    try:
        resp = requests.get(url, headers=headers, timeout=25)
        if resp.status_code != 200:
            print(f"  请求失败，状态码：{resp.status_code}")
            return []
        soup = BeautifulSoup(resp.content.decode("utf-8", errors="replace"),
                             "html.parser")
    except Exception as e:
        print(f"  请求/解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    base = "https://www.deepseek.com"
    results, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/news/") or href in ("/news/",) or href in seen:
            continue
        seen.add(href)

        heading = a.find("h2") or a.find("h3")
        title = heading.get_text(" ", strip=True) if heading else ""
        desc = a.select_one("p.ds-text-body-sm")
        summary = desc.get_text(" ", strip=True) if desc else title

        date_tag = a.select_one(".text-ds-description")
        date_text = date_tag.get_text(" ", strip=True) if date_tag else ""
        m = re.search(r"(20\d\d)\s*年\s*(\d+)\s*月\s*(\d+)\s*日", date_text)
        if not m or not title:
            continue
        date_iso = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"

        results.append({
            "title": title,
            "link": base + href,
            "summary": summary,
            "published": date_iso,
            "published_date": normalize_date(date_iso, "%Y-%m-%d") or date_iso,
        })
        if len(results) >= limit:
            break

    print(f"  解析出 {len(results)} 条文章")
    return results[:limit]


def _scrape_mofcom_column(
    api_url: str, column: dict, base: str, headers: dict, limit: int
) -> list[dict]:
    """抓取商务部安全与管制局单个 jpaas 栏目（返回该栏目按日期降序的条目）。"""
    params = dict(column.get("api_params") or {})
    col_headers = dict(headers, Referer=column.get("url") or headers.get("Referer", ""))

    resp = None
    for verify in (True, False):
        try:
            resp = requests.get(api_url, params=params, headers=col_headers,
                                timeout=25, verify=verify)
            break
        except Exception as e:
            # 本地/部分网络经 MITM 代理时证书链校验会失败（SSLV3 handshake failure），
            # GitHub Actions 直连不需要，但保留 verify=False 兜底提高各环境兼容性。
            if verify:
                print(f"  证书校验失败，重试一次（verify=False）：{type(e).__name__}")
                continue
            print(f"  列表 API 请求失败：{type(e).__name__}: {str(e)[:100]}")
            return []

    if resp is None or resp.status_code != 200:
        print(f"  列表 API 请求失败，状态码：{getattr(resp, 'status_code', None)}")
        return []
    try:
        payload = resp.json()
        html = (payload.get("data") or {}).get("html") or ""
        if not html:
            print("  列表 API 未返回 html 内容")
            return []
        soup = BeautifulSoup(html, "html.parser")
    except Exception as e:
        print(f"  列表 API 解析失败：{type(e).__name__}: {str(e)[:100]}")
        return []

    results = []
    seen = set()
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        if "/art/" not in href or ".html" not in href:
            continue
        # 日期在同级 <span>[2026-12-14]</span>，标题用 title 属性最完整
        li = a.find_parent("li") or a.parent
        date_text = ""
        if li:
            m = re.search(r"(20\d{2}-\d{2}-\d{2})", li.get_text(" ", strip=True))
            if m:
                date_text = m.group(1)
        if not date_text:
            continue

        title = a.get("title") or a.get_text(" ", strip=True)
        if not title or href in seen:
            continue
        seen.add(href)

        link = urljoin(base, href)
        # 列表项没有摘要，先用标题兜底；正文由 process 环节抓取 div#zoom.art-con
        results.append({
            "title": title.strip(),
            "link": link,
            "summary": title.strip(),
            "published": date_text,
            "published_date": normalize_date(date_text, "%Y-%m-%d") or date_text,
        })
        if len(results) >= limit:
            break

    print(f"  [{column.get('name', '栏目')}] 解析出 {len(results)} 条")
    return results


def scrape_mofcom(url: str, limit: int = 10) -> list[dict]:
    """爬取中国商务部·安全与管制局（aqygzj.mofcom.gov.cn）的两个一手栏目。

    - /flzc/gzjgfxwj/「规章及规范性文件」：出口管制管控名单/关注名单增删、
      反制措施公告（如 2026 年第 68 号公告将德国辛德豪瑟材料移出管控名单）。
    - /zhxx/「综合信息」：商务部新闻发言人答记者问，如 2026-12-23 对信越（长汀）
      科技、赣州三德稀土两家企业违规出口金属镓的行政处罚。国内媒体全部转载自它。

    - 列表页本身是 JS 渲染的空壳，真正的数据由 jpaas 静态发布 API 返回 JSON，
      正文在 resp["data"]["html"] 里是一段 <ul>。
    - 文章页正文是静态 HTML：div#zoom.art-con，可直接被 fetch_article_content 解析。
    - 只收带 [YYYY-MM-DD] 日期的条目，靠日期识别列表项而非依赖易变 class。
    - 两个栏目按「各栏目内部时间降序 + 栏目间轮询」合并，避免高频栏目挤掉公告。
    """
    cfg = SCRAPER_CONFIG.get("mofcom", {})
    api_url = cfg.get("api_url") or ""
    columns = cfg.get("columns") or [{
        "name": "规章及规范性文件",
        "url": url,
        "api_params": cfg.get("api_params") or {},
    }]
    base = "https://aqygzj.mofcom.gov.cn"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": url,
    }

    per_col = [
        _scrape_mofcom_column(api_url, col, base, headers, limit)
        for col in columns
    ]
    merged = []
    seen = set()
    for idx in range(limit):
        for col_items in per_col:
            if idx >= len(col_items) or len(merged) >= limit:
                continue
            item = col_items[idx]
            if item["link"] in seen:
                continue
            seen.add(item["link"])
            merged.append(item)
        if all(idx >= len(col_items) for col_items in per_col):
            break

    print(f"  解析出 {len(merged)} 条公告/答记者问")
    return merged[:limit]


HOUSE_CCP_BASE = "https://chinaselectcommittee.house.gov"


def _parse_house_ccp_html(html: str, limit: int = 10) -> list[dict]:
    """解析美国众议院中国问题特别委员会新闻稿列表页（Drupal views）。"""
    soup = BeautifulSoup(html, "html.parser")
    results = []
    for row in soup.select("div.views-row"):
        link_tag = row.select_one("div.h3 a")
        if not link_tag:
            continue
        href = (link_tag.get("href") or "").strip()
        # 只收 /media/press-releases/ 的稿件：同一份报告/调查会在
        # /media/reports/、/media/investigations/ 再挂一份，标题相同、URL 不同，
        # 不过滤会入库两条。
        if "/media/press-releases/" not in href:
            continue
        title = link_tag.get_text(strip=True)
        date_tag = row.select_one("div.col-auto")
        date_str = date_tag.get_text(strip=True) if date_tag else ""
        summary_tag = row.select_one("div.evo-press-release__body")
        summary = summary_tag.get_text(" ", strip=True) if summary_tag else ""
        if not title or not href:
            continue
        results.append(
            {
                "title": title,
                "link": urljoin(HOUSE_CCP_BASE, href),
                "summary": summary[:500],
                "published": date_str,
                "published_date": normalize_date(date_str, "%B %d, %Y"),
            }
        )
        if len(results) >= limit:
            break
    return results


def scrape_house_ccp(url: str, limit: int = 10) -> list[dict]:
    """
    爬取美国众议院「中国问题特别委员会」（Select Committee on China）官网新闻稿。

    2026-11-20 基辛格（Pat Gelsinger）在「Outproducing the CCP: Restoring American
    Manufacturing」听证会书面证词 “We must move swiftly to end DUV machine sales to
    China” 的最早公开出处（证词 PDF 在 docs.house.gov）；12 月 Semafor 播客重提、
    中文媒体跟进报道，源头都是这场听证。

    站点是 Drupal 静态 HTML，无 WAF；列表页每页 20 条、按时间倒序（翻页 ?page=N），
    日期在 div.col-auto（如 December 23, 2026），正文页 fetch_article_content 可直接抽。
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=20,
            proxies={"http": None, "https": None},
        )
        response.encoding = "utf-8"
        if response.status_code != 200:
            print(f"  众议院中国问题特别委员会请求失败，状态码：{response.status_code}")
            return []
        results = _parse_house_ccp_html(response.text, limit)
        print(f"  解析出 {len(results)} 条新闻稿")
        return results
    except Exception as e:
        print(f"爬取众议院中国问题特别委员会失败：{e}")
        return []


# ---------------------------------------------------------------------------
# 稀土 / 关键矿产源（与半导体出口管制互为制衡的政策线）
# ---------------------------------------------------------------------------


def _fetch_html_lenient(url: str, headers: dict, timeout: int = 20) -> str:
    """GET 一个静态页并返回 utf-8 文本。

    本地网络经 MITM 代理时证书链校验可能失败（SSLV3 handshake failure），
    verify=True 失败时用 verify=False 重试一次；GitHub Actions 直连只走第一次。
    这几站响应头没声明 charset（或声明 ISO-8859-1），统一按 utf-8 解。
    """
    for verify in (True, False):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout, verify=verify)
        except Exception as e:
            if verify:
                continue
            print(f"  请求失败：{type(e).__name__}: {str(e)[:100]} ({url})")
            return ""
        if resp.status_code != 200:
            print(f"  请求失败，状态码：{resp.status_code} ({url})")
            return ""
        return resp.content.decode("utf-8", errors="replace")
    return ""


SMM_BASE = "https://news.smm.cn"


def _smm_list(html: str, kind: str) -> list[dict]:
    """从 SMM 页面的 __NEXT_DATA__ JSON 取条目列表。kind: news（要闻）/ live（快讯）。"""
    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    if not m:
        print("  SMM 页面缺少 __NEXT_DATA__")
        return []
    try:
        props = json.loads(m.group(1))["props"]["pageProps"]
        if kind == "live":
            return props["liveListData"]["data"]["data"]["listList"] or []
        return props["newsList"]["data"]["listList"] or []
    except (ValueError, KeyError, TypeError) as e:
        print(f"  SMM 列表解析失败：{type(e).__name__}: {e}")
        return []


def _smm_item(row: dict, kind: str) -> dict | None:
    title = (row.get("title") or "").strip()
    news_id = (row.get("newsId") or "").strip()
    if not title or not news_id:
        return None
    if kind == "live":
        link = f"{SMM_BASE}/live/detail/{news_id}"
    else:
        link = f"{SMM_BASE}/news/{news_id}"
    date_str = (row.get("date") or "").strip()
    # pubDate 是 Unix 秒（UTC），比只有日期的 date 精确；两者都没有才置 None。
    ts = row.get("pubDate")
    published_date = None
    if ts:
        published_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.000Z"
        )
    elif date_str:
        published_date = normalize_date(date_str, "%Y-%m-%d")
    return {
        "title": title,
        "link": link,
        "summary": (row.get("profile") or "").strip()[:500] or title,
        "published": date_str,
        "published_date": published_date,
        "_ts": ts or 0,
    }


def scrape_smm_rare(url: str, limit: int = 10) -> list[dict]:
    """爬取上海有色网（SMM）稀土频道：稀土金属要闻 + 稀土快讯，按发布时间倒序合并。

    - 要闻：news.smm.cn/l/al/pid/30（60 条/页，含政策转载、海外矿山项目、SMM 分析）；
    - 快讯：news.smm.cn/live/metal/30（30 条/页，政策/事件短讯，更新更快）；
    - 两个列表都是 Next.js SSR，数据在 <script id="__NEXT_DATA__"> 的 JSON 里，
      两者条目互不重叠（实测），合并去重后取前 limit 条。
    - **不要加进 TITLE_PRESCREEN_SITES**：稀土稿（出口管制/配额/海外矿山）大多不是
      「半导体公司新闻」，会被标题预筛批量判成不相关。是否半导体由正文分类
      category 决定（非半导体照样入库，只是 Telegram 走其他群组）。
    """
    cfg = SCRAPER_CONFIG.get("smm-rare", {})
    live_url = cfg.get("live_url") or f"{SMM_BASE}/live/metal/30"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    raw_items = []
    for page_url, kind in ((url, "news"), (live_url, "live")):
        html = _fetch_html_lenient(page_url, headers)
        if not html:
            continue
        rows = _smm_list(html, kind)
        items = [it for it in (_smm_item(r, kind) for r in rows) if it]
        print(f"  SMM {'快讯' if kind == 'live' else '要闻'}解析出 {len(items)} 条")
        raw_items.extend(items)

    raw_items.sort(key=lambda it: it.get("_ts") or 0, reverse=True)
    results = []
    seen = set()
    seen_titles = set()
    for it in raw_items:
        title_key = re.sub(r"\s+", "", it["title"])
        # 同一条消息常同时发快讯和要闻（title 相同、newsId 不同），按标题再去一次重，
        # 保留 pubDate 更新的那条；否则 Notion 会以不同 URL 入库两条。
        if it["link"] in seen or title_key in seen_titles:
            continue
        seen.add(it["link"])
        seen_titles.add(title_key)
        it.pop("_ts", None)
        results.append(it)
        if len(results) >= limit:
            break

    print(f"  解析出 {len(results)} 条稀土资讯")
    return results


ACREI_BASE = "https://www.ac-rei.org.cn"

# 通知公告里大量是协会自己会议的「关于召开…」「关于举办…」会务通知，不是行业消息。
_ACREI_MEETING_RE = re.compile(r"关于(?:召开|举办|组织开展)")
# 「通知公告」也会转一些跟稀土无关的部委通知（如人形机器人标准体系、信用评价），
# 只保留标题沾稀土/关键矿产/两用物项的。
_ACREI_NOTICE_RE = re.compile(r"稀土|稀有|矿产|磁|两用物项|出口管制|镓|锗|锑|钨")


def _parse_acrei_home(html: str) -> list[dict]:
    """解析中国稀土行业协会首页的资讯板块。

    首页表格顺序固定：
      table.tab_news_table[0] 通知公告（含工信部等政策通知）
      table.tab_news_table[1] 协会动态（协会自身走访/会议，不收）
      table.card_news_table[0] 国内要闻
      table.card_news_table[1] 国际资讯
      table.card_news_table[2..] 市场分析/价格指数/政策法规等（不收）
    每个条目是 <td onclick='view("<uuid>")' title="...">，同行的日期 td
    class 含 time；文章页 URL 为 /article/<uuid>。
    """
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.select("table.tab_news_table")[:1] + soup.select("table.card_news_table")[:2]
    results = []
    seen = set()
    for ti, tbl in enumerate(tables):
        for td in tbl.select("td[onclick^='view(']"):
            m = re.search(r'view\("([0-9a-f-]+)"\)', td.get("onclick") or "")
            if not m:
                continue
            title = (td.get("title") or td.get_text(" ", strip=True)).strip()
            if not title or _ACREI_MEETING_RE.search(title):
                continue
            if ti == 0 and not _ACREI_NOTICE_RE.search(title):
                continue
            tr = td.find_parent("tr")
            date_td = tr.select_one("td[class*='time']") if tr else None
            date_str = date_td.get_text(strip=True) if date_td else ""
            link = f"{ACREI_BASE}/article/{m.group(1)}"
            if link in seen:
                continue
            seen.add(link)
            results.append({
                "title": title,
                "link": link,
                "summary": title,
                "published": date_str,
                "published_date": normalize_date(date_str, "%Y-%m-%d") if date_str else None,
            })
    return results


def scrape_ac_rei(url: str, limit: int = 10) -> list[dict]:
    """爬取中国稀土行业协会（ac-rei.org.cn）的通知公告/国内要闻/国际资讯。

    - 工信部《稀土管理条例》配套通知、商务部公告转载最早出现在「通知公告」；
      国内要闻/国际资讯覆盖矿山、配额、海外项目（巴西、马来西亚、法国储备等）。
    - 列表与正文都是静态 HTML（无 WAF、无 RSS），文章页正文在 div.news_info。
    - 不要加进 TITLE_PRESCREEN_SITES（理由同 SMM 稀土源）。
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    html = _fetch_html_lenient(url, headers)
    if not html:
        return []
    items = _parse_acrei_home(html)
    items.sort(key=lambda it: it.get("published") or "", reverse=True)
    # 同一篇稿被重复挂在不同日期（如「巴西愿同欧盟建立稀土等伙伴关系」两条），
    # 按标题去重只留最新一条，避免 Notion 重复入库。
    results = []
    seen_titles = set()
    for it in items:
        title_key = re.sub(r"\s+", "", it["title"])
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        results.append(it)
        if len(results) >= limit:
            break
    print(f"  解析出 {len(results)} 条稀土协会资讯")
    return results


EXPORT_CONTROL_BASE = "https://exportcontrol.mofcom.gov.cn"
# 首页只取这三个栏目：国内动态（含商务部发言人答记者问）、国际动态、各方观点；
# 常见问题/合规服务/政策法规等常设栏目不取（低频且多为制度文件）。
_EXPORT_CONTROL_PREFIXES = ("/article/gndt/", "/article/gjdt/", "/article/zjsj/")


def _export_control_dates(api_url: str, columns, headers: dict) -> dict:
    """取出口管制信息网三个栏目的 url → 发布时间映射。

    列表接口 getColumnList 的响应头声明 ISO-8859-1，且 title/content 的中文
    已损坏成 '?'，只有 url 与 publishTimeStr 可用，所以标题改从首页静态 HTML 取。
    """
    date_map = {}
    for column_id in columns or (1, 2, 16):
        body = ""
        for verify in (True, False):
            try:
                resp = requests.post(
                    api_url,
                    data={"pageNumber": 1, "columnID": column_id, "title": ""},
                    headers=headers,
                    timeout=20,
                    verify=verify,
                )
            except Exception as e:
                if verify:
                    continue
                print(f"  日期接口请求失败：{type(e).__name__}: {str(e)[:100]}")
                continue
            if resp.status_code != 200:
                continue
            body = resp.content.decode("utf-8", errors="replace")
            break
        if not body:
            continue
        try:
            rows = json.loads(body)["pageInfo"]["rows"] or []
        except (ValueError, KeyError, TypeError):
            continue
        for row in rows:
            href = (row.get("url") or "").strip()
            if href:
                date_map[href] = (row.get("publishTimeStr") or "").strip()
    return date_map


def scrape_exportcontrol(url: str, limit: int = 10) -> list[dict]:
    """爬取商务部「中国出口管制信息网」（exportcontrol.mofcom.gov.cn）。

    - 商务部产业安全与进出口管制局主办，国内动态/国际动态/各方观点覆盖稀土与
      半导体两用物项出口管制（如「美对量子、半导体领域相关物项实施出口管制」
      「两用物项常见问题解答之四（稀土）」）。
    - 首页 HTML 静态直出 <a title> 标题；日期只能从栏目接口 getColumnList 取，
      接口拿不到日期（超出前 20 条）的老条目排在最后。
    - 文章页正文在 div.u-art-box div.bd（fetch_site_specific_content 已加分支）。
    - 不要加进 TITLE_PRESCREEN_SITES：这里的「国内动态」一半是发言人答记者问，
      与半导体关系需要看正文（例如稀土管制答问），预筛容易误杀。
    """
    cfg = SCRAPER_CONFIG.get("exportcontrol", {})
    api_url = (
        cfg.get("api_url")
        or f"{EXPORT_CONTROL_BASE}/edi_ecms_web_front/front/column/getColumnList"
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    html = _fetch_html_lenient(url, headers)
    if not html:
        return []
    date_map = _export_control_dates(api_url, cfg.get("columns"), headers)
    soup = BeautifulSoup(html, "html.parser")

    results = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href.startswith(_EXPORT_CONTROL_PREFIXES) or not href.endswith(".html"):
            continue
        if href in seen:
            continue
        title = (a.get("title") or a.get_text(" ", strip=True)).strip()
        if not title:
            continue
        seen.add(href)
        time_str = date_map.get(href, "")
        published_date = None
        if time_str:
            published_date = (
                normalize_date(time_str, "%Y-%m-%d %H:%M:%S")
                or normalize_date(time_str[:10], "%Y-%m-%d")
            )
        results.append({
            "title": title,
            "link": urljoin(EXPORT_CONTROL_BASE + "/", href),
            "summary": title,
            "published": time_str,
            "published_date": published_date,
            "_sort": time_str,
        })

    results.sort(key=lambda it: it.get("_sort") or "", reverse=True)
    for it in results:
        it.pop("_sort", None)
    print(f"  解析出 {len(results)} 条出口管制动态")
    return results[:limit]


_SAMSUNG_BASE = "https://semiconductor.samsung.com"


def scrape_samsung_techblog(url: str, limit: int = 10) -> list[dict]:
    """爬取三星半导体官方 Tech Blog（semiconductor.samsung.com）。

    - 站点无 RSS；Tech Blog 列表页（AEM）通过检索接口 insightfinder 异步加载。
      参数取自列表页的隐藏表单：site=semi / category=newsroom /
      subcategory='tech blog.webinar' / stage=prd / sort=Newest。
    - sitemap.xml 虽有 500 篇 tech-blog，但 lastmod 全站统一为同一天，不能判新旧；
      检索接口返回 publishDt / sortDate 且默认按时间倒序，适合增量抓取。
    - 正文是静态 HTML（fetch_article_content 通用抽取即可，约 2 万字符）。
    """
    cfg = SCRAPER_CONFIG.get("samsung-techblog", {})
    api_url = cfg.get("api_url") or "https://search.semiconductor.samsung.com/semi/insightfinder"
    params = {
        "site": "semi",
        "num": max(12, limit),
        "pageno": 1,
        "sort": "Newest",
        "category": "newsroom",
        "subcategory": "tech blog.webinar",
        "pagetype": "page",
        "stage": "prd",
        "onlyfilter": "N",
        "qrange": "detail",
        "writername": "",
    }
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": url,
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }
    try:
        resp = requests.get(api_url, params=params, headers=headers, timeout=30, proxies=PROXIES)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"爬取三星半导体 Tech Blog 失败：{e}")
        return []

    groups = (data.get("response") or {}).get("resultData", {}).get("resultList") or []
    rows = []
    for group in groups:
        if isinstance(group, dict):
            rows.extend(group.get("insightLandingContentList") or [])
    if not rows:
        print("  三星半导体 Tech Blog 未返回条目")
        return []

    results = []
    seen = set()
    for row in rows:
        page_url = (row.get("pageUrl") or "").strip()
        if "/news-events/tech-blog/" not in page_url:
            continue
        link = urljoin(_SAMSUNG_BASE + "/", page_url)
        if link in seen:
            continue
        seen.add(link)
        title = (row.get("title") or row.get("staticEngTitle") or "").strip()
        if not title:
            continue
        date_str = (row.get("publishDt") or row.get("sortDate") or "").strip()
        summary = (row.get("description") or "").strip()[:500] or title
        results.append({
            "title": title,
            "link": link,
            "summary": summary,
            "published": date_str,
            "published_date": normalize_date(date_str, "%Y-%m-%d") if date_str else None,
        })
        if len(results) >= limit:
            break

    print(f"  解析出 {len(results)} 条三星半导体 Tech Blog 文章")
    return results


# 爬虫函数映射表
SCRAPER_FUNCTIONS = {
    "semi-insights": scrape_semi_insights,
    "icsmart": scrape_icsmart,
    "aijiwei": scrape_aijiwei,
    "lam-research": scrape_lam_research,
    "lumentum": scrape_lumentum,
    "nvidia": scrape_nvidia,
    "nvidia-dev": scrape_nvidia_dev,
    "intel": scrape_intel,
    "coherent": scrape_coherent,
    "iccsz": scrape_iccsz,
    "broadcom": scrape_broadcom,
    "broadcom-blog": scrape_broadcom_blog,
    "tweaktown": scrape_tweaktown,
    "barrons": scrape_barrons,
    "bits-chips": scrape_bits_chips,
    "imec": scrape_imec,
    "qualcomm": scrape_qualcomm,
    "usbdev": scrape_usbdev,
    "arm": scrape_arm,
    "architectlabs": scrape_architectlabs,
    "minimax": scrape_minimax,
    "zhipu": scrape_zhipu,
    "kimi": scrape_kimi,
    "qwen": scrape_qwen,
    "deepseek": scrape_deepseek,
    "mofcom": scrape_mofcom,
    "house-ccp": scrape_house_ccp,
    "smm-rare": scrape_smm_rare,
    "ac-rei": scrape_ac_rei,
    "exportcontrol": scrape_exportcontrol,
    "samsung-techblog": scrape_samsung_techblog,
}


def scrape_site(site_name: str, limit: int = 10, use_proxy: bool = False) -> list[dict]:
    """
    根据网站名称调用对应的爬虫函数

    Args:
        site_name: 网站名称（如 "semi-insights"）
        limit: 获取文章数量上限
        use_proxy: 是否使用代理（默认 False）

    Returns:
        文章列表，每项包含 title, link, summary, published_date
    """
    if site_name not in SCRAPER_CONFIG:
        print(f"未找到网站配置：{site_name}")
        return []

    config = SCRAPER_CONFIG[site_name]
    url = config["url"]

    print(f"开始爬取网站：{config['name']} ({url})")

    # 调用对应的爬虫函数
    scraper_func = SCRAPER_FUNCTIONS.get(site_name)
    if scraper_func:
        # 只有 lam-research 需要代理，lumentum 不需要
        if site_name == "lam-research":
            return scraper_func(url, limit, use_proxy=use_proxy)
        elif site_name == "lumentum":
            return scraper_func(url, limit, use_proxy=False)  # Lumentum 不使用代理
        else:
            return scraper_func(url, limit)

    # 如果没有专用爬虫，返回空列表
    print(f"未找到 {site_name} 的爬虫实现")
    return []


def get_available_sites() -> list[str]:
    """获取所有可用的爬虫网站名称"""
    return list(SCRAPER_CONFIG.keys())
