import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

class LLM:
    def __init__(self, model=None, *, ollama=False, openrouter=False):
        if ollama and openrouter:
            raise ValueError("Choose only one model provider.")
        if model is None:
            if openrouter:
                model = "qwen/qwen3.5-9b"
            else:
                model = "qwen3.5:9b" if ollama else "gpt-6-luna"
        if not model.strip():
            raise ValueError("A model name is required.")
        self.ollama = ollama
        self.openrouter = openrouter
        if ollama:
            self.client = OpenAI(
                base_url="http://127.0.0.1:11434/v1",
                api_key="ollama",
            )
        elif openrouter:
            api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
            if not api_key:
                raise ValueError("OPENROUTER_API_KEY is missing.")
            self.client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key,
            )
        else:
            self.client = OpenAI()
        if self.client.base_url.scheme not in ("http", "https") or not self.client.base_url.host:
            raise ValueError("OPENAI_BASE_URL must be an absolute HTTP(S) URL.")
        if isinstance(self.client.api_key, str) and self.client.api_key.isspace():
            raise ValueError("OPENAI_API_KEY contains only whitespace.")
        self.model = model

    def check_model(self):
        if not (self.ollama or self.openrouter):
            return
        provider = "Ollama" if self.ollama else "OpenRouter"
        try:
            models = self.client.models.list(timeout=5)
        except Exception as exc:
            raise RuntimeError(f"Cannot connect to {provider}: {exc}") from exc
        if self.model not in {model.id for model in models.data}:
            raise RuntimeError(f"Model {self.model} is not available in {provider}.")

    def generate(self, messages, tools=None):
        extra_body = None
        if self.ollama:
            extra_body = {"think": False}
        elif self.openrouter:
            extra_body = {"reasoning": {"effort": "none"}}
        return self.client.responses.create(
            model=self.model,
            input=messages,
            tools=tools or [],
            extra_body=extra_body,
        )
