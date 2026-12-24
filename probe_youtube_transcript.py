#!/usr/bin/env python3
"""probe_youtube_transcript.py - 探测 YouTube 视频是否有可取的字幕轨（只读）。

用法：
    python probe_youtube_transcript.py "https://www.youtube.com/shorts/<id>"
    python probe_youtube_transcript.py <11位 video_id>

两级尝试：
  1) youtube-transcript-api：直接读人工/自动字幕轨，无需下载视频；
  2) yt-dlp --write-auto-subs：回退抓 VTT 字幕文件。
两路都失败时如实输出原因（如「视频无字幕轨」「YouTube 要求登录验证」），
不编造文字稿。线上通过 workflow_dispatch 的 probe_youtube 输入触发。
"""

import os
import re
import subprocess
import sys
import tempfile


def video_id_from(raw: str) -> str:
    s = (raw or "").strip()
    m = re.search(r"(?:shorts/|watch\?v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    return ""


def try_transcript_api(vid: str) -> str:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError as e:
        return f"youtube-transcript-api 未安装: {e}"

    try:
        # 1.x API
        api = YouTubeTranscriptApi()
        tracks = api.list(vid)
        candidates = []
        for t in tracks:
            lang = getattr(t, "language_code", "") or ""
            generated = bool(getattr(t, "is_generated", False))
            rank = (
                0 if lang.startswith("zh") and not generated else
                1 if lang.startswith("zh") else
                2 if not generated else 3
            )
            candidates.append((rank, lang, generated, t))
        candidates.sort(key=lambda x: x[0])
        if not candidates:
            return "NO_TRACK: 该视频没有任何字幕轨（人工或自动都没有）"
        _, lang, generated, track = candidates[0]
        fetched = track.fetch()
        lines = []
        for seg in fetched:
            text = seg.text if hasattr(seg, "text") else str(seg)
            lines.append(text.replace("\n", " ").strip())
        return (
            f"OK via youtube-transcript-api | lang={lang} | auto={generated} | "
            f"segments={len(lines)}\n"
            + " ".join(lines)
        )
    except AttributeError:
        # 0.6.x API
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            api = YouTubeTranscriptApi()
            for langs in (["zh-Hant", "zh-Hans", "zh", "en"], None):
                try:
                    segs = api.get_transcript(vid, languages=langs) if langs else api.get_transcript(vid)
                    return (
                        f"OK via youtube-transcript-api(0.6) | segments={len(segs)}\n"
                        + " ".join(s["text"].replace("\n", " ").strip() for s in segs)
                    )
                except Exception:
                    continue
            return "FAIL: youtube-transcript-api(0.6) 无可用字幕轨"
        except Exception as e:
            return f"FAIL youtube-transcript-api(0.6): {type(e).__name__}: {str(e)[:300]}"
    except Exception as e:
        return f"FAIL youtube-transcript-api: {type(e).__name__}: {str(e)[:300]}"


def try_ytdlp(vid: str, cookies_file: str = "") -> str:
    if not subprocess.run(["which", "yt-dlp"], capture_output=True).returncode == 0:
        return "yt-dlp 不可用"
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "%(id)s.%(ext)s")
        cmd = [
            "yt-dlp", "--skip-download", "--no-warnings",
            "--write-subs", "--write-auto-subs",
            "--sub-langs", "zh-Hant,zh-Hans,zh,en.*",
            "--sub-format", "vtt",
        ]
        if cookies_file:
            cmd += ["--cookies", cookies_file]
        cmd += ["-o", out, f"https://www.youtube.com/watch?v={vid}"]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        files = [f for f in os.listdir(tmp) if f.endswith(".vtt")]
        if not files:
            return f"FAIL yt-dlp: 无字幕文件 | {p.stderr.strip()[-300:]}"
        raw = open(os.path.join(tmp, files[0]), encoding="utf-8", errors="replace").read()
        lines = []
        for line in raw.splitlines():
            s = line.strip()
            if not s or s.startswith(("WEBVTT", "NOTE", "Kind:", "Language:", "X-TIMESTAMP-MAP")):
                continue
            if re.fullmatch(r"\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}.*", s):
                continue
            s = re.sub(r"<[^>]+>", "", s)
            if s and (not lines or s != lines[-1]):
                lines.append(s)
        return f"OK via yt-dlp | file={files[0]} | lines={len(lines)}\n" + " ".join(lines)


def main():
    raw = sys.argv[1] if len(sys.argv) > 1 else ""
    vid = video_id_from(raw)
    if not vid:
        print("用法：probe_youtube_transcript.py <YouTube URL 或 11 位 video_id>")
        return 2
    print(f"video_id={vid} | url=https://www.youtube.com/watch?v={vid}")

    # YouTube 自 2025 年起对数据中心 IP 的匿名字幕请求普遍要求登录态（PO token / cookies）。
    # 若配置了 YOUTUBE_COOKIES（Netscape cookies.txt 内容）或 YOUTUBE_COOKIES_FILE，
    # 落盘后传给 yt-dlp；否则如实报告拦截，不编造文字稿。
    cookies_file = ""
    raw_cookies = os.environ.get("YOUTUBE_COOKIES", "").strip()
    configured_file = os.environ.get("YOUTUBE_COOKIES_FILE", "").strip()
    tmpdir = None
    if raw_cookies:
        tmpdir = tempfile.TemporaryDirectory()
        cookies_file = os.path.join(tmpdir.name, "youtube_cookies.txt")
        with open(cookies_file, "w", encoding="utf-8") as f:
            f.write(raw_cookies)
        print("cookies: 已由 YOUTUBE_COOKIES 注入")
    elif configured_file and os.path.isfile(configured_file):
        cookies_file = configured_file
        print(f"cookies: 使用 {configured_file}")
    else:
        print("cookies: 未提供（匿名模式）")

    r1 = try_transcript_api(vid)
    print("\n[1] youtube-transcript-api:\n" + r1)
    if not r1.startswith("OK"):
        r2 = try_ytdlp(vid, cookies_file=cookies_file)
        print("\n[2] yt-dlp:\n" + r2)
    if tmpdir:
        tmpdir.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
