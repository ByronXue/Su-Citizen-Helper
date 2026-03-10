"""
配置管理模块 - 统一管理项目参数
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent

# 数据目录
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# 爬取内容存储
CRAWLED_DIR = DATA_DIR / "crawled"
CRAWLED_DIR.mkdir(exist_ok=True)

# SQLite 数据库
SQLITE_DB_PATH = os.getenv("SQLITE_DB_PATH", str(DATA_DIR / "citizen_helper.db"))

# Chroma 向量数据库
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", str(DATA_DIR / "chroma_db"))

# 阿里云 DashScope（通义千问）
# API Key 环境变量推荐：DASHSCOPE_API_KEY
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen3-max")

# 智谱 AI (支持 ZHIPU_API_KEY 或 ZHIPUAI_API_KEY)
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY", "") or os.getenv("ZHIPUAI_API_KEY", "")

# 爬虫配置
CRAWL_BASE_URL = os.getenv("CRAWL_BASE_URL", "https://www.suzhou.gov.cn")
CRAWL_POLICY_URL = os.getenv("CRAWL_POLICY_URL", "https://www.suzhou.gov.cn/szgovinf/front/xxgk/list.html")
CRAWL_DELAY = 1  # 请求间隔秒数，避免过于频繁
USE_MOCK_POLICY_DATA = bool(int(os.getenv("USE_MOCK_POLICY_DATA", "0")))  # 默认不使用模拟政策数据

# RAG 配置
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "50"))
TOP_K_RETRIEVAL = int(os.getenv("TOP_K_RETRIEVAL", "5"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
