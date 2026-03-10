"""
运行爬虫 - 爬取苏州市政府政策文件
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from modules.crawler import crawl_policy_site

if __name__ == "__main__":
    stats = crawl_policy_site(
        base_url=config.CRAWL_BASE_URL,
        list_url=config.CRAWL_POLICY_URL,
        db_path=config.SQLITE_DB_PATH,
        crawled_dir=config.CRAWLED_DIR,
        max_pages=50,
        delay=config.CRAWL_DELAY,
        incremental=True,
        use_mock=config.USE_MOCK_POLICY_DATA,
    )
    print(f"爬取完成: 新增 {stats['crawled']}, 跳过 {stats['skipped']}, 失败 {stats['failed']}")
    if stats["errors"]:
        print("错误:", stats["errors"][:5])
