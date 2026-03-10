"""
Text-to-SQL 模块 - 自然语言转 SQL 并执行
"""
import sqlite3
import re
from typing import Tuple, Optional, List
from langchain_core.prompts import ChatPromptTemplate

import config


# SQLite 表结构描述，供 LLM 理解
SCHEMA_DESC = """
数据库表结构：

1. policies（政策元数据）
   - id: 主键
   - title: 政策标题
   - publish_date: 发布日期 (格式 YYYY-MM-DD)
   - department: 发布部门
   - url: 来源链接

2. stats（统计指标）
   - id: 主键
   - indicator: 指标名称
   - value: 数值
   - unit: 单位
   - year: 年份
   - region: 地区

3. policy_stats（政策统计）
   - id: 主键
   - category: 政策类别（如：数字经济、科技创新、人才引进）
   - year: 年份
   - count: 数量
   - region: 地区
"""


def text_to_sql(user_query: str, llm) -> Tuple[Optional[str], Optional[str]]:
    """
    将自然语言转为 SQL
    :return: (sql_str, error_msg)
    """
    prompt = ChatPromptTemplate.from_messages([
        ("system", """你是一个 SQL 专家。根据用户自然语言问题，生成 SQLite 可执行的 SQL。
只输出一条 SELECT 语句，不要其他解释。
表结构说明：
""" + SCHEMA_DESC),
        ("human", "{query}"),
    ])
    chain = prompt | llm
    resp = chain.invoke({"query": user_query})
    text = resp.content if hasattr(resp, "content") else str(resp)
    # 提取 SQL
    sql = extract_sql(text)
    return sql, None if sql else "无法生成有效 SQL"


def extract_sql(text: str) -> Optional[str]:
    """从 LLM 输出中提取 SQL"""
    text = text.strip()
    # 去除 markdown 代码块
    if "```" in text:
        match = re.search(r"```(?:\w+)?\s*([\s\S]*?)```", text)
        if match:
            text = match.group(1).strip()
    # 只保留 SELECT
    if "select" not in text.lower():
        return None
    # 去除危险操作
    lower = text.lower()
    for w in ["drop", "delete", "update", "insert", "alter", "truncate"]:
        if w in lower and "select" not in lower.split(w)[0]:
            return None
    return text


def execute_sql(db_path: str, sql: str) -> Tuple[Optional[List], Optional[str]]:
    """
    执行 SQL，返回结果行列表
    :return: (rows, error_msg)
    """
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(sql)
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows, None
    except sqlite3.Error as e:
        return None, str(e)


def query_with_nl(user_query: str, db_path: str, llm) -> dict:
    """
    自然语言查询入口
    :return: {"sql": str, "rows": list, "columns": list, "error": str}
    """
    sql, err = text_to_sql(user_query, llm)
    if err or not sql:
        return {"sql": sql or "", "rows": [], "columns": [], "error": err or "SQL 生成失败"}

    rows, exec_err = execute_sql(db_path, sql)
    if exec_err:
        return {"sql": sql, "rows": [], "columns": [], "error": f"执行失败: {exec_err}"}

    cols = list(rows[0].keys()) if rows else []
    return {"sql": sql, "rows": rows, "columns": cols, "error": None}
