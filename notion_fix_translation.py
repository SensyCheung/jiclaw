#!/usr/bin/env python3
"""notion_fix_translation.py - 修正 Notion 数据库里已写入的翻译/事实错误。

背景：LLM 现场翻译时偶发两类错误：
  1) 望文生义：专有名词按字面意译，如 Moonshot AI（月之暗面）被译成「嫦娥」；
  2) 串台：同批次多条一起处理时，title_cn 被写成了相邻文章的标题；
  3) 摘要错字：如把出口管制物项「金属镓」写成「金属钽」。
错误既在本地 risk_events 又在 Notion 里。本脚本按 POSTID 精确定位页面，
FIXES 按整字段覆盖、TEXT_REPLACEMENTS 按子串替换，只动映射表列出的字段，
绝不全量重写。

用法（需要 NOTION_API_KEY / NOTION_DATABASE_ID 环境变量）：
    python notion_fix_translation.py --mode probe     # 只读：打印目标页面当前值
    python notion_fix_translation.py --mode dry-run   # 打印将要修改的字段，不写
    python notion_fix_translation.py --mode apply     # 真正 PATCH 更新

线上通过 workflow_dispatch 的 notion_fix_translation 输入触发，密钥由 Actions Secrets 注入。
"""

import argparse
import json
import os
import sys
import time

import requests

NOTION_VERSION = "2022-06-28"
BASE = "https://api.notion.com"

# 修正映射：POSTID -> {属性名: 正确值}。只列需要改的字段。
# 值来自原文核对（title_cn 应与英文原文逐条对应，中文原文则与 title 一致）。
FIXES = {
    "0c778e9625": {
        "Title_cn": "中国月之暗面(Moonshot AI)取消在印尼获取英伟达芯片的 1.5 亿美元交易",
    },
    "cadd764f85": {
        "Title_cn": "【头条】沁恒微向深交所递交招股书 二度冲击A股IPO",
    },
    "a058876b86": {
        "Title_cn": "【破产】总投资规划50亿元，浙江旺荣半导体进入破产重整",
    },
    "8fd9f9c3e5": {
        "Title_cn": "【头条】投资五亿,合肥半导体项目破产审查！钱大宏:携手芯原打通从“芯”到“医”最后一公里；688498,签逾17亿芯片大单",
    },
    "2bb38d8276": {
        "Title_cn": "【头条】黄仁勋复职联署破13万人，马斯克、张一鸣在列！",
    },
    # MiniMax M4 技术报告：摘要把 T-Head 的 Zhenwu（真武，AI 加速卡）译成了
    # 「玄铁」（RISC-V CPU IP），同属阿里平头哥但完全不同的产品线；
    # 顺带把「华为 950DT」补全为「华为昇腾 950DT」。
    # POSTID = sha1("https://www.minimax.io/blog/m4")[:10]
    "51d9ddcebf": {
        "Description": (
            "<p>➀ MiniMax 发布 M4，原生多模态 MoE 架构，总参数 2.74 万亿、"
            "每 token 激活 660 亿，支持 100 万 token 上下文；</p>"
            "<p>➁ 自研 MSA2 稀疏注意力与 MFlashKV 系统，把 KV 缓存卸载到 SSD，"
            "大幅降低对 HBM 容量的依赖；</p>"
            "<p>➂ 首次用国产算力卡跑旗舰模型推理：在华为昇腾 950DT 上单芯片解码吞吐达 "
            "1589 tps、单用户 100 tps，并完成阿里平头哥真武 M890 超节点的同类优化；</p>"
            "<p>➃ 昇腾 950DT 的 HBM 容量与带宽约为 GB300 的一半、FP4 峰值算力约 13%，"
            "M4 靠架构与算子协同在吞吐上追平 GB300 同级模型；</p>"
            "<p>➄ 强化学习投入约占预训练算力的 20%，后续版本计划提升到 50%。</p>"
        ),
    },
    # 芯智讯（icsmart.cn）两篇长电科技江阴厂区火情稿：抓取时站点 WAF 让正文
    # 请求 403，模型只拿到标题，生成了「正在评估对产能影响」这类空话摘要。
    # 正文抓取已改走 Playwright（fetch_icsmart_content），这里按原文补齐摘要。
    # POSTID = sha1("https://www.icsmart.cn/145687/")[:10] / (…/145693/)[:10]
    "81a33fa074": {
        "Description": (
            "<p>➀ 12月24日晚网络流传视频显示，长电科技（600584.SH）位于江苏江阴的厂区疑似起火，"
            "外墙带 JCET 标识的建筑顶部出现大量明火与浓烟；</p>"
            "<p>➁ 19:55 起有江苏网友在东方财富长电科技股吧发帖「着火了」，"
            "并称江阴长山一带火灾、东盛路已交通管制、消防已赶赴现场，官方当时未证实；</p>"
            "<p>➂ 另有网友称失火的是长电老厂一小车间、设备接近折旧完、损失不大（均未经证实）；</p>"
            "<p>➃ 长电在江阴高新区东盛路、长山大道附近有星科金朋半导体（江阴）、长电微电子（江阴）、"
            "江阴长电先进封装等多个厂区，起火原因、人员与产能影响待官方通报。</p>"
        ),
    },
    "92bb4e0a4e": {
        "Description": (
            "<p>➀ 12月25日凌晨长电科技发布通报：12月24日18时50分许，"
            "位于江阴的长电先进封装有限公司一厂房屋顶发生火情；</p>"
            "<p>➁ 公司启动突发事件应急预案并配合消防灭火救援，火情已及时扑灭，未造成人员伤亡；</p>"
            "<p>➂ 事发时该厂区正按计划开展例行停电检修及施工，初步排查过火范围主要在厂房屋顶，"
            "未直接波及主要生产区域；</p>"
            "<p>➃ 起火原因仍在调查，公司正协同相关单位开展后续评估与处置，并将及时通报进展。</p>"
        ),
    },
}

