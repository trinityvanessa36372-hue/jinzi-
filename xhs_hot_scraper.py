#!/usr/bin/env python3
"""自动抓取小红书热点内容（关键词热词 + 热门笔记）。

说明：
- 基于 Playwright 打开公开页面并提取可见内容，不依赖私有 API。
- 结果输出为 JSON，便于后续接入定时任务或数据管道。
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urljoin, urlparse


BASE_URL = "https://www.xiaohongshu.com"


@dataclass
class HotKeyword:
    keyword: str
    source_url: str


@dataclass
class HotNote:
    title: str
    url: str
    author: str | None = None
    like_text: str | None = None


@dataclass
class ScrapeResult:
    keyword: str
    generated_at: str
    hot_keywords: list[HotKeyword]
    hot_notes: list[HotNote]


def normalize_keyword(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip()


def to_abs_url(url: str) -> str:
    if url.startswith("http"):
        return url
    return urljoin(BASE_URL, url)


def dedupe_notes(notes: list[HotNote]) -> list[HotNote]:
    seen: set[str] = set()
    final: list[HotNote] = []
    for note in notes:
        key = note.url
        if key in seen:
            continue
        seen.add(key)
        final.append(note)
    return final


def extract_hot_keywords_from_links(urls: list[str]) -> list[HotKeyword]:
    results: list[HotKeyword] = []
    seen: set[str] = set()

    for raw_url in urls:
        parsed = urlparse(raw_url)
        query = parse_qs(parsed.query)
        keywords = query.get("keyword", [])
        if not keywords:
            continue

        keyword = normalize_keyword(unquote(keywords[0]))
        if not keyword or keyword in seen:
            continue

        seen.add(keyword)
        results.append(HotKeyword(keyword=keyword, source_url=to_abs_url(raw_url)))

    return results


def scrape_xhs_hot(keyword: str, limit: int, timeout_ms: int, headless: bool) -> ScrapeResult:
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "缺少依赖 playwright。请先执行: pip install -r requirements.txt && python -m playwright install chromium"
        ) from exc

    search_url = f"{BASE_URL}/search_result?keyword={keyword}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
            viewport={"width": 1440, "height": 960},
        )
        page = context.new_page()

        try:
            page.goto(search_url, timeout=timeout_ms, wait_until="domcontentloaded")
            page.wait_for_timeout(2800)
        except PlaywrightTimeoutError:
            # 页面慢时继续尝试用已加载 DOM 提取。
            pass

        # 1) 抓取热词链接（通常来自推荐/相关搜索区域）。
        keyword_links = page.eval_on_selector_all(
            'a[href*="search_result?keyword="]',
            "elements => elements.map(el => el.getAttribute('href')).filter(Boolean)",
        )
        hot_keywords = extract_hot_keywords_from_links(keyword_links)[:limit]

        # 2) 抓取热门笔记卡片（尽量宽松，适应前端结构变化）。
        note_entries: list[dict[str, Any]] = page.evaluate(
            """
            () => {
              const anchors = Array.from(document.querySelectorAll('a[href*="/explore/"]'));
              const output = [];
              for (const a of anchors) {
                const href = a.getAttribute('href') || '';
                const card = a.closest('section, article, div') || a;
                const text = (a.textContent || card.textContent || '').replace(/\s+/g, ' ').trim();

                // 粗略提取作者/点赞信息
                const metaNodes = Array.from(card.querySelectorAll('span, p, div'))
                  .map(n => (n.textContent || '').replace(/\s+/g, ' ').trim())
                  .filter(Boolean)
                  .slice(0, 20);

                const likeText = metaNodes.find(t => /赞|点赞|like|w|k/i.test(t)) || null;

                output.push({
                  href,
                  text,
                  likeText,
                });
              }
              return output;
            }
            """
        )

        browser.close()

    notes: list[HotNote] = []
    for item in note_entries:
        href = item.get("href")
        title = normalize_keyword(item.get("text", ""))
        if not href or not title:
            continue
        notes.append(
            HotNote(
                title=title[:120],
                url=to_abs_url(href),
                like_text=item.get("likeText"),
            )
        )

    notes = dedupe_notes(notes)[:limit]

    return ScrapeResult(
        keyword=keyword,
        generated_at=datetime.now(timezone.utc).isoformat(),
        hot_keywords=hot_keywords,
        hot_notes=notes,
    )


def dump_result(result: ScrapeResult, out_path: Path | None) -> None:
    data = {
        "keyword": result.keyword,
        "generated_at": result.generated_at,
        "hot_keywords": [asdict(i) for i in result.hot_keywords],
        "hot_notes": [asdict(i) for i in result.hot_notes],
    }

    text = json.dumps(data, ensure_ascii=False, indent=2)

    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
        print(f"已写入: {out_path}")
    else:
        print(text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="自动抓取小红书热点内容")
    parser.add_argument("--keyword", default="热点", help="搜索关键词，默认：热点")
    parser.add_argument("--limit", type=int, default=20, help="返回热词/笔记条数上限")
    parser.add_argument("--timeout-ms", type=int, default=30000, help="页面加载超时时间（毫秒）")
    parser.add_argument("--headed", action="store_true", help="可视化浏览器模式（默认无头）")
    parser.add_argument("--out", type=Path, help="输出 JSON 文件路径，例如 data/xhs_hot.json")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    result = scrape_xhs_hot(
        keyword=args.keyword,
        limit=max(1, args.limit),
        timeout_ms=max(3000, args.timeout_ms),
        headless=not args.headed,
    )
    dump_result(result, args.out)


if __name__ == "__main__":
    main()
