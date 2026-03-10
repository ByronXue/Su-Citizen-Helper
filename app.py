"""
政务数据问答系统 - Streamlit 主入口
一键启动: streamlit run app.py
"""
import hashlib
from datetime import date
from pathlib import Path
import shutil

import streamlit as st
from docx import Document
from pypdf import PdfReader

import config
from modules.database import init_db, get_connection
from modules.rag import build_vector_store, retrieve_and_answer, get_vector_store, load_policy_documents
from modules.llm_factory import get_llm
from modules.text2sql import query_with_nl
from modules.report_generator import generate_word_report, generate_pdf_report
from modules.crawler import crawl_policy_site


def format_llm_error(e: Exception) -> str:
    """
    将底层异常转换为更友好的提示文案。
    主要针对大模型服务的网络/连接问题。
    """
    msg = str(e)
    lowered = msg.lower()
    if "connectionreseterror" in lowered or "connection aborted" in lowered or "10054" in lowered:
        return "模型服务连接异常（可能是网络波动或服务端重置连接），请稍后重试或检查网络与 DASHSCOPE_API_KEY。"
    if "timed out" in lowered or "timeout" in lowered:
        return "调用大模型超时，请稍后重试，或适当简化问题内容。"
    if "unauthorized" in lowered or "invalid api key" in lowered or "authentication" in lowered:
        return "大模型鉴权失败，请检查 DASHSCOPE_API_KEY 是否配置正确且未过期。"
    return msg

# 页面配置
st.set_page_config(page_title="政务数据问答系统", page_icon="🏛️", layout="wide")

# 初始化
def ensure_data():
    """确保数据库和向量库已初始化"""
    init_db(config.SQLITE_DB_PATH)
    chroma_path = Path(config.CHROMA_PERSIST_DIR)
    if not (chroma_path / "chroma.sqlite3").exists():
        docs = load_policy_documents(config.SQLITE_DB_PATH)
        if docs:
            build_vector_store(config.SQLITE_DB_PATH, config.CHROMA_PERSIST_DIR)
        else:
            st.warning("暂无政策数据，请先运行 scripts/init_sample_data.py 初始化示例数据。")

ensure_data()

