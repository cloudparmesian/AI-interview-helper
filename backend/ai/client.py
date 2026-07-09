import json
import re
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

import config
from .prompts import SYSTEM_JSON

T = TypeVar("T", bound=BaseModel)


def _get_client() -> OpenAI:
    if not config.LLM_API_KEY:
        raise ValueError(
            "未配置 LLM_API_KEY。请在项目根目录创建 .env 文件并设置 API Key。"
        )
    return OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)


def _extract_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"模型返回内容中未找到 JSON：{text[:200]}")
    return json.loads(text[start : end + 1])


def chat_json(prompt: str, schema: type[T], max_retries: int = 2, **create_kwargs) -> T:
    """调用大模型并解析为结构化对象，失败时自动重试。"""
    if config.MOCK_MODE:
        from .mock_data import get_mock_response

        return schema.model_validate(get_mock_response(prompt, schema))

    client = _get_client()
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        messages = [
            {"role": "system", "content": SYSTEM_JSON},
            {"role": "user", "content": prompt},
        ]
        if attempt > 0 and last_error:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"上次输出解析失败：{last_error}。"
                        "请只返回符合要求的合法 JSON，不要其他文字。"
                    ),
                }
            )

        try:
            response = client.chat.completions.create(
                model=config.LLM_MODEL,
                messages=messages,
                temperature=0.3,
                response_format={"type": "json_object"},
                **create_kwargs,
            )
        except Exception as exc:
            raise RuntimeError(
                f"大模型 API 调用失败：{exc}\n"
                f"请检查 .env 中的 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 是否正确。"
                f"如需离线演示，可设置 MOCK_MODE=true。"
            ) from exc

        content = response.choices[0].message.content or ""
        try:
            data = _extract_json(content)
            return schema.model_validate(data)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = exc

    raise RuntimeError(f"大模型输出解析失败（已重试 {max_retries} 次）：{last_error}")
