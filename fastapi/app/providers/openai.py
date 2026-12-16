from functools import lru_cache

from openai import OpenAI

from app.config import settings


@lru_cache
def client() -> OpenAI:
    return OpenAI(
        api_key=settings.openai_api_key.get_secret_value(), timeout=20, max_retries=0
    )


def generate(idea: str) -> str:
    response = client().responses.create(
        model=settings.openai_model,
        instructions="Write one concise hackathon pitch for the idea. Avoid invented metrics.",
        input=idea,
        max_output_tokens=150,
        store=False,
    )
    return response.output_text