# 侧边栏 - 数据管理
with st.sidebar:
    st.title("🏛️ 知识库管理")
    st.markdown("---")
    st.caption("数据与知识库")

    st.markdown("### 在线更新知识库")
    st.caption("统一入口：控制爬虫增量/全量 + 知识库增量更新/全量重建（用于政策问答）")

    crawl_max_pages = st.number_input("爬取数量（页/条）", min_value=1, max_value=500, value=50, step=10)
    crawl_delay = st.number_input("请求间隔（秒）", min_value=0.0, max_value=10.0, value=float(config.CRAWL_DELAY), step=0.5)
    crawl_incremental = st.checkbox("增量更新（跳过已爬取 URL）", value=True)
    kb_mode = st.radio("知识库更新方式", ["仅更新本次爬取（增量）", "全量重建（覆盖）"], horizontal=False)
    rebuild_clean = st.checkbox("全量重建前清空向量库（更干净但更慢）", value=False, disabled=(kb_mode != "全量重建（覆盖）"))
    use_mock = st.checkbox("官网访问失败时使用模拟政策数据兜底（演示用）", value=config.USE_MOCK_POLICY_DATA)

    if "last_crawl_stats" not in st.session_state:
        st.session_state["last_crawl_stats"] = None

    if st.button("开始爬取并更新知识库", type="primary"):
        with st.spinner("正在爬取政策内容..."):
            try:
                stats = crawl_policy_site(
                    base_url=config.CRAWL_BASE_URL,
                    list_url=config.CRAWL_POLICY_URL,
                    db_path=config.SQLITE_DB_PATH,
                    crawled_dir=config.CRAWLED_DIR,
                    max_pages=int(crawl_max_pages),
                    delay=float(crawl_delay),
                    incremental=bool(crawl_incremental),
                    use_mock=bool(use_mock),
                )
                st.session_state["last_crawl_stats"] = stats
            except Exception as e:
                st.session_state["last_crawl_stats"] = {"crawled": 0, "skipped": 0, "failed": 0, "errors": [str(e)], "policy_ids": []}

        with st.spinner("正在更新知识库（向量库）..."):
            try:
                chroma_path = Path(config.CHROMA_PERSIST_DIR)
                stats = st.session_state.get("last_crawl_stats") or {}
                crawled_policy_ids = stats.get("policy_ids") or []

                if kb_mode == "全量重建（覆盖）":
                    if rebuild_clean and chroma_path.exists():
                        shutil.rmtree(chroma_path, ignore_errors=True)
                    build_vector_store(config.SQLITE_DB_PATH, config.CHROMA_PERSIST_DIR, policy_ids=None)
                    st.success("爬取完成，知识库已全量重建")
                else:
                    if not crawled_policy_ids:
                        st.info("本次没有新增/更新政策，无需更新知识库。")
                    else:
                        build_vector_store(config.SQLITE_DB_PATH, config.CHROMA_PERSIST_DIR, policy_ids=crawled_policy_ids)
                        st.success(f"爬取完成，知识库已增量更新（{len(crawled_policy_ids)} 篇政策）")
            except Exception as e:
                st.error(f"向量库更新失败: {str(e)}")

    st.markdown("---")
    st.markdown("### 离线更新知识库")
    st.caption("客户上传本地政策文件（txt / pdf / docx），写入数据库并更新向量库")

    uploaded_files = st.file_uploader(
        "选择文件（可多选）",
        type=["txt", "pdf", "docx"],
        accept_multiple_files=True,
    )

    if "last_upload_stats" not in st.session_state:
        st.session_state["last_upload_stats"] = None

    if st.button("上传文件并更新知识库"):
        if not uploaded_files:
            st.warning("请先选择至少一个文件。")
        else:
            from modules.database import get_connection as _get_conn

            with st.spinner("正在保存文件并写入数据库..."):
                conn = _get_conn(config.SQLITE_DB_PATH)
                cursor = conn.cursor()
                DATA_DIR = config.DATA_DIR if hasattr(config, "DATA_DIR") else (Path(__file__).resolve().parent / "data")
                CRAWLED_DIR = config.CRAWLED_DIR if hasattr(config, "CRAWLED_DIR") else (DATA_DIR / "crawled")
                CRAWLED_DIR.mkdir(parents=True, exist_ok=True)

                uploaded_policy_ids = []

                for f in uploaded_files:
                    name = f.name
                    suffix = name.split(".")[-1].lower() if "." in name else ""

                    # 读取文本内容
                    raw_bytes = f.read()
                    text = ""
                    try:
                        if suffix == "txt":
                            text = raw_bytes.decode("utf-8", errors="ignore")
                        elif suffix == "docx":
                            doc = Document(f)
                            text = "\n".join(p.text for p in doc.paragraphs)
                        elif suffix == "pdf":
                            reader = PdfReader(f)
                            pages = []
                            for page in reader.pages:
                                try:
                                    pages.append(page.extract_text() or "")
                                except Exception:
                                    continue
                            text = "\n".join(pages)
                        else:
                            text = raw_bytes.decode("utf-8", errors="ignore")
                    except Exception:
                        text = raw_bytes.decode("utf-8", errors="ignore")

                    title = name.rsplit(".", 1)[0] or "用户上传政策"
                    publish_date = date.today().isoformat()
                    content = f"{title}\n\n发布日期: {publish_date}\n\n{text}"
                    content_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
                    url = f"uploaded://{content_hash}"

                    # 若已有相同 url，则复用原记录；否则插入新记录
                    cursor.execute("SELECT id FROM policies WHERE url = ?", (url,))
                    row = cursor.fetchone()
                    if row:
                        policy_id = row[0]
                        cursor.execute(
                            "UPDATE policies SET title = ?, publish_date = ?, department = ?, content_hash = ? WHERE id = ?",
                            (title, publish_date, "用户上传", content_hash, policy_id),
                        )
                    else:
                        cursor.execute(
                            "INSERT INTO policies (title, publish_date, department, url, file_path, content_hash) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (title, publish_date, "用户上传", url, "", content_hash),
                        )
                        policy_id = cursor.lastrowid

                    # 保存为本地 txt 文件，并更新 file_path
                    file_path = CRAWLED_DIR / f"uploaded_{policy_id}.txt"
                    file_path.write_text(content, encoding="utf-8")
                    cursor.execute("UPDATE policies SET file_path = ? WHERE id = ?", (str(file_path), policy_id))

                    uploaded_policy_ids.append(int(policy_id))

                conn.commit()
                conn.close()

                st.session_state["last_upload_stats"] = {
                    "files": len(uploaded_files),
                    "policy_ids": uploaded_policy_ids,
                }

            with st.spinner("正在更新知识库（向量库）..."):
                try:
                    chroma_path = Path(config.CHROMA_PERSIST_DIR)
                    stats = st.session_state.get("last_upload_stats") or {}
                    pids = stats.get("policy_ids") or []

                    if kb_mode == "全量重建（覆盖）":
                        if rebuild_clean and chroma_path.exists():
                            shutil.rmtree(chroma_path, ignore_errors=True)
                        build_vector_store(config.SQLITE_DB_PATH, config.CHROMA_PERSIST_DIR, policy_ids=None)
                        st.success("上传完成，知识库已全量重建")
                    else:
                        if not pids:
                            st.info("本次上传未产生有效政策记录，无需更新知识库。")
                        else:
                            build_vector_store(config.SQLITE_DB_PATH, config.CHROMA_PERSIST_DIR, policy_ids=pids)
                            st.success(f"上传完成，知识库已增量更新（{len(pids)} 篇政策）")
                except Exception as e:
                    st.error(f"向量库更新失败: {str(e)}")

    if st.session_state.get("last_upload_stats"):
        u = st.session_state["last_upload_stats"]
        st.caption(f"最近一次上传：文件 {u.get('files', 0)} 个，写入政策 {len(u.get('policy_ids') or [])} 篇")

    if st.session_state.get("last_crawl_stats"):
        s = st.session_state["last_crawl_stats"]
        st.info(f"最近一次爬取：新增 {s.get('crawled', 0)}，跳过 {s.get('skipped', 0)}，失败 {s.get('failed', 0)}")
        if s.get("errors"):
            with st.expander("爬取/解析错误（最多显示 5 条）"):
                for err in (s.get("errors") or [])[:5]:
                    st.write(err)

