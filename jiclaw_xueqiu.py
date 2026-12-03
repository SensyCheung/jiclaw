"""jiclaw_xueqiu.py - 把 A 股相关事件同步成雪球短帖。

链路：risk_events/latest.json → A 股筛选（ashare_config）→ 抓正文 → LLM 纯信息摘要
     → POST https://xueqiu.com/statuses/update.json → 去重记录

雪球没有官方开放 API，发帖走社区逆向接口 + cookie（xq_a_token）。token 数周至数月
失效一次，失效后重新从浏览器复制 XUEQIU_COOKIE 即可。

用法：
  python jiclaw_xueqiu.py --probe                 # 只验证 cookie 是否有效
  python jiclaw_xueqiu.py --dry-run               # 只生成并打印，不发
  python jiclaw_xueqiu.py --dry-run --only <post_id>
  python jiclaw_xueqiu.py --limit 1               # 真发，最多 1 条
  python jiclaw_xueqiu.py --limit 2 --since-days 3

环境变量：
  XUEQIU_COOKIE         必填（发帖时）。浏览器里 xueqiu.com 的完整 cookie，须含 xq_a_token
  XUEQIU_SESSION_TOKEN  可选。部分账号发帖需要表单里的 session_token
  XUEQIU_DRY_RUN        =1 等价于 --dry-run
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

from ashare_config import match_ashare

LATEST_PATH = os.environ.get("RISK_LATEST_PATH", "risk_events/latest.json")
POSTED_PATH = os.environ.get("XUEQIU_POSTED_PATH", "risk_events/xueqiu_posted.json")

API_UPDATE = "https://xueqiu.com/statuses/update.json"
API_TIMELINE = "https://xueqiu.com/v4/statuses/user_timeline.json"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

MAX_TEXT_CHARS = 900
DEFAULT_LIMIT = 2
DEFAULT_SINCE_DAYS = 3
POST_INTERVAL_SEC = 3


# ---------------------------------------------------------------- 读写工具

def load_posted(path=POSTED_PATH) -> dict:
    """已发布记录：{"items": {post_id: {...}}}。文件损坏时返回空表而不是崩。"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("items"), dict):
            return data
    except FileNotFoundError:
        pass
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[warn] 读取 {path} 失败，按空表处理：{exc}")
    return {"items": {}}


def save_posted(data: dict, path=POSTED_PATH) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_events(path=LATEST_PATH) -> list:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data.get("events") or []
    return data or []


# ---------------------------------------------------------------- 筛选

def _parse_dt(value: str):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def select_candidates(events: list, posted: dict, since_days: int, limit: int,
                      only: str = None) -> list:
    """按发布时间倒序挑出待发事件。"""
    done = posted.get("items", {})
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)

    picked = []
    for e in events:
        pid = e.get("post_id")
        if not pid or pid in done:
            continue
        if only and pid != only:
            continue
        dt = _parse_dt(e.get("published_at") or "")
        if not dt:
            continue
        if dt < cutoff:
            continue
        if not match_ashare(e)["related"]:
            continue
        picked.append((dt, e))

    picked.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in picked[: max(0, limit)]]


# ---------------------------------------------------------------- 文本生成

_SYSTEM_PROMPT = """你是半导体产业资讯编辑，正在给雪球写一条纯信息摘要。

严格规则：
1. 只写原文中明确出现的事实。不添加判断、不推测影响、不预测股价、不给任何买卖建议。
2. 中文，220-320 字，2-3 个短段落，每段 1-2 句。
3. 第一行用一句话概括事件（不超过 30 字），用【】括起来。
4. 保留关键数字、时间、公司名、产品型号；专有名词与原文逐字一致，不臆造译名。
5. 不使用「笔者认为」「本文」「综上所述」这类自称或套话，不加标题之外的修饰。
6. 如果原文是一天的多条新闻合集（标题用「；」「！」串联多件事），只写与 A 股上市公司、
   中国半导体产业相关的那一条，其它条目不写。
7. 只输出正文，不要 JSON、不要代码块、不要附注。"""


def _trim_title(title: str, limit: int = 40) -> str:
    """雪球信息流里标题过长会被折叠，超过 limit 截断并加省略号。"""
    title = re.sub(r"\s+", " ", title or "").strip()
    return title if len(title) <= limit else title[: limit - 1] + "…"


