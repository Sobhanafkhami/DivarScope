"""Robots.txt compliance, conservative rate limiting, and upstream restriction detection."""

from __future__ import annotations

import asyncio
import re
import urllib.parse
import urllib.robotparser
from typing import Optional

from backend.app.crawler.adapters.base import AccessRestrictedError

_CAPTCHA_OR_BLOCK_MARKERS = (
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "just a moment",
    "attention required! | cloudflare",
    "captcha-challenge",
    "access denied",
    "verify you are human",
)

_SSR_UNAUTH_RE = re.compile(r'"hasSSRUnauthorizedError"\s*:\s*true', re.IGNORECASE)


def encode_safe_url(url: str) -> str:
    """Percent-encode non-ASCII path segments cleanly without double-encoding."""
    parsed = urllib.parse.urlsplit(url)
    unquoted_path = urllib.parse.unquote(parsed.path)
    encoded_path = urllib.parse.quote(unquoted_path, safe="/:@!$&'()*+,;=")
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, encoded_path, parsed.query, parsed.fragment)
    )


def inspect_response_for_restriction(
    status_code: int, body: str, url: str = ""
) -> None:
    """Immediately raise AccessRestrictedError when an upstream source blocks or challenges requests."""
    if status_code in (401, 403, 429):
        raise AccessRestrictedError(
            f"Access restricted by upstream server (HTTP {status_code}) for {url}."
        )
    lower = body.lower() if body else ""
    for marker in _CAPTCHA_OR_BLOCK_MARKERS:
        if marker in lower:
            raise AccessRestrictedError(
                f"Anti-bot / CAPTCHA marker '{marker}' detected at {url}; stopping source immediately."
            )
    if _SSR_UNAUTH_RE.search(body or ""):
        raise AccessRestrictedError(
            f"Upstream SSR returned hasSSRUnauthorizedError=true at {url}; stopping source immediately."
        )


class RobotsComplianceChecker:
    """Per-host robots.txt parser enforcing fail-closed compliance and custom guard paths."""

    def __init__(
        self,
        user_agent: str,
        *,
        explicit_disallow_prefixes: tuple[str, ...] = (),
        robots_text: Optional[str] = None,
    ) -> None:
        self.user_agent = user_agent
        self.explicit_disallow_prefixes = explicit_disallow_prefixes
        self._parser = urllib.robotparser.RobotFileParser()
        self._loaded = False
        if robots_text is not None:
            self.load_from_text(robots_text)

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load_from_text(self, robots_text: str) -> None:
        """Parse raw robots.txt lines."""
        self._parser.parse(robots_text.splitlines())
        self._loaded = True

    def is_allowed(self, url: str) -> bool:
        """Verify URL against loaded robots.txt rules and explicit disallow prefixes."""
        parsed = urllib.parse.urlsplit(url)
        path = urllib.parse.unquote(parsed.path)
        for prefix in self.explicit_disallow_prefixes:
            if path == prefix or path.startswith(prefix + "/"):
                return False

        if not self._loaded:
            # Fail closed until robots.txt rules are explicitly loaded
            return False

        return self._parser.can_fetch(self.user_agent, url) and self._parser.can_fetch("*", url)


class AsyncRateLimiter:
    """Conservative async rate limiter combining minimum request spacing with bounded concurrency."""

    def __init__(self, *, min_delay_sec: float = 2.5, max_concurrency: int = 1) -> None:
        self.min_delay_sec = max(0.0, float(min_delay_sec))
        self.max_concurrency = max(1, int(max_concurrency))
        self._semaphore = asyncio.Semaphore(self.max_concurrency)
        self._lock = asyncio.Lock()
        self._last_request_ts: float = 0.0

    async def acquire_slot(self, delay_sec: Optional[float] = None) -> None:
        """Wait until minimum inter-request delay has elapsed."""
        effective_delay = max(
            self.min_delay_sec,
            float(delay_sec) if delay_sec is not None else self.min_delay_sec,
        )
        if effective_delay <= 0:
            return
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            elapsed = now - self._last_request_ts
            if self._last_request_ts > 0 and elapsed < effective_delay:
                await asyncio.sleep(effective_delay - elapsed)
            self._last_request_ts = loop.time()

    @property
    def semaphore(self) -> asyncio.Semaphore:
        return self._semaphore