# 主界面 - 多标签页
tab1, tab2, tab3 = st.tabs(["📋 政策问答", "📊 数据查询", "📄 报告生成"])

# ========== 政策问答 ==========
with tab1:
    st.header("政策问答")
    st.caption("基于 RAG 的苏州市政策智能问答")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    # 先渲染历史对话
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                with st.expander("参考来源"):
                    for s in msg["sources"]:
                        if s.get("url"):
                            st.markdown(f"- [{s.get('title', '链接')}]({s['url']})")
                        else:
                            st.markdown(f"- {s.get('title', '')}")

    # 再在最底部放输入框；提交后仅更新状态并整页重绘，保证输入框始终在页面最下面
    prompt = st.chat_input("请输入您的问题")
    if prompt:
        with st.spinner("正在检索并生成答案..."):
            try:
                llm = get_llm()
                answer, sources = retrieve_and_answer(
                    prompt,
                    config.CHROMA_PERSIST_DIR,
                    llm,
                )
                st.session_state.messages.append({"role": "user", "content": prompt})
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources,
                })
            except Exception as e:
                err = format_llm_error(e)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": f"错误: {err}",
                    "sources": [],
                })
        st.rerun()

# ========== 数据查询 ==========
with tab2:
    st.header("自然语言数据查询")
    st.caption("输入自然语言，自动生成 SQL 并展示结果；可在问题中写明图表类型，例如“用折线图展示”。")

    # 保存最近一次查询结果，便于切换标签后仍可查看 & 写入报告
    if "last_query_result" not in st.session_state:
        st.session_state["last_query_result"] = None
        st.session_state["last_query_text"] = ""

    def render_query_result(query_text, result):
        """在页面上渲染一次查询结果（SQL + 表格 + 图表）"""
        st.subheader("生成的 SQL")
        st.code(result["sql"], language="sql")

        if result["error"]:
            st.error(result["error"])
        elif result["rows"]:
            import pandas as pd
            df = pd.DataFrame(result["rows"])
            st.dataframe(df, use_container_width=True)

            # 图表类型：从自然语言中简单识别
            chart_query = (query_text or "").lower()
            chart_type = "bar"
            if any(k in chart_query for k in ["折线图", "line"]):
                chart_type = "line"
            elif any(k in chart_query for k in ["柱状图", "bar"]):
                chart_type = "bar"
            elif any(k in chart_query for k in ["饼图", "pie"]):
                chart_type = "pie"

            # 绘制图表（仅当有数值列时）
            if len(df) > 0 and len(df.columns) >= 2:
                import plotly.express as px

                # 自动选择 x（维度）与 y（数值）
                num_cols = [c for c in df.columns if str(df[c].dtype) in ["int64", "float64"]]
                if not num_cols:
                    st.info("查询结果中没有数值列，无法绘制图表。")
                else:
                    y_col = num_cols[0]
                    # x 选择第一个非数值列，退化时用索引
                    cat_cols = [c for c in df.columns if c != y_col]
                    x_col = cat_cols[0] if cat_cols else None

                    plot_df = df.copy()
                    if x_col is None:
                        plot_df["index"] = range(1, len(plot_df) + 1)
                        x_col = "index"

                    plot_df = plot_df.head(20)

                    if chart_type == "line":
                        fig = px.line(plot_df, x=x_col, y=y_col, title=f"查询结果折线图（{x_col} - {y_col}）")
                    elif chart_type == "pie":
                        fig = px.pie(plot_df, names=x_col, values=y_col, title=f"查询结果饼图（{x_col} 占比）")
                    else:
                        fig = px.bar(plot_df, x=x_col, y=y_col, title=f"查询结果柱状图（{x_col} - {y_col}）")

                    st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("查询结果为空")

    query = st.text_input("输入查询，例如：2023 年发布了多少条数字经济政策？（可加：用折线图/柱状图/饼图展示）", key="nl_query")
    if st.button("执行查询", key="run_query"):
        if not query.strip():
            st.warning("请输入查询内容")
        else:
            with st.spinner("生成 SQL 并执行..."):
                try:
                    llm = get_llm()
                    result = query_with_nl(query, config.SQLITE_DB_PATH, llm)
                    # 只更新状态，不在这里直接渲染，避免与下方“最近一次查询结果”重复渲染导致元素 ID 冲突
                    st.session_state["last_query_result"] = result
                    st.session_state["last_query_text"] = query
                except Exception as e:
                    err = format_llm_error(e)
                    st.error(f"执行失败: {err}")

    # 无论是否再次点击按钮，只要有最近一次查询结果，就始终在下方展示
    if st.session_state.get("last_query_result") is not None:
        with st.expander("最近一次查询结果", expanded=True):
            render_query_result(st.session_state.get("last_query_text", ""), st.session_state["last_query_result"])

