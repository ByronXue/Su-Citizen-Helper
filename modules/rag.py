"""
RAG 政策问答模块 - 基于 Chroma + LangChain
"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
try:
    from langchain_huggingface import HuggingFaceEmbeddings
except ImportError:
    from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.documents import Document

import config


def get_embedding_model():
    """获取嵌入模型"""
    return HuggingFaceEmbeddings(
        model_name=config.EMBEDDING_MODEL,
        model_kwargs={"device": "cpu"},
    )


def load_policy_documents(db_path: str) -> List[Document]:
    """从 SQLite 和本地 txt 加载政策文档"""
    import sqlite3
    docs = []
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, publish_date, file_path, url FROM policies WHERE file_path != '' AND file_path IS NOT NULL")
    rows = cursor.fetchall()
    conn.close()

    for row in rows:
        pid, title, date, fp, url = row
        path = Path(fp)
        if path.exists():
            text = path.read_text(encoding="utf-8")
            docs.append(Document(
                page_content=text,
                # 同时保留 id 与 policy_id，便于兼容旧数据与过滤删除
                metadata={"title": title or "", "publish_date": date or "", "url": url or "", "id": pid, "policy_id": pid}
            ))
    return docs


def _stable_chunk_id(policy_id: int, chunk_index: int) -> str:
    return f"policy_{policy_id}_chunk_{chunk_index}"


def build_vector_store(
    db_path: str,
    chroma_dir: str,
    chunk_size: int = None,
    chunk_overlap: int = None,
    policy_ids: Optional[List[int]] = None,
):
    """
    构建/覆盖 Chroma 向量库
    - 为每个 chunk 生成稳定 id，避免重复写入
    - 写入前按 policy_id 删除旧 chunk，实现覆盖更新
    """
    chunk_size = chunk_size or config.CHUNK_SIZE
    chunk_overlap = chunk_overlap or config.CHUNK_OVERLAP

    documents = load_policy_documents(db_path)
    if not documents:
        return None
    if policy_ids is not None:
        policy_ids_set = {int(x) for x in policy_ids}
        documents = [d for d in documents if int(d.metadata.get("policy_id") or d.metadata.get("id") or -1) in policy_ids_set]
        if not documents:
            return get_vector_store(chroma_dir)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", "。", "！", "？", "；", " ", ""],
    )
    splits = splitter.split_documents(documents)

    embeddings = get_embedding_model()
    Path(chroma_dir).mkdir(parents=True, exist_ok=True)

    # 打开/创建 collection
    vectorstore = Chroma(
        persist_directory=chroma_dir,
        embedding_function=embeddings,
        collection_name="policies",
    )

    # 1) 先按 policy_id 删除旧 chunks（覆盖更新）
    target_policy_ids = sorted({d.metadata.get("policy_id") for d in documents if d.metadata.get("policy_id") is not None})
    for pid in target_policy_ids:
        try:
            vectorstore._collection.delete(where={"policy_id": int(pid)})
        except Exception:
            # 如果旧数据没有 policy_id 元数据，兜底按 id 删除
            try:
                vectorstore._collection.delete(where={"id": int(pid)})
            except Exception:
                pass

    # 2) 生成稳定 ids 并写入（避免重复 & 便于覆盖）
    chunk_counters: Dict[int, int] = {}
    ids: List[str] = []
    for d in splits:
        pid = d.metadata.get("policy_id") or d.metadata.get("id")
        pid_int = int(pid) if pid is not None else -1
        idx = chunk_counters.get(pid_int, 0)
        chunk_counters[pid_int] = idx + 1
        # 确保 chunk 元数据带 policy_id，便于下次删除
        d.metadata["policy_id"] = pid_int
        d.metadata["id"] = pid_int
        ids.append(_stable_chunk_id(pid_int, idx))

    vectorstore.add_documents(splits, ids=ids)
    return vectorstore


def get_vector_store(chroma_dir: str):
    """获取已存在的向量库"""
    embeddings = get_embedding_model()
    return Chroma(
        persist_directory=chroma_dir,
        embedding_function=embeddings,
        collection_name="policies",
    )


def retrieve_and_answer(
    question: str,
    chroma_dir: str,
    llm,
    top_k: int = None,
) -> Tuple[str, List[dict]]:
    """
    检索 + 生成答案
    :return: (answer_text, sources)
    """
    top_k = top_k or config.TOP_K_RETRIEVAL
    vs = get_vector_store(chroma_dir)
    docs = vs.similarity_search(question, k=top_k)

    if not docs:
        return "未找到相关政策内容，请尝试其他问题。", []

    context = "\n\n".join([d.page_content for d in docs])
    sources = [
        {"title": d.metadata.get("title", ""), "url": d.metadata.get("url", "")}
        for d in docs
    ]

    prompt = ChatPromptTemplate.from_messages([
        ("system", """你是一个政务政策问答助手。请根据以下政策内容回答用户问题。
回答要准确、简洁。若无法从材料中找到答案，请如实说明。
在回答末尾列出参考的政策标题。"""),
        ("human", "政策内容：\n{context}\n\n用户问题：{question}\n\n请回答："),
    ])
    chain = prompt | llm
    resp = chain.invoke({"context": context, "question": question})
    answer = resp.content if hasattr(resp, "content") else str(resp)
    return answer, sources
