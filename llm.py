import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

class LLM:
    def __init__(self, model=None):
        self.client = OpenAI()
        self.model = model

    def generate(self, messages, tools=None):
        return self.client.responses.create(
            model=self.model,
            input=messages,
            tools=tools or []
        )