# ========== 报告生成 ==========
with tab3:
    st.header("报告生成")
    st.caption("选择内容生成 Word 或 PDF 报告")

    report_title = st.text_input("报告标题", value="政务数据问答报告")
    col1, col2 = st.columns(2)

    with col1:
        include_qa = st.checkbox("包含政策问答记录", value=True)
    with col2:
        include_data = st.checkbox("包含数据查询结果", value=False)

    sections = []

    if include_qa and st.session_state.get("messages"):
        qa_list = [
            {"question": m["content"], "answer": st.session_state.messages[i + 1].get("content", "")}
            for i, m in enumerate(st.session_state["messages"])
            if m["role"] == "user" and i + 1 < len(st.session_state["messages"])
        ]
        if qa_list:
            sections.append({"title": "政策问答记录", "content": qa_list, "type": "qa"})

    if include_data:
        last_q = st.session_state.get("last_query_result")
        if last_q and last_q.get("rows"):
            # 将最近一次查询结果作为表格写入报告
            cols = last_q.get("columns") or (list(last_q["rows"][0].keys()) if last_q["rows"] else [])
            table_rows = []
            for row in last_q["rows"]:
                table_rows.append([row.get(c, "") for c in cols])

            sections.append({
                "title": "数据查询结果",
                "content": [cols] + table_rows,
                "type": "table",
            })

            # 附上图表（与数据查询页的图表类型保持一致）
            chart_query = (st.session_state.get("last_query_text", "") or "").lower()
            chart_type = "bar"
            if any(k in chart_query for k in ["折线图", "line"]):
                chart_type = "line"
            elif any(k in chart_query for k in ["柱状图", "bar"]):
                chart_type = "bar"
            elif any(k in chart_query for k in ["饼图", "pie"]):
                chart_type = "pie"

            sections.append({
                "title": "数据查询图表",
                "content": {
                    "kind": chart_type,
                    "headers": cols,
                    "rows": table_rows,
                },
                "type": "chart",
            })
        else:
            sections.append({
                "title": "数据摘要",
                "content": "当前没有可用的查询结果。请先在“数据查询”标签页执行一次查询后再勾选此项。",
                "type": "text",
            })

    if not sections:
        sections = [{"title": "说明", "content": "请先在政策问答或数据查询页进行操作，再选择要包含的内容生成报告。", "type": "text"}]

    fmt = st.radio("导出格式", ["Word (.docx)", "PDF (.pdf)"], horizontal=True)
    if st.button("生成并下载报告"):
        if not report_title.strip():
            st.warning("请输入报告标题")
        else:
            try:
                if "PDF" in fmt:
                    buf = generate_pdf_report(report_title, sections)
                    st.session_state["report_buf"] = buf.getvalue()
                    st.session_state["report_fname"] = f"{report_title}.pdf"
                    st.session_state["report_mime"] = "application/pdf"
                else:
                    buf = generate_word_report(report_title, sections)
                    st.session_state["report_buf"] = buf.getvalue()
                    st.session_state["report_fname"] = f"{report_title}.docx"
                    st.session_state["report_mime"] = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            except Exception as e:
                st.error(f"生成失败: {str(e)}")

    if st.session_state.get("report_buf"):
        st.download_button(
            "⬇️ 下载报告",
            st.session_state["report_buf"],
            file_name=st.session_state.get("report_fname", "report"),
            mime=st.session_state.get("report_mime", "application/octet-stream"),
        )

st.markdown("---")
st.caption("苏州市政务数据问答系统 | 基于 RAG + Text-to-SQL | 求职作品案例")
