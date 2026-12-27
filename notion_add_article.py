#!/usr/bin/env python3
"""notion_add_article.py - 手动补录「一手出处」条目进 Notion。

用途：抓取链路只收列表页里新出的条目，历史上的一手出处（例如听证会书面
证词、监管公告原文）不会自己冒出来。这里按人工核对过的固定字段写入，
字段口径与 jiclaw_core.create_notion_page 完全一致：
  * website 仍由 get_website_name(source_url) 推导（和爬虫条目同一个来源名，
    SemiVoice 的 /author/<来源名> 页才会归到同一个桶）；
  * POSTID 仍是 sha1(url)[:10]（SemiVoice 文章页 / 站内搜索的主键）；
  * tags 仍过 normalize_tags 词表校验，不会污染 multi_select 选项。

用法（需要 NOTION_API_KEY / NOTION_DATABASE_ID 环境变量）：
    python notion_add_article.py --preset house-ccp-hearing-duv --mode probe
    python notion_add_article.py --preset house-ccp-hearing-duv --mode apply

线上通过 workflow_dispatch 的 notion_add_article 输入触发，密钥由 Secrets 注入。
脚本幂等：同一 POSTID 已存在时直接跳过，不会写重复条目。
"""

import argparse
import hashlib
import os
import sys
import time

from jiclaw_core import create_notion_page, get_website_name, normalize_tags, notion_page_exists

LLM_LABEL = "manual-backfill"

# 补录条目清单：preset 名 -> 固定字段。
# 事实均逐条对照原文（听证页 / 证词 PDF / 听证实录 PDF）核实。
ARTICLES = {
    # 2026-11-20 众议院中国问题特别委员会听证会《Outproducing the CCP:
    # Restoring American Manufacturing》。基辛格（Pat Gelsinger，前英特尔 CEO，
    # 现 Playground Global 普通合伙人）书面证词与口头证词都要求终止对华 DUV
    # 光刻机销售 —— 12 月中文媒体（爱集微 / 芯智讯 / IT之家）那轮报道的最早源头。
    "house-ccp-hearing-duv": {
        "url": "https://chinaselectcommittee.house.gov/committee-activity/hearings/outproducing-the-ccp-restoring-american-manufacturing",
        "source_url": "https://chinaselectcommittee.house.gov/media/press-releases",
        "date": "2026-11-20",
        "title": (
            "Gelsinger to House Select Committee on China: 'We Must Move Swiftly "
            "to End DUV Machine Sales to China'"
        ),
        "title_cn": "前英特尔CEO基辛格众议院作证：美国应全面禁止对华出口 DUV 光刻设备",
        "summary_en": (
            "Testifying before the House Select Committee on China on Nov. 20, 2026, "
            "former Intel CEO Pat Gelsinger (now general partner at Playground Global) "
            "said the U.S. 'must move swiftly to end DUV machine sales to China,' keep "
            "CXMT chips out of the U.S. and allied markets, and constrain AI chip "
            "exports to China. His written testimony argues that EUV controls alone "
            "are 'proving insufficient' because DUV tools make memory and legacy chips."
        ),
        "summary_cn": "".join([
            "<p>➀ 美国众议院「中国问题特别委员会」2026 年 11 月 20 日举行"
            "《Outproducing the CCP: Restoring American Manufacturing》听证会，"
            "前英特尔 CEO 帕特·基辛格（Pat Gelsinger，现 Playground Global 普通合伙人）"
            "出席作证——这是「美国应全面禁止对华出口 DUV 光刻设备」表态的最早公开出处；</p>",
            "<p>➁ 口头证词：美国必须迅速终止对华 DUV 光刻机销售"
            "（“We must move swiftly to end DUV machine sales to China”），"
            "把长鑫存储（CXMT）挡在美国及盟友市场之外，并限制 AI 芯片对华出口；</p>",
            "<p>➂ 书面证词：美国对 EUV 的管制做得不错，但这不够，"
            "DUV 光刻机同样生产至关重要的存储芯片与传统（legacy）芯片，必须一并禁售；</p>",
            "<p>➃ 答问环节：应对 DUV 等成熟制程设备采取比 EUV 更强硬的管制，"
            "并配合关税，防止中国在成熟制程的市场份额继续被侵蚀；</p>",
            "<p>➄ 同场证人：First Solar CEO Mark Widmar、JetZero CEO Tom O'Leary、"
            "前美国进出口银行董事 Owen Herrnstadt；听证会于 210 Cannon 办公楼举行，"
            "书面证词与听证实录均已在 docs.house.gov 公开（EventID 119593）。</p>",
        ]),
        "tags": ["Semiconductor", "EUV", "memory", "AI chip"],
        "links": [
            (
                "书面证词 PDF（基辛格）",
                "https://docs.house.gov/meetings/ZS/ZS00/20261120/119593/"
                "HHRG-119-ZS00-Wstate-GelsingerP-20261120.pdf",
            ),
            (
                "听证实录 PDF（2026-11-20）",
                "https://docs.house.gov/meetings/ZS/ZS00/20261120/119593/"
                "HHRG-119-ZS00-Transcript-20261120.pdf",
            ),
        ],
    },
}


