"""
初始化示例数据 - 政策文本与 SQLite 结构化数据
用于演示 RAG 和 Text-to-SQL 功能
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from faker import Faker
from modules.database import get_connection, init_db

fake = Faker("zh_CN")
BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
CRAWLED_DIR = DATA_DIR / "crawled"


def generate_policy_content(title: str, date: str) -> str:
    """生成模拟政策正文"""
    return f"""{title}

发布日期: {date}
来源: 苏州市人民政府

为贯彻落实国家相关政策精神，结合本市实际，现就有关事项通知如下：

一、总体要求
坚持高质量发展理念，聚焦重点领域，完善政策措施，营造良好发展环境。

二、主要任务
（一）加强政策宣传解读，提高政策知晓率；
（二）优化办事流程，提升服务效率；
（三）强化监督检查，确保政策落地见效。

三、保障措施
各部门要加强组织领导，明确责任分工，狠抓工作落实。本通知自发布之日起施行。
"""


def init_sample_policies(db_path: str, count: int = 30):
    """初始化示例政策数据"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CRAWLED_DIR.mkdir(parents=True, exist_ok=True)
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()

    categories = ["数字经济", "科技创新", "产业扶持", "人才引进", "营商环境", "绿色发展"]
    for i in range(count):
        cat = categories[i % len(categories)]
        title = f"苏州市{cat}发展{fake.word()}实施办法"
        date = fake.date_between(start_date="-2y", end_date="today").strftime("%Y-%m-%d")
        url = f"https://www.suzhou.gov.cn/szgovinf/front/xxgk/detail_{1000 + i}.html"
        content = generate_policy_content(title, date)
        file_path = CRAWLED_DIR / f"policy_{i + 1}.txt"
        file_path.write_text(content, encoding="utf-8")
        content_hash = __import__("hashlib").md5(content.encode()).hexdigest()
        cursor.execute("""
            INSERT OR IGNORE INTO policies (title, publish_date, department, url, file_path, content_hash)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (title, date, "苏州市人民政府", url, str(file_path), content_hash))
    conn.commit()
    conn.close()
    print(f"已生成 {count} 条示例政策")


def init_sample_stats(db_path: str):
    """初始化 stats 和 policy_stats 示例数据"""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # stats 表
    stats_data = [
        ("数字经济增加值", 4500, "亿元", 2023, "苏州市", ""),
        ("数字经济增加值", 5200, "亿元", 2024, "苏州市", ""),
        ("高新技术企业数", 12000, "家", 2023, "苏州市", ""),
        ("高新技术企业数", 13500, "家", 2024, "苏州市", ""),
        ("研发投入强度", 3.8, "%", 2023, "苏州市", ""),
        ("人才引进数量", 8500, "人", 2023, "苏州市", ""),
    ]
    cursor.executemany("""
        INSERT OR IGNORE INTO stats (indicator, value, unit, year, region, remark)
        VALUES (?, ?, ?, ?, ?, ?)
    """, stats_data)

    # policy_stats 表 - 各年各类政策数量
    for year in [2022, 2023, 2024]:
        cursor.execute(
            "INSERT OR IGNORE INTO policy_stats (category, year, count, region) VALUES (?, ?, ?, ?)",
            ("数字经济", year, 10 + year % 10, "苏州市")
        )
        cursor.execute(
            "INSERT OR IGNORE INTO policy_stats (category, year, count, region) VALUES (?, ?, ?, ?)",
            ("科技创新", year, 8 + year % 5, "苏州市")
        )
        cursor.execute(
            "INSERT OR IGNORE INTO policy_stats (category, year, count, region) VALUES (?, ?, ?, ?)",
            ("人才引进", year, 5 + year % 3, "苏州市")
        )

    conn.commit()
    conn.close()
    print("已生成 stats 和 policy_stats 示例数据")


if __name__ == "__main__":
    db_path = str(DATA_DIR / "citizen_helper.db")
    init_sample_policies(db_path, 30)
    init_sample_stats(db_path)
    print("示例数据初始化完成")
