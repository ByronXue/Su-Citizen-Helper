# 政务数据问答系统 (Su-Citizen-Helper)

基于 RAG（检索增强生成）的政务数据问答系统，支持苏州市政府政策文件的智能问答、自然语言与数据库互动、报告导出等功能。

## 功能特性

- **政策问答（RAG）**：对爬取的政策文本进行向量检索，结合大模型生成答案，并附出来源链接
- **自然语言查库（Text-to-SQL）**：输入自然语言自动生成 SQL，查询 SQLite 中的政务数据，支持表格与图表展示
- **报告生成**：将问答记录或查询结果导出为 Word / PDF 报告

## 技术栈

| 组件         | 技术选型                                        |
|--------------|-------------------------------------------------|
| 编程语言     | Python                                          |
| 前端         | Streamlit                                       |
| 向量数据库   | Chroma（本地持久化）                            |
| RAG 框架     | LangChain                                       |
| 大语言模型   | 通义千问 Qwen（阿里云 DashScope）优先，其次智谱 |
| 本地模型备选 | Ollama（如已安装，可在无云端时兜底）            |
| 嵌入模型     | BAAI/bge-small-zh-v1.5                          |
| 关系型数据库 | SQLite                                          |

## 功能截图

> 以下截图文件建议放在 `docs/screenshots/` 目录下，文件名可按示例命名。

- **首页 & 政策问答（RAG）**

  ![政策问答界面示例](docs/screenshots/chat-rag.png)

- **自然语言数据查询（Text-to-SQL + 图表）**

  ![数据查询与图表示例](docs/screenshots/text2sql-chart.png)

- **报告生成（Word / PDF，含表格与图表）**

  ![报告生成与下载示例](docs/screenshots/report-generate.png)

## 快速开始

### 1. 环境要求

- Python 3.9+
- Windows / Linux / macOS

### 2. 安装依赖

```bash
cd D:\Projects\Su-Citizen-Helper
pip install -r requirements.txt
```

### 3. 配置

复制环境配置示例并填写：

```bash
copy .env.example .env
```

在 `.env` 中配置 **阿里云 DashScope 的通义千问 Qwen API Key**：

```bash
DASHSCOPE_API_KEY=你的DashScope密钥
QWEN_MODEL=qwen3-max
```

（可选）如需使用智谱 AI 作为备选模型，可额外配置（[免费试用](https://open.bigmodel.cn/)）：

```
ZHIPU_API_KEY=你的API密钥
```

### 4. 初始化示例数据

首次运行前，执行脚本生成示例政策与统计数据：

```bash
python scripts/init_sample_data.py
```

### 5. 启动应用

```bash
streamlit run app.py
```

浏览器将自动打开本机地址（示例）`http://localhost:8501`。  
如端口被占用，你也可以在启动命令中指定端口，例如：

```bash
streamlit run app.py --server.port 8503
```

## 项目结构

```
Su-Citizen-Helper/
├── app.py                 # Streamlit 主入口
├── config.py              # 配置管理
├── requirements.txt       # 依赖清单
├── .env.example           # 环境配置示例
├── modules/               # 核心模块
│   ├── crawler.py         # 数据采集
│   ├── database.py        # SQLite 操作
│   ├── rag.py             # RAG 政策问答
│   ├── text2sql.py        # 自然语言转 SQL
│   ├── llm_factory.py     # LLM 工厂
│   └── report_generator.py # 报告导出
├── scripts/
│   ├── init_sample_data.py # 初始化示例数据
│   └── run_crawler.py      # 运行爬虫
└── data/                  # 数据目录（自动生成）
    ├── citizen_helper.db  # SQLite 数据库
    ├── chroma_db/         # Chroma 向量库
    └── crawled/           # 爬取的政策文本
```

## 使用说明

### 政策问答（RAG）

1. 在左侧侧边栏中，通过「手动爬取并更新知识库」爬取苏州市政府官网政策，或通过「手动上传文件更新知识库」导入本地 `txt/pdf/docx` 政策文档。
2. 进入「**📋 政策问答**」标签页。
3. 在底部对话输入框输入问题，例如：「苏州市数字经济政策有哪些？」或「为我解读一下数字经济相关‘十四五’规划的新指标」。  
4. 系统将从本地知识库中检索 Top-K 相关政策片段，调用通义千问 Qwen 生成答案，并在对话中展示，同时提供参考来源标题与链接。
5. 若模型服务连接异常 / 超时，界面会给出友好的中文错误提示（如提示检查网络或 API Key），而不会直接显示底层异常栈。

### 自然语言数据查询（Text-to-SQL + 图表）

1. 进入「**📊 数据查询**」标签页。
2. 在输入框输入自然语言问题，例如：
   - 「2023 年发布了多少条数字经济政策？」
   - 「按年份统计数字经济增加值，用折线图展示」
3. 点击「执行查询」后，系统会：
   - 使用大模型将自然语言转换为 SQLite 的 `SELECT` 语句；
   - 执行 SQL 并展示结果表格；
   - 自动根据你的描述选择图表类型（柱状图 / 折线图 / 饼图），并以 Plotly 方式绘制。
4. 最近一次查询结果会被保存在会话中，切换标签后返回本页时仍可在「最近一次查询结果」中查看表格与图表，同时也会用于报告生成。

### 报告生成（Word / PDF）

1. 在「政策问答」或「数据查询」中先进行一些交互。
2. 进入「**📄 报告生成**」标签页：
   - 勾选「包含政策问答记录」可将问答对（问/答）整理成章节写入报告；
   - 勾选「包含数据查询结果」可把最近一次查询的**数据表格 + 图表**一并写入报告。
3. 输入报告标题，选择导出格式：
   - **Word (.docx)**：便于进一步编辑；
   - **PDF (.pdf)**：ReportLab 已自动使用系统中文字体（如 `SimHei`），中文不会再出现方块乱码。
4. 点击「生成并下载报告」，在下方点击下载按钮即可保存到本地。

### 数据准备与知识库更新

#### 1. 爬取官网真实政策（推荐）

在侧边栏「手动爬取并更新知识库」中：

- 设置爬取数量、请求间隔、是否增量更新；
- 选择知识库更新方式（仅更新本次爬取 / 全量重建）；
- 可选：是否在全量重建前清空向量库。

> 为了尽量使用真实官网数据，配置项 `USE_MOCK_POLICY_DATA` 默认为 `0`，只有在你明确勾选「官网访问失败时使用模拟政策数据兜底（演示用）」时，才会在官网不可访问时生成模板化的模拟政策内容。

#### 2. 通过本地文件更新知识库

在侧边栏「手动上传文件更新知识库」中：

- 选择一个或多个本地 `txt / pdf / docx` 文件；
- 点击「上传文件并更新知识库」，系统会：
  - 读取文件文本，写入 `policies` 表，并在 `data/crawled/` 下生成对应的 `uploaded_xxx.txt`；
  - 按选择的知识库更新方式（增量/全量）更新 Chroma 向量库，使新文件立即可用于 RAG 问答。

### 命令行爬取真实数据（可选）

```bash
python scripts/run_crawler.py
```

爬虫将从苏州市政府网站采集政策文件，并支持增量更新。

## 许可证

MIT License

## 联系方式

本项目为求职作品案例，代码完整、可在 Windows 个人电脑上本地部署运行。