def post_id_for(url: str) -> str:
    """与 jiclaw_core._process_items 相同的 POSTID 规则。"""
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def build_ai_data(article: dict) -> dict:
    """组装 create_notion_page 需要的 ai_data（不调模型，内容人工核对）。"""
    summary_cn = article["summary_cn"]
    if article.get("links"):
        parts = " · ".join(
            f'<a href="{href}">{label}</a>' for label, href in article["links"]
        )
        summary_cn += f"<p>{parts}</p>"
    return {
        "title_cn": article["title_cn"],
        "summary_en": article["summary_en"],
        "summary_cn": summary_cn,
        "tags": normalize_tags(article.get("tags") or []),
        "category": "semiconductor",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", required=True, choices=sorted(ARTICLES))
    ap.add_argument("--mode", choices=("probe", "dry-run", "apply"), default="probe")
    args = ap.parse_args()

    token = os.environ.get("NOTION_API_KEY", "")
    db_id = os.environ.get("NOTION_DATABASE_ID", "")
    if not token or not db_id:
        print("缺少 NOTION_API_KEY / NOTION_DATABASE_ID，退出")
        return 1

    article = ARTICLES[args.preset]
    post_id = post_id_for(article["url"])
    website = get_website_name(article["source_url"])
    ai_data = build_ai_data(article)

    print(f"preset: {args.preset} | mode: {args.mode} | POSTID: {post_id}")
    print(f"website: {website}")
    print(f"title_cn: {ai_data['title_cn']}")
    print(f"tags: {ai_data['tags']}")
    print(f"date: {article['date']} | url: {article['url']}")

    exists = notion_page_exists(token, db_id, post_id)
    if exists:
        print(f"POSTID {post_id} 已在 Notion 中，跳过（幂等）")
        return 0

    if args.mode == "probe":
        print("probe：Notion 中不存在该 POSTID，可补录（未写入）")
        return 0
    print("Notion 中不存在该 POSTID，准备写入")

    if args.mode == "dry-run":
        print("dry-run：未写入")
        return 0

    item = {
        "title": article["title"],
        "link": article["url"],
        "published_date": article["date"],
    }
    create_notion_page(
        token,
        db_id,
        item,
        ai_data,
        post_id,
        LLM_LABEL,
        article["source_url"],
    )

    # Notion 搜索索引有秒级延迟：刚创建的页面马上按 POSTID 过滤可能查不到，
    # 轮询几次再判定，避免「写入成功却报失败」。
    for attempt in range(5):
        if notion_page_exists(token, db_id, post_id):
            print(f"apply 成功：POSTID {post_id} 已写入 Notion")
            return 0
        time.sleep(2)
    print(f"apply 结果待确认：POSTID {post_id} 已提交写入，但 10 秒内按 POSTID 仍未查到")
    return 1


if __name__ == "__main__":
    sys.exit(main())
