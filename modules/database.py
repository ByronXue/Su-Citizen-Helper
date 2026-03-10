"""
数据库模块 - SQLite 操作与初始化
"""
import sqlite3
from pathlib import Path
from typing import Optional

# 默认数据库路径
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "citizen_helper.db"


def get_connection(db_path: Optional[str] = None):
    """获取数据库连接"""
    path = db_path or str(DEFAULT_DB_PATH)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def init_db(db_path: Optional[str] = None):
    """
    初始化数据库表结构
    - policies: 政策元数据
    - stats: 统计指标
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # 政策元数据表 (用于爬虫存储和索引)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS policies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            publish_date TEXT,
            department TEXT,
            url TEXT UNIQUE,
            file_path TEXT,
            content_hash TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(url)
        )
    """)

    # 爬取 URL 索引，支持增量更新
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_policies_url ON policies(url)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_policies_content_hash ON policies(content_hash)
    """)

    # 统计指标表 (用于 Text-to-SQL 演示)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            indicator TEXT NOT NULL,
            value REAL NOT NULL,
            unit TEXT,
            year INTEGER,
            region TEXT,
            remark TEXT
        )
    """)

    # 数字经济政策统计表 (示例)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS policy_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT,
            year INTEGER,
            count INTEGER,
            region TEXT DEFAULT '苏州市'
        )
    """)

    conn.commit()
    conn.close()


def insert_policy(cursor, title: str, publish_date: str, department: str, url: str,
                  file_path: str, content_hash: str) -> int:
    """插入或更新政策记录"""
    cursor.execute("""
        INSERT OR REPLACE INTO policies (title, publish_date, department, url, file_path, content_hash)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (title, publish_date, department, url, file_path, content_hash))
    return cursor.lastrowid


def get_existing_urls(conn) -> set:
    """获取已爬取的 URL 集合，用于增量更新"""
    cursor = conn.cursor()
    cursor.execute("SELECT url FROM policies")
    return {row[0] for row in cursor.fetchall() if row[0]}


def get_policy_by_url(conn, url: str) -> Optional[tuple]:
    """根据 URL 获取政策记录"""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM policies WHERE url = ?", (url,))
    return cursor.fetchone()
