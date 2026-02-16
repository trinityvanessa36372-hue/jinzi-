# 小红书热点抓取脚本

这是一个基于 **Playwright** 的脚本，用于自动抓取小红书页面中的：

- 热词（从 `search_result?keyword=` 链接中提取）
- 热门笔记（从 `/explore/` 卡片链接中提取）

> 说明：页面结构可能变化，脚本使用了“宽松选择器 + 去重”策略，适合做基础热点采集。

## 1. 安装

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
```

## 2. 使用

```bash
python xhs_hot_scraper.py --keyword 热点 --limit 20 --out data/xhs_hot.json
```

常用参数：

- `--keyword`：搜索关键词（默认 `热点`）
- `--limit`：热词和热门笔记各自的最大条数
- `--timeout-ms`：页面加载超时
- `--headed`：开启有界面浏览器
- `--out`：输出 JSON 文件路径（不传则输出到终端）

## 3. 输出示例

```json
{
  "keyword": "热点",
  "generated_at": "2026-02-16T10:00:00+00:00",
  "hot_keywords": [
    {
      "keyword": "明星同款",
      "source_url": "https://www.xiaohongshu.com/search_result?keyword=%E6%98%8E%E6%98%9F%E5%90%8C%E6%AC%BE"
    }
  ],
  "hot_notes": [
    {
      "title": "本周爆火穿搭，平价也能高级感",
      "url": "https://www.xiaohongshu.com/explore/xxxxxxxx",
      "author": null,
      "like_text": "1.2w赞"
    }
  ]
}
```

## 4. 合规建议

- 请遵守目标网站的服务条款、robots、以及相关法律法规。
- 建议控制抓取频率，避免高并发请求。