_JUNK_PATTERNS = [
    r"作者[:：]\s*\S+",
    r"来源[:：]\s*\S+",
    r"责任编辑[:：]\s*\S+",
    r"编辑[:：]\s*\S+",
    r"相关舆情",
    r"AI\s*解读",
    r"生成海报",
    r"评论区?",
    r"收藏",
    r"点赞",
    r"分享到",
    r"#\s*[^#\s]{1,20}\s*#",
    r"https?://\S+",
]
_JUNK_RE = re.compile("|".join(_JUNK_PATTERNS))


def _clean_excerpt(content: str, title: str, focus: list = None,
                   limit: int = 200) -> str:
    """从抓到的正文里取一段能用的摘要。

    laoyaoba、icsmart 这类站点正文前后夹着导航和互动按钮（作者、点赞、AI解读…），
    直接截断会把它们带进帖子。这里按句子过滤，只留有实质内容的句子。
    focus 里的公司名命中时优先取那几句——合集类文章里我们要的是 A 股那条，
    而不是排在最前面的其它新闻。
    """
    text = re.sub(r"\s+", " ", content or "").strip()
    if not text:
        return ""

    # 正文常常以标题重复开头，从标题之后开始取
    if title and title in text[:200]:
        text = text.split(title, 1)[1].strip()

    focus = [f for f in (focus or []) if f]
    sentences = []
    for s in re.split(r"(?<=[。！？；])", text):
        s = s.strip(" ，,。；;")
        if len(s) < 15 or _JUNK_RE.search(s):
            continue
        sentences.append(s)

    if focus:
        # 命中公司名的句子优先，其次是紧跟其后的补充句
        head = [i for i, s in enumerate(sentences) if any(f in s for f in focus)]
        if head:
            start = head[0]
            sentences = sentences[start:start + 3]

    picked, total = [], 0
    for s in sentences:
        picked.append(s)
        total += len(s)
        if total >= limit:
            break
    return "。".join(picked)[:limit] + ("。" if picked else "")


def _fallback_text(event: dict, content: str, companies: list = None) -> str:
    """模型不可用时的兜底：标题 + 正文里挑出来的第一段。"""
    full_title = event.get("title_cn") or event.get("title") or ""
    title = _trim_title(full_title)
    excerpt = _clean_excerpt(content, full_title, companies)
    if not excerpt:
        return f"【{title}】"
    return f"【{title}】\n\n{excerpt}"


