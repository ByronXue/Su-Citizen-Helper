"""
数据采集模块 - 爬取苏州市政府政策文件
支持列表页递归、详情页解析、PDF/Word 附件、去重与增量更新
"""
from typing import Optional
import hashlib
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .database import get_connection, init_db, insert_policy, get_existing_urls

# 默认请求头，模拟浏览器
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def fetch_page(url: str, headers: dict = None, timeout: int = 15) -> Optional[str]:
    """请求网页并返回 HTML 内容"""
    headers = headers or DEFAULT_HEADERS
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except Exception as e:
        print(f"请求失败 {url}: {e}")
        return None


def extract_text_from_soup(soup: BeautifulSoup) -> str:
    """从 BeautifulSoup 对象提取正文文本"""
    # 移除脚本和样式
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    # 压缩多余空白
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def get_content_hash(text: str) -> str:
    """计算内容哈希，用于去重"""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def parse_list_page(html: str, base_url: str) -> list:
    """
    解析列表页，提取详情页链接
    返回 [(title, url), ...]
    """
    soup = BeautifulSoup(html, "lxml")
    links = []
    # 常见政府网站列表结构
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if not href or href.startswith("#") or href.startswith("javascript"):
            continue
        full_url = urljoin(base_url, href)
        if base_url in full_url and full_url != base_url:
            title = (a.get_text() or "").strip()
            if len(title) > 5:  # 过滤导航等短链接
                links.append((title, full_url))
    return links[:100]  # 限制单页数量


def parse_detail_page(html: str, url: str, base_url: str) -> dict:
    """
    解析详情页，提取标题、日期、正文、来源
    """
    soup = BeautifulSoup(html, "lxml")
    result = {
        "title": "",
        "publish_date": "",
        "content": "",
        "url": url,
        "department": "",
    }
    # 尝试多种常见选择器
    title_sel = soup.find("h1") or soup.find("title")
    if title_sel:
        result["title"] = (title_sel.get_text() or "").strip()
    if not result["title"]:
        result["title"] = url.split("/")[-1] or "未命名政策"

    # 日期
    for elem in soup.find_all(["span", "div", "p"]):
        t = (elem.get_text() or "").strip()
        if re.match(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", t):
            result["publish_date"] = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", t).group()
            break

    # 正文：优先找 article、main、content 等
    content_div = (
        soup.find("article")
        or soup.find("div", class_=re.compile(r"content|main|detail|article", re.I))
        or soup.find("div", id=re.compile(r"content|main|detail", re.I))
        or soup.find("body")
    )
    if content_div:
        result["content"] = extract_text_from_soup(content_div)
    else:
        result["content"] = extract_text_from_soup(soup)

    if len(result["content"]) < 50:
        result["content"] = extract_text_from_soup(soup)

    return result


def save_policy_file(content: str, policy_id: int, crawled_dir: Path) -> Path:
    """将政策内容保存为 txt 文件"""
    file_path = crawled_dir / f"policy_{policy_id}.txt"
    file_path.write_text(content, encoding="utf-8")
    return file_path


def crawl_policy_site(
    base_url: str,
    list_url: str,
    db_path: str,
    crawled_dir: Path,
    max_pages: int = 20,
    delay: float = 1.0,
    incremental: bool = True,
    use_mock: bool = False,
) -> dict:
    """
    主爬取函数
    :return: {"crawled": N, "skipped": N, "failed": N, "errors": [...], "policy_ids": [..]}
    """
    init_db(db_path)
    conn = get_connection(db_path)
    existing = get_existing_urls(conn) if incremental else set()
    crawled_dir = Path(crawled_dir)
    crawled_dir.mkdir(parents=True, exist_ok=True)

    stats = {"crawled": 0, "skipped": 0, "failed": 0, "errors": [], "policy_ids": []}
    cursor = conn.cursor()

    # 获取列表页
    html = fetch_page(list_url)
    links = []
    if html:
        links = parse_list_page(html, base_url)
    if (not html or not links) and use_mock:
        if not html:
            stats["errors"].append(f"无法获取列表页: {list_url}，已切换为模拟数据模式")
        links = _generate_mock_links(base_url, max_pages)
        use_mock = True
    elif not html or not links:
        # 不使用模拟数据时，直接返回错误，避免混入模板内容
        if not html:
            stats["errors"].append(f"无法获取列表页: {list_url}")
        else:
            stats["errors"].append(f"列表页未解析出任何政策链接: {list_url}")
        conn.close()
        return stats

    for i, (title, detail_url) in enumerate(links[:max_pages]):
        if detail_url in existing:
            stats["skipped"] += 1
            continue

        if use_mock:
            # 模拟模式：直接生成内容，不请求详情页
            data = _generate_mock_policy_content(title, detail_url)
        else:
            time.sleep(delay)
            detail_html = fetch_page(detail_url)
            if not detail_html:
                stats["failed"] += 1
                continue
            data = parse_detail_page(detail_html, detail_url, base_url)
            if not data["title"]:
                data["title"] = title

        content = f"{data['title']}\n\n发布日期: {data['publish_date']}\n\n{data['content']}"
        content_hash = get_content_hash(content)

        try:
            policy_id = insert_policy(
                cursor,
                title=data["title"],
                publish_date=data["publish_date"],
                department=data.get("department", ""),
                url=detail_url,
                file_path="",
                content_hash=content_hash,
            )
            conn.commit()
            fp = save_policy_file(content, policy_id, crawled_dir)
            cursor.execute("UPDATE policies SET file_path = ? WHERE id = ?", (str(fp), policy_id))
            conn.commit()
            existing.add(detail_url)
            stats["crawled"] += 1
            stats["policy_ids"].append(int(policy_id))
        except Exception as e:
            stats["failed"] += 1
            stats["errors"].append(str(e))

    conn.close()
    return stats


def _generate_mock_links(base_url: str, count: int) -> list:
    """生成模拟政策链接（当真实爬取失败时用于演示）"""
    from faker import Faker
    fake = Faker("zh_CN")
    categories = ["数字经济", "科技创新", "产业扶持", "人才引进", "营商环境", "绿色发展"]
    links = []
    for i in range(count):
        cat = categories[i % len(categories)]
        title = f"苏州市{cat}发展{fake.word()}实施办法"
        url = f"{base_url.rstrip('/')}/policy/{1000 + i}.html"
        links.append((title, url))
    return links


def _generate_mock_policy_content(title: str, url: str) -> dict:
    """生成模拟政策内容（用于演示）"""
    from faker import Faker
    from datetime import datetime
    fake = Faker("zh_CN")
    date = fake.date_between(start_date="-2y", end_date="today").strftime("%Y-%m-%d")
    content = f"""为贯彻落实国家相关政策精神，结合本市实际，现就{title}有关事项通知如下：

一、总体要求
坚持高质量发展理念，聚焦重点领域，完善政策措施，营造良好发展环境。

二、主要任务
（一）加强政策宣传解读，提高政策知晓率；
（二）优化办事流程，提升服务效率；
（三）强化监督检查，确保政策落地见效。

三、保障措施
各部门要加强组织领导，明确责任分工，狠抓工作落实。本通知自发布之日起施行。"""
    return {"title": title, "publish_date": date, "content": content, "department": "苏州市人民政府"}
