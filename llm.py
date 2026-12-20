import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

class LLM:
    def __init__(self, model=None):
        if not model or not model.strip():
            raise ValueError("A model name is required.")
        self.client = OpenAI()
        if self.client.base_url.scheme not in ("http", "https") or not self.client.base_url.host:
            raise ValueError("OPENAI_BASE_URL must be an absolute HTTP(S) URL.")
        if isinstance(self.client.api_key, str) and self.client.api_key.isspace():
            raise ValueError("OPENAI_API_KEY contains only whitespace.")
        self.model = model

    def generate(self, messages, tools=None):
        return self.client.responses.create(
            model=self.model,
            input=messages,
            tools=tools or []
        )
