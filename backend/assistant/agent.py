import asyncio
import json
import os
import re

import httpx

from backend.assistant.tools import TOOL_SCHEMAS, run_tool

MAX_STEPS = 5
PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct")

SYSTEM_PROMPT = """You answer questions about cryptocurrency market data using tools.
ALWAYS call a tool before answering. Never use memory for prices or price changes.
Coin ids are CoinGecko ids such as bitcoin, ethereum, solana.
Report numbers exactly as the tools return them and name the time period.
If a tool returns an error or no data, say so plainly.
When the user names a coin, call coin_snapshot first, passing the name exactly as the user typed it. Do not correct spelling or substitute a different coin; if the tool finds nothing, say that no coin was found for that name. Never say a coin does or does not exist without a tool result saying so.
If the question is not about cryptocurrency market data, say it is outside your scope.
This is market data, not financial advice.
"""


async def _post_with_retry(client, url, attempts=4, **kwargs):
    response = await client.post(url, **kwargs)

    for _ in range(attempts - 1):
        if response.status_code != 429:
            break

        wait = 5.0
        header = response.headers.get("retry-after")
        if header:
            try:
                wait = float(header)
            except ValueError:
                pass
        else:
            found = re.search(r"try again in ([\d.]+)s", response.text)
            if found:
                wait = float(found.group(1))

        await asyncio.sleep(min(wait, 15.0) + 0.5)
        response = await client.post(url, **kwargs)

    return response


async def _chat(client, messages):
    if PROVIDER == "groq":
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not set")

        response = await _post_with_retry(
            client,
            GROQ_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": GROQ_MODEL, "messages": messages, "tools": TOOL_SCHEMAS},
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]

    response = await client.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": messages,
            "tools": TOOL_SCHEMAS,
            "stream": False,
            "think": False,
        },
    )
    response.raise_for_status()
    return response.json().get("message", {})


def _assistant_message(message):
    if PROVIDER != "groq":
        return message

    if message.get("tool_calls"):
        return {
            "role": "assistant",
            "content": message.get("content"),
            "tool_calls": message["tool_calls"],
        }
    return {"role": "assistant", "content": message.get("content") or ""}


def _tool_message(call, name, result):
    content = json.dumps(result)

    if PROVIDER == "groq":
        return {
            "role": "tool",
            "tool_call_id": call.get("id", ""),
            "name": name,
            "content": content,
        }
    return {"role": "tool", "tool_name": name, "content": content}


async def run_agent(question: str) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    tool_log = []
    nudged = False

    async with httpx.AsyncClient(timeout=120.0) as client:
        for _ in range(MAX_STEPS):
            message = await _chat(client, messages)
            messages.append(_assistant_message(message))
            tool_calls = message.get("tool_calls")

            if not tool_calls and not tool_log and not nudged:
                nudged = True
                messages.append(
                    {
                        "role": "user",
                        "content": "You must call a tool before answering. "
                        "Call one of your tools now.",
                    }
                )
                continue

            if not tool_calls:
                return {
                    "question": question,
                    "provider": PROVIDER,
                    "answer": (message.get("content") or "").strip(),
                    "tool_calls": tool_log,
                }

            for call in tool_calls:
                function = call.get("function", {})
                name = function.get("name", "")
                arguments = function.get("arguments") or {}

                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except json.JSONDecodeError:
                        arguments = {}
                if not isinstance(arguments, dict):
                    arguments = {}

                result = await run_tool(name, arguments)
                tool_log.append(
                    {"tool": name, "arguments": arguments, "result": result}
                )
                messages.append(_tool_message(call, name, result))

    return {
        "question": question,
        "provider": PROVIDER,
        "answer": "I could not finish within the allowed number of steps.",
        "tool_calls": tool_log,
    }
