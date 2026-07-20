"""T2 real-browser transport — Playwright Chromium (same engine OpenClaw wraps).

Beats the site's bot-fingerprint WAF that 403s plain HTTP clients (verified: a real
browser gets 200 from the same IP that requests gets 403). Server-renders the data,
so we only wait for domcontentloaded and abort heavy sub-resources for speed.

Async pool: one Chromium, N concurrent pages, semaphore-bounded. Returns raw HTML for
the SAME deterministic parser used by T1. Fails closed (status carried through).
"""
from __future__ import annotations

import asyncio
import random

from playwright.async_api import async_playwright

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
BASE = "https://www.cigaraficionado.com/ratings/{id}/name/--"
_ABORT = {"image", "media", "font", "stylesheet"}


class BrowserPool:
    def __init__(self, size: int = 4, jitter=(0.1, 0.4)):
        self.size = size
        self.jitter = jitter

    async def __aenter__(self):
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        self._ctx = await self._browser.new_context(
            user_agent=UA, viewport={"width": 1280, "height": 900},
            locale="en-US")
        await self._ctx.route("**/*", self._route)
        self._pages = asyncio.Queue()
        for _ in range(self.size):
            self._pages.put_nowait(await self._ctx.new_page())
        return self

    async def __aexit__(self, *exc):
        try:
            await self._ctx.close(); await self._browser.close()
        finally:
            await self._pw.stop()

    @staticmethod
    async def _route(route):
        if route.request.resource_type in _ABORT:
            await route.abort()
        else:
            await route.continue_()

    async def fetch(self, rating_id: int) -> tuple[str, int, str]:
        """Navigate to a rating; return (url, status, html). status -1 on nav error."""
        url = BASE.format(id=rating_id)
        page = await self._pages.get()
        try:
            await asyncio.sleep(random.uniform(*self.jitter))  # polite
            resp = await page.goto(url, timeout=45000, wait_until="domcontentloaded")
            status = resp.status if resp else -1
            html = await page.content()
            return url, status, html
        except Exception:
            return url, -1, ""
        finally:
            self._pages.put_nowait(page)