def build_body(event: dict, content: str, companies: list = None) -> str:
    """调模型写摘要；失败则用兜底文本，保证流程不中断。"""
    full_title = event.get("title_cn") or event.get("title") or ""
    if not content:
        return _fallback_text(event, "", companies)

    hint = "、".join(companies or []) or "未标注"
    user = (
        f"标题：{full_title}\n"
        f"发布时间：{(event.get('published_at') or '')[:10]}\n"
        f"命中的 A 股公司：{hint}\n\n"
        f"原文：\n{content[:6000]}"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    try:
        import jiclaw_core

        resp, provider, model = jiclaw_core._chat_with_failover(messages)
        text = (resp.choices[0].message.content or "").strip()
        text = re.sub(r"^```[a-z]*\n?|```$", "", text).strip()
        if len(text) >= 60:
            print(f"  摘要生成：{provider}:{model}（{len(text)} 字）")
            return text
        print(f"  [warn] 模型输出过短（{len(text)} 字），改用兜底文本")
    except Exception as exc:  # noqa: BLE001 - 摘要失败不应阻断发布
        print(f"  [warn] 摘要生成失败，改用兜底文本：{exc}")
    return _fallback_text(event, content, companies)


def compose(event: dict, body: str) -> str:
    url = event.get("url") or ""
    tail = []
    if url:
        tail.append(f"原文：{url}")
    tail.append("（信息整理，不构成投资建议）")
    text = f"{body.strip()}\n\n" + "\n".join(tail)
    if len(text) > MAX_TEXT_CHARS:
        # 优先砍正文，保留链接与免责声明
        keep = MAX_TEXT_CHARS - len("\n\n" + "\n".join(tail))
        text = body.strip()[: max(0, keep)] + "\n\n" + "\n".join(tail)
    return text


# ---------------------------------------------------------------- 雪球接口

def _headers(cookie: str) -> dict:
    return {
        "Cookie": cookie,
        "User-Agent": UA,
        "Referer": "https://xueqiu.com/",
        "Origin": "https://xueqiu.com",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
    }


def _cookie_value(cookie: str, key: str) -> str:
    m = re.search(rf"(?:^|;\s*){re.escape(key)}=([^;]*)", cookie or "")
    return m.group(1).strip() if m else ""


def probe(cookie: str) -> bool:
    """用 user_timeline 验证 cookie；能读到自己的动态就算有效。"""
    uid = _cookie_value(cookie, "u")
    if not uid:
        print("[probe] cookie 里没有 u= 字段，无法定位用户；仍可尝试发帖，但建议用完整 cookie")
        return False
    try:
        r = requests.get(
            API_TIMELINE,
            params={"user_id": uid, "count": 1, "page": 1},
            headers=_headers(cookie),
            timeout=20,
        )
        data = r.json()
    except Exception as exc:  # noqa: BLE001
        print(f"[probe] 请求失败：{exc}")
        return False
    if r.status_code == 200 and "statuses" in data:
        total = data.get("total")
        print(f"[probe] cookie 有效，user_id={uid}，历史动态 {total} 条")
        return True
    print(f"[probe] cookie 无效或已过期：HTTP {r.status_code} {str(data)[:200]}")
    return False


def post(cookie: str, text: str, session_token: str = "") -> dict:
    payload = {"status": text}
    if session_token:
        payload["session_token"] = session_token
    r = requests.post(API_UPDATE, data=payload, headers=_headers(cookie), timeout=30)
    try:
        data = r.json()
    except ValueError:
        data = {"_raw": r.text[:300]}
    if r.status_code == 200 and data.get("id"):
        return {"ok": True, "id": data["id"], "created_at": data.get("created_at")}
    desc = data.get("error_description") or data.get("error") or ""
    return {"ok": False, "status": r.status_code, "error": str(desc)[:300], "raw": data}


# ---------------------------------------------------------------- 主流程

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="同步 A 股相关事件到雪球")
    ap.add_argument("--dry-run", action="store_true", help="只生成并打印，不发布")
    ap.add_argument("--probe", action="store_true", help="只验证 cookie")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="本次最多发几条")
    ap.add_argument("--since-days", type=int, default=DEFAULT_SINCE_DAYS,
                    help="只看最近 N 天发布的事件")
    ap.add_argument("--only", default=None, help="只处理指定 post_id")
    args = ap.parse_args(argv)

    dry = args.dry_run or os.environ.get("XUEQIU_DRY_RUN") == "1"
    cookie = (os.environ.get("XUEQIU_COOKIE") or "").strip()
    session_token = (os.environ.get("XUEQIU_SESSION_TOKEN") or "").strip()

    if args.probe:
        if not cookie:
            print("[probe] 未配置 XUEQIU_COOKIE")
            return 1
        return 0 if probe(cookie) else 1

    # dry-run 不需要 cookie，方便先看生成的文本
    if not dry and not cookie:
        print("未配置 XUEQIU_COOKIE，跳过雪球同步")
        return 0

    try:
        events = load_events()
    except FileNotFoundError:
        print(f"找不到 {LATEST_PATH}，跳过")
        return 0

    posted = load_posted()
    candidates = select_candidates(events, posted, args.since_days, args.limit, args.only)
    print(f"候选事件 {len(candidates)} 条（已发 {len(posted.get('items', {}))} 条，限 {args.limit} 条）")

    if not candidates:
        return 0

    import jiclaw_core

    sent = 0
    for idx, event in enumerate(candidates):
        pid = event.get("post_id")
        title = event.get("title_cn") or event.get("title") or ""
        print(f"\n--- [{idx + 1}/{len(candidates)}] {pid} {title[:60]}")

        content = ""
        try:
            content = jiclaw_core.fetch_article_content(event.get("url") or "") or ""
        except Exception as exc:  # noqa: BLE001 - 抓正文失败不该阻断
            print(f"  [warn] 抓正文失败：{exc}")

        info = match_ashare(event)
        body = build_body(event, content, info["companies"])
        text = compose(event, body)

        if dry:
            print(f"  [dry-run] 拟发布 {len(text)} 字：\n{'-' * 50}\n{text}\n{'-' * 50}")
            continue

        result = post(cookie, text, session_token)
        if not result.get("ok"):
            print(f"  [fail] 发布失败：{result.get('status')} {result.get('error')}")
            # cookie 失效时后面几条也必然失败，直接退出
            if "登录" in (result.get("error") or "") or result.get("status") in (401, 403):
                break
            continue

        print(f"  [ok] 已发布 status_id={result['id']}")
        posted.setdefault("items", {})[pid] = {
            "title": title,
            "url": event.get("url"),
            "published_at": event.get("published_at"),
            "xueqiu_status_id": result["id"],
            "posted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "chars": len(text),
        }
        save_posted(posted)
        sent += 1
        if idx < len(candidates) - 1:
            time.sleep(POST_INTERVAL_SEC)

    print(f"\n完成：发布 {sent} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
