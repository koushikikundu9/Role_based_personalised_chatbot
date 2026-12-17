
import os
import time
import torch

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

BACKEND = os.getenv("LLM_BACKEND", "local").lower()

_pipeline = None
_client = None
_last_call = 0.0


# ---------------- LOCAL MODEL ----------------

def get_pipeline():
    global _pipeline

    if _pipeline is None:
        from transformers import BitsAndBytesConfig, pipeline

        model_name = os.getenv(
            "LLM_MODEL",
            "Qwen/Qwen2.5-7B-Instruct"
        )

        model_kwargs = {}

        if torch.cuda.is_available():
            model_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
            )

        _pipeline = pipeline(
            "text-generation",
            model=model_name,
            device_map="auto",
            model_kwargs=model_kwargs,
        )

    return _pipeline


# ---------------- GEMINI CLIENT ----------------

def get_client():
    global _client

    if _client is None:
        key = os.getenv("GEMINI_API_KEY")

        if not key:
            raise ValueError("GEMINI_API_KEY is missing from .env")

        _client = OpenAI(
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            timeout=60,
            max_retries=2,
        )

    return _client


# ---------------- GEMINI GENERATION ----------------

def _gemini(messages, max_tokens):
    global _last_call

    delay = float(os.getenv("GEMINI_DELAY", "0"))
    wait = delay - (time.time() - _last_call)

    if wait > 0:
        time.sleep(wait)

    extra = {}

    reasoning = os.getenv("GEMINI_REASONING")

    if reasoning:
        extra["reasoning_effort"] = reasoning

    # Update before request to maintain spacing between calls
    _last_call = time.time()

    reply = get_client().chat.completions.create(
        model=os.getenv("GEMINI_MODEL", "gemini-flash-latest"),
        messages=messages,
        temperature=0,
        max_tokens=max_tokens + int(
            os.getenv("GEMINI_EXTRA_TOKENS", "1024")
        ),
        **extra,
    )

    return (
        reply.choices[0].message.content or ""
    ).strip()


# ---------------- MAIN GENERATION FUNCTION ----------------

def generate(system, user, max_tokens=200):

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    if BACKEND == "gemini":
        return _gemini(messages, max_tokens)

    if BACKEND != "local":
        raise ValueError(f"Unsupported LLM_BACKEND: {BACKEND}")

    result = get_pipeline()(
        messages,
        max_new_tokens=max_tokens,
        do_sample=False,
    )

    generated = result[0]["generated_text"]

    # Handle chat-format output
    if isinstance(generated, list):
        return generated[-1]["content"].strip()

    return generated.strip()