# 局部错字替换：POSTID -> {属性名: [(旧串, 新串), ...]}
# 与 FIXES 的区别：不必知道整段原文，只替换指定子串，不动其他措辞。
TEXT_REPLACEMENTS = {
    # 2026-12-23 商务部处罚信越（长汀）等两家在华日企违规出口金属镓：
    # LLM 在 ➀➁➂ 摘要里把「金属镓」误写成「金属钽」。
    "b1dce8817a": {
        "Description": [("金属钽", "金属镓")],
    },
}


def headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def rich_text_value(text):
    """Notion rich_text 属性格式。长文本按 2000 字切块。"""
    chunks = [text[i:i + 1900] for i in range(0, len(text), 1900)] or [""]
    return {"rich_text": [{"text": {"content": c}} for c in chunks]}


def get_text(prop):
    """取 rich_text / title 属性的纯文本。"""
    if not isinstance(prop, dict):
        return ""
    arr = prop.get("rich_text") or prop.get("title") or []
    return "".join(
        c.get("plain_text") or c.get("text", {}).get("content", "")
        for c in arr if isinstance(c, dict)
    )


def find_page(token, db_id, post_id):
    """按 POSTID 精确查询页面，返回 (page_id, props) 或 (None, None)。"""
    payload = {
        "filter": {"property": "POSTID", "rich_text": {"equals": post_id}},
        "page_size": 10,
    }
    resp = requests.post(
        f"{BASE}/v1/databases/{db_id}/query",
        headers=headers(token),
        data=json.dumps(payload),
        timeout=20,
    )
    if resp.status_code >= 300:
        print(f"  [query] HTTP {resp.status_code}: {resp.text[:300]}")
        return None, None
    results = resp.json().get("results", [])
    if not results:
        return None, None
    if len(results) > 1:
        print(f"  [warn] POSTID {post_id} 命中 {len(results)} 个页面，全部处理")
    return results, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("probe", "dry-run", "apply"), default="probe")
    args = ap.parse_args()

    token = os.environ.get("NOTION_API_KEY", "")
    db_id = os.environ.get("NOTION_DATABASE_ID", "")
    if not token or not db_id:
        print("缺少 NOTION_API_KEY / NOTION_DATABASE_ID，退出")
        return 1
    print(f"模式: {args.mode} | 密钥状态: 已注入（值不打印） | "
          f"整字段修正: {len(FIXES)} | 子串替换: {len(TEXT_REPLACEMENTS)}")

    # 合并两类修正目标，避免对同一 POSTID 重复查询 Notion
    all_targets = {}
    for post_id, fields in FIXES.items():
        all_targets.setdefault(post_id, {}).update(
            (prop, ("full", val)) for prop, val in fields.items()
        )
    for post_id, fields in TEXT_REPLACEMENTS.items():
        all_targets.setdefault(post_id, {}).update(
            (prop, ("replace", pairs)) for prop, pairs in fields.items()
        )

    plan = []  # (page_id, post_id, prop_name, new_val)
    for post_id, fields in all_targets.items():
        pages, _ = find_page(token, db_id, post_id)
        if not pages:
            print(f"[miss] POSTID {post_id} 未在 Notion 找到，跳过")
            continue
        for page in pages:
            props = page.get("properties") or {}
            for prop_name, (kind, spec) in fields.items():
                old = get_text(props.get(prop_name))
                if kind == "full":
                    new_val = spec
                else:
                    new_val = old
                    for src, dst in spec:
                        if src not in new_val:
                            print(f"[warn] {post_id} | {prop_name} 未找到待替换串「{src}」")
                        new_val = new_val.replace(src, dst)
                flag = "CHANGE" if old != new_val else "SAME  "
                print(f"[{flag}] {post_id} | {prop_name}")
                print(f"       旧: {old}")
                print(f"       新: {new_val}")
                if old != new_val:
                    plan.append((page["id"], post_id, prop_name, new_val))

    if args.mode == "probe":
        print(f"\nprobe 完成：需修改 {len(plan)} 处（未写入）")
        return 0

    print(f"\n{args.mode}：共 {len(plan)} 处待修改")
    if args.mode == "dry-run":
        return 0

    changed = failed = 0
    for page_id, post_id, prop_name, new_val in plan:
        resp = requests.patch(
            f"{BASE}/v1/pages/{page_id}",
            headers=headers(token),
            data=json.dumps({"properties": {prop_name: rich_text_value(new_val)}}),
            timeout=20,
        )
        if resp.status_code >= 300:
            failed += 1
            print(f"  更新失败 {post_id}/{prop_name}: HTTP {resp.status_code} {resp.text[:200]}")
        else:
            changed += 1
            print(f"  已更新 {post_id}/{prop_name}")
        time.sleep(0.35)  # Notion 限流约 3 req/s
    print(f"\napply 完成：更新 {changed} 处，失败 {failed} 处")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
