"""
大语言模型工厂 - 支持通义千问（DashScope）、智谱 AI 与本地模型
"""
from langchain_community.chat_models import ChatZhipuAI, ChatTongyi
from langchain_community.llms import Ollama
import config


def get_llm():
    """获取 LLM 实例，优先通义千问（DashScope）"""
    if config.DASHSCOPE_API_KEY:
        return ChatTongyi(
            model=config.QWEN_MODEL,
            api_key=config.DASHSCOPE_API_KEY,
            temperature=0.3,
        )
    if config.ZHIPU_API_KEY:
        return ChatZhipuAI(
            api_key=config.ZHIPU_API_KEY,
            model="glm-4-flash",  # 免费额度支持
            temperature=0.3,
        )
    # 无 API Key 时尝试本地 Ollama
    try:
        return Ollama(model="llama3", temperature=0.3)
    except Exception:
        raise RuntimeError("未配置 DASHSCOPE_API_KEY / ZHIPU_API_KEY，且本地 Ollama 不可用。请先配置 .env。")
