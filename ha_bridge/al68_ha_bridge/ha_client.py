"""Direct Home Assistant WebSocket + REST API client (Long-Lived Access Token)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

LOGGER = logging.getLogger(__name__)


class HomeAssistantClient:
    """Persistent WebSocket command/event client + REST service caller for Home Assistant."""

    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        verify_ssl: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._verify_ssl = verify_ssl
        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._ws_lock = asyncio.Lock()
        self._msg_id = 0
        self._event_handlers: dict[str, Callable[[dict[str, Any]], Awaitable[None]]] = {}
        self._on_connect: Callable[[], Awaitable[None]] | None = None

    @property
    def ws_url(self) -> str:
        if self._base_url.startswith("https://"):
            return "wss://" + self._base_url[len("https://") :] + "/api/websocket"
        if self._base_url.startswith("http://"):
            return "ws://" + self._base_url[len("http://") :] + "/api/websocket"
        return f"ws://{self._base_url}/api/websocket"

    @property
    def ws_connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    def on_event(self, event_type: str, handler: Callable[[dict[str, Any]], Awaitable[None]]) -> None:
        self._event_handlers[event_type] = handler

    def on_connect(self, handler: Callable[[], Awaitable[None]]) -> None:
        self._on_connect = handler

    async def start(self) -> None:
        connector = aiohttp.TCPConnector(ssl=self._verify_ssl)
        self._session = aiohttp.ClientSession(
            connector=connector,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            timeout=aiohttp.ClientTimeout(total=10),
        )

    async def close(self) -> None:
        if self._ws and not self._ws.closed:
            await self._ws.close()
        if self._session and not self._session.closed:
            await self._session.close()

    def _next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    async def send_ws_command(self, msg_type: str, **payload: Any) -> bool:
        """Send an authenticated WebSocket command to the yunzii_al68 HA integration."""
        async with self._ws_lock:
            if not self.ws_connected or self._ws is None:
                return False
            msg = {"id": self._next_id(), "type": msg_type, **payload}
            try:
                await self._ws.send_json(msg)
                return True
            except Exception as exc:
                LOGGER.warning("Failed sending WS command %s: %s", msg_type, exc)
                return False

    async def call_service(
        self, domain: str, service: str, data: dict[str, Any] | None = None
    ) -> None:
        assert self._session is not None
        url = f"{self._base_url}/api/services/{domain}/{service}"
        async with self._session.post(url, json=data or {}) as resp:
            if resp.status >= 400:
                body = await resp.text()
                LOGGER.warning("HA service %s.%s failed (%s): %s", domain, service, resp.status, body)

    async def fire_event(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        assert self._session is not None
        url = f"{self._base_url}/api/events/{event_type}"
        async with self._session.post(url, json=data or {}) as resp:
            if resp.status >= 400:
                body = await resp.text()
                LOGGER.warning("HA event %s failed (%s): %s", event_type, resp.status, body)

    async def run_websocket(self, stop_event: asyncio.Event) -> None:
        """Maintain persistent HA WebSocket connection and dispatch subscribed events."""
        assert self._session is not None
        backoff = 2.0
        while not stop_event.is_set():
            try:
                async with self._session.ws_connect(self.ws_url, heartbeat=30.0) as ws:
                    self._ws = ws
                    hello = await ws.receive_json()
                    if hello.get("type") != "auth_required":
                        raise RuntimeError(f"Unexpected HA WS greeting: {hello}")

                    await ws.send_json({"type": "auth", "access_token": self._token})
                    auth_resp = await ws.receive_json()
                    if auth_resp.get("type") != "auth_ok":
                        raise RuntimeError(f"HA WebSocket authentication failed: {auth_resp}")

                    LOGGER.info("Connected to Home Assistant WebSocket (%s)", self.ws_url)
                    backoff = 2.0

                    for event_type in self._event_handlers:
                        await ws.send_json(
                            {
                                "id": self._next_id(),
                                "type": "subscribe_events",
                                "event_type": event_type,
                            }
                        )

                    if self._on_connect is not None:
                        asyncio.create_task(self._safe_connect_cb())

                    async for msg in ws:
                        if stop_event.is_set():
                            break
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            payload = msg.json()
                            if payload.get("type") == "event":
                                ev = payload.get("event", {})
                                ev_type = ev.get("event_type")
                                handler = self._event_handlers.get(ev_type)
                                if handler:
                                    asyncio.create_task(
                                        self._safe_event(handler, ev_type, ev.get("data") or {})
                                    )
                            elif payload.get("type") == "result" and not payload.get("success", True):
                                err = payload.get("error") or {}
                                LOGGER.warning(
                                    "HA WS command failed (%s): %s",
                                    err.get("code"),
                                    err.get("message"),
                                )
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOGGER.warning("HA WebSocket disconnected (%s); reconnecting in %.0fs", exc, backoff)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 2.0, 60.0)
            finally:
                self._ws = None

    async def _safe_connect_cb(self) -> None:
        assert self._on_connect is not None
        try:
            await self._on_connect()
        except Exception:
            LOGGER.exception("Failed running on_connect callback")

    async def _safe_event(
        self,
        handler: Callable[[dict[str, Any]], Awaitable[None]],
        ev_type: str,
        data: dict[str, Any],
    ) -> None:
        try:
            await handler(data)
        except Exception:
            LOGGER.exception("Failed handling HA event %s (%s)", ev_type, data)
