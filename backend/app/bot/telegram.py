"""Minimal Telegram Bot API client (long polling). No extra dependency: httpx only."""

from __future__ import annotations

import httpx


class Telegram:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None):
        self.client = httpx.AsyncClient(base_url=f"https://api.telegram.org/bot{token}/",
                                        timeout=60, transport=transport)
        self.offset = 0

    async def get_updates(self, timeout: int = 30) -> list[dict]:
        r = await self.client.get("getUpdates", params={
            "offset": self.offset, "timeout": timeout, "allowed_updates": '["message"]'})
        r.raise_for_status()
        updates = r.json().get("result", [])
        if updates:
            self.offset = updates[-1]["update_id"] + 1
        return updates

    async def send(self, chat_id: int, text: str) -> None:
        r = await self.client.post("sendMessage", json={
            "chat_id": chat_id, "text": text, "disable_web_page_preview": True})
        r.raise_for_status()

    async def aclose(self) -> None:
        await self.client.aclose()
