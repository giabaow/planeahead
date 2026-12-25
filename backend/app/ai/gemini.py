"""Minimal Gemini client: one structured-output call, no SDK.

The model only ever returns JSON that matches a schema we give it. Callers validate
every field in code before using it ("the AI fills in fields, code checks them").

Privacy: nothing sent here is logged or stored. Callers redact what they can first.
"""

from __future__ import annotations

import base64
import json

import httpx

API = "https://generativelanguage.googleapis.com/v1beta"


class AIUnavailable(Exception):
    """The model can't be reached or gave no usable answer. Fall back to commands."""


class Gemini:
    # The model usually answers in ~1 s but now and then hangs: give up early and retry once.
    TIMEOUT_S = 8
    ATTEMPTS = 2

    def __init__(self, api_key: str, model: str, transport: httpx.AsyncBaseTransport | None = None):
        self.model = model
        self.client = httpx.AsyncClient(base_url=API, headers={"x-goog-api-key": api_key},
                                        timeout=self.TIMEOUT_S, transport=transport)

    async def extract(self, instruction: str, schema: dict, text: str | None = None,
                      image: bytes | None = None, image_mime: str = "image/jpeg") -> dict:
        parts: list[dict] = []
        if image is not None:
            parts.append({"inline_data": {"mime_type": image_mime,
                                          "data": base64.b64encode(image).decode()}})
        if text:
            parts.append({"text": text})
        body = {
            "system_instruction": {"parts": [{"text": instruction}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                                 "temperature": 0},
        }
        try:
            for attempt in range(self.ATTEMPTS):
                try:
                    r = await self.client.post(f"/models/{self.model}:generateContent", json=body)
                except httpx.TimeoutException:
                    if attempt + 1 == self.ATTEMPTS:
                        raise
                    continue
                if r.status_code in (500, 503) and attempt + 1 < self.ATTEMPTS:
                    continue  # overloaded: one quick retry
                break
            r.raise_for_status()
            out = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(out)
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            # Never include the request (it may hold the key or user text) in the error.
            status = getattr(getattr(e, "response", None), "status_code", None)
            raise AIUnavailable(f"{type(e).__name__}{f' HTTP {status}' if status else ''}") from None
        if not isinstance(data, dict):
            raise AIUnavailable("not an object")
        return data

    async def aclose(self) -> None:
        await self.client.aclose()
