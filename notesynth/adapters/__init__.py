"""
Pick the LLM from .env. The rest of the system calls get_llm() and never
names a provider, which is the adapter boundary IR section 2.3.5.2 promises.

    LLM_PROVIDER=deepseek   ->  DeepSeek direct (default)
    LLM_PROVIDER=gemini     ->  Google Gemini direct
"""
from ..config import LLM_PROVIDER


def get_llm(provider: str | None = None, model: str | None = None):
    name = (provider or LLM_PROVIDER or "deepseek").lower()
    if name == "deepseek":
        from .llm_deepseek import DeepSeekAdapter
        return DeepSeekAdapter(model)
    if name == "gemini":
        from .llm_gemini import GeminiAdapter
        return GeminiAdapter(model) if model else GeminiAdapter()
    raise ValueError(f"Unknown LLM_PROVIDER '{name}' - use deepseek or gemini")
