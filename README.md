# 苏州市政务数据问答系统

基于 **Streamlit + LangChain + Chroma + SQLite** 的政务数据智能问答与数据分析演示项目，围绕苏州市政府公开政策，提供：

- 政策问答（RAG 检索增强问答）
- 自然语言数据查询（Text-to-SQL）
- 政策数据爬取 / 本地文件导入
- Word / PDF 报告导出

> 适合作为政务智能问答 / 数据驾驶舱方向的作品展示或 PoC。

---

## 项目结构

- `app.py`：Streamlit 主入口，包含：
  - 侧边栏知识库管理（爬虫更新 / 本地文件上传）
  - 「政策问答」Tab（RAG 问答）
  - 「自然语言数据查询」Tab（Text-to-SQL + 图表展示）
  - 「报告生成」Tab（Word / PDF 导出）
- `config.py`：配置中心，统一管理：
  - 数据目录、SQLite 数据库、Chroma 向量库路径
  - LLM 相关配置（DASHSCOPE / ZHIPU / 本地 Ollama）
  - 爬虫入口 URL、请求间隔、是否启用模拟数据等
- `modules/`
  - `database.py`：SQLite 连接与建表（`policies` / `stats` / `policy_stats`）
  - `rag.py`：向量库构建与 RAG 检索问答
  - `llm_factory.py`：统一创建 LLM（通义千问 / 智谱 / Ollama）
  - `text2sql.py`：自然语言 → SQL → 执行并返回结果
  - `crawler.py`：政务网站爬虫，支持增量更新与 Faker 模拟数据
  - `report_generator.py`：生成 Word / PDF 报告（含表格和图表）
- `scripts/`
  - `init_sample_data.py`：初始化示例政策与结构化统计数据
  - `run_crawler.py`：命令行运行爬虫
- `data/`
  - `citizen_helper.db`：SQLite 数据库（运行后生成）
  - `crawled/`：政策文本存储目录（爬虫或上传后生成）
- `requirements.txt`：Python 依赖清单

---

## 环境准备

### 1. Python 版本

- **Python 3.9+**（建议 3.9–3.11）

### 2. 创建虚拟环境并安装依赖

```bash
cd Su-Citizen-Helper

# 创建虚拟环境（Windows PowerShell）
python -m venv .venv
.venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

---

## 配置说明

项目通过 `.env`（可选）+ `config.py` 管理配置。在项目根目录创建 `.env` 文件，示例：

```env
# SQLite 数据库路径（可选，默认 data/citizen_helper.db）
SQLITE_DB_PATH=data/citizen_helper.db

# Chroma 向量库持久化目录（可选）
CHROMA_PERSIST_DIR=data/chroma_db

# 通义千问（阿里云 DashScope）
DASHSCOPE_API_KEY=你的_dasHSCOPE_key
QWEN_MODEL=qwen3-max

# 智谱 AI（可选，支持这两个变量名之一）
ZHIPU_API_KEY=你的_zhipu_key
# 或
ZHIPUAI_API_KEY=你的_zhipu_key

# 爬虫配置（可选）
CRAWL_BASE_URL=https://www.suzhou.gov.cn
CRAWL_POLICY_URL=https://www.suzhou.gov.cn/szgovinf/front/xxgk/list.html
USE_MOCK_POLICY_DATA=0

# RAG 参数（可保持默认）
CHUNK_SIZE=500
CHUNK_OVERLAP=50
TOP_K_RETRIEVAL=5
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
```

> 若不配置 `DASHSCOPE_API_KEY` / `ZHIPU_API_KEY`，项目会尝试使用本地 `Ollama (llama3)`，否则会报错提示需要配置 API Key 或本地模型。

---

## 数据初始化方式

你可以选择**示例数据**或**真实爬虫**两种方式来准备政策数据。

### 方式一：初始化示例数据（推荐用于快速体验）

```bash
cd Su-Citizen-Helper
.venv\Scripts\activate

python scripts/init_sample_data.py
```

该脚本会：

- 在 `data/` 下创建 `citizen_helper.db`
- 生成若干条示例政策文本到 `data/crawled/`
- 初始化 `stats` 与 `policy_stats` 表中的示例指标数据

### 方式二：运行爬虫抓取真实政策

```bash
cd Su-Citizen-Helper
.venv\Scripts\activate

python scripts/run_crawler.py
```

- 默认从 `config.CRAWL_POLICY_URL` 抓取政策列表与详情页，写入 SQLite 和 `data/crawled/`
- 若网络/结构变化导致抓取失败，可在 `.env` 中配置 `USE_MOCK_POLICY_DATA=1`，或者在 Web 界面侧边栏勾选“使用模拟政策数据兜底”

> 注意：爬取真实网站时请合理设置 `CRAWL_DELAY`，避免对对方服务器造成压力。

---

## 启动 Web 应用

确保虚拟环境已激活并完成数据初始化后，在项目根目录运行：

```bash
streamlit run app.py
```

浏览器会自动打开（或访问命令行中给出的本地 URL），即可看到三个主功能页签：

1. **📋 政策问答**
   - 输入自然语言问题（例如“苏州市数字经济相关扶持政策有哪些要点？”）
   - 系统通过 RAG 检索政策文本并调用 LLM 生成回答
   - 下方“参考来源”中会展示对应政策标题和链接

2. **📊 数据查询**
   - 输入自然语言查询（例如：
     - “2023 年苏州市数字经济增加值是多少？”
     - “用折线图展示 2022–2024 年数字经济政策数量变化情况”）
   - 系统将问题转换为 SQL，在 SQLite 中执行并以表格 + 图表展示

3. **📄 报告生成**
   - 选择是否包含“政策问答记录”、“数据查询结果”
   - 一键导出 **Word (.docx)** 或 **PDF (.pdf)** 报告并下载

侧边栏提供：

- 在线爬取更新政策数据（增量 / 全量）
- 上传本地 `txt / pdf / docx` 文件并写入知识库
- 控制是否清空向量库后重建等高级选项

---

## 典型使用流程示例

1. 克隆项目并安装依赖  
2. 通过 `scripts/init_sample_data.py` 生成示例数据（或运行爬虫）  
3. 执行 `streamlit run app.py` 启动应用  
4. 在「政策问答」中多轮提问，观察参考政策来源  
5. 在「数据查询」中用自然语言查询结构化指标并绘制图表  
6. 在「报告生成」中选中问答记录 + 数据结果，一键导出 Word/PDF 报告

---

## 部署与扩展建议（简要）

- **部署**：可考虑使用 `streamlit` 官方推荐的部署方式，或通过 `gunicorn + nginx` / Docker 等在服务器上部署。  
- **模型替换**：如需接入其他云厂商或自建模型，可在 `modules/llm_factory.py` 中扩展逻辑。  
- **RAG 优化**：可以加入重排序（rerank）、多轮对话记忆、来源高亮等提升问答质量。  
- **Text-to-SQL 安全性**：生产环境建议增加 SQL 白名单或 AST 校验，而不仅仅是关键字过滤。

---

## 许可证

本项目使用 `LICENSE` 文件中所述的开源许可证（如需修改，请同步更新该文件）。

