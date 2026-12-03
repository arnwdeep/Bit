"""Playwright-based browser automation controller with confirmation gates."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote_plus

from bit.config.settings import BitSettings
from bit.security.emergency import EmergencyStopController
from bit.security.policy import ActionRisk, ConfirmationRequest, SecurityPolicy
from bit.utils.logging_setup import get_logger

logger = get_logger("tools.browser")


class BrowserController:
    """Thread-safe Playwright browser controller running on a dedicated worker thread."""

    def __init__(
        self,
        settings: BitSettings,
        security: SecurityPolicy,
        emergency_stop: EmergencyStopController,
    ) -> None:
        self._settings = settings
        self._security = security
        self._emergency = emergency_stop
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bit-browser")
        self._playwright: Any = None
        self._browser: Any = None
        self._page: Any = None
        self._emergency.register_abort_hook(self.abort_async)

    def _ensure_page(self) -> Any:
        self._emergency.check()
        if self._page is not None and not self._page.is_closed():
            return self._page

        from playwright.sync_api import sync_playwright

        if self._playwright is None:
            self._playwright = sync_playwright().start()
        if self._browser is None or not self._browser.is_connected():
            self._browser = self._playwright.chromium.launch(
                headless=self._settings.browser_headless
            )
        context = self._browser.new_context()
        self._page = context.new_page()
        self._page.set_default_timeout(15000)
        return self._page

    def _run_on_browser_thread(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        self._emergency.check()
        future = self._executor.submit(fn, *args, **kwargs)
        return future.result(timeout=45)

    def open_url(self, url: str) -> dict[str, Any]:
        """Navigate to a validated http/https URL."""
        safe_url = self._security.validate_url(url)

        def _op() -> dict[str, Any]:
            page = self._ensure_page()
            page.goto(safe_url, wait_until="domcontentloaded")
            title = page.title()
            logger.info("Browser opened URL: %s (%s)", safe_url, title)
            return {"url": page.url, "title": title}

        return self._run_on_browser_thread(_op)

    def search(self, query: str) -> dict[str, Any]:
        """Search the web and extract top visible search results."""
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("Search query cannot be empty.")
        search_url = f"{self._settings.browser_default_search_engine}{quote_plus(clean_query)}"
        safe_url = self._security.validate_url(search_url)

        def _op() -> dict[str, Any]:
            page = self._ensure_page()
            page.goto(safe_url, wait_until="domcontentloaded")
            page.wait_for_timeout(1200)
            results = page.evaluate(
                """() => {
                    const out = [];
                    const links = document.querySelectorAll('a[data-testid="result-title-a"], .result__a, h3 a');
                    for (const el of links) {
                        const title = (el.innerText || '').trim();
                        const href = el.href || '';
                        if (title && href && !href.startsWith('javascript:')) {
                            out.push({ title, url: href });
                        }
                        if (out.length >= 5) break;
                    }
                    return out;
                }"""
            )
            logger.info("Web search completed for '%s' (%d results)", clean_query, len(results))
            return {
                "query": clean_query,
                "url": page.url,
                "title": page.title(),
                "results": results,
            }

        return self._run_on_browser_thread(_op)

    def extract_info(self, url: str | None = None) -> dict[str, Any]:
        """Extract title, URL, headings, and readable text from a page."""
        safe_url = self._security.validate_url(url) if url else None

        def _op() -> dict[str, Any]:
            page = self._ensure_page()
            if safe_url:
                page.goto(safe_url, wait_until="domcontentloaded")
            extracted = page.evaluate(
                """() => {
                    const headings = Array.from(document.querySelectorAll('h1, h2'))
                        .slice(0, 8)
                        .map(h => (h.innerText || '').trim())
                        .filter(Boolean);
                    const bodyText = (document.body ? document.body.innerText : '')
                        .replace(/\\s+/g, ' ')
                        .trim()
                        .slice(0, 2500);
                    return { headings, text: bodyText };
                }"""
            )
            return {
                "url": page.url,
                "title": page.title(),
                "headings": extracted.get("headings", []),
                "summary_text": extracted.get("text", ""),
            }

        return self._run_on_browser_thread(_op)

    def fill_form(
        self,
        fields: dict[str, str],
        submit: bool = False,
        url: str | None = None,
    ) -> dict[str, Any]:
        """Fill web form fields with user approval; submission requires explicit high-risk confirmation."""
        self._emergency.check()
        safe_url = self._security.validate_url(url) if url else None

        action_name = "browser_submit" if submit else "browser_fill_form"
        risk = ActionRisk.HIGH if submit else ActionRisk.MEDIUM
        field_summary = ", ".join(f"{k}={str(v)[:20]}" for k, v in fields.items())
        req = ConfirmationRequest(
            action_name=action_name,
            summary=(
                "Approve filling and SUBMITTING web form?"
                if submit
                else "Approve filling web form fields?"
            ),
            details=f"URL: {safe_url or 'Current page'}\nFields: {field_summary}",
            risk=risk,
            parameters={"url": safe_url or "", "fields": list(fields.keys()), "submit": submit},
        )
        if not self._security.request_confirmation(req):
            return {"filled": 0, "submitted": False, "cancelled": True}

        def _op() -> dict[str, Any]:
            page = self._ensure_page()
            if safe_url:
                page.goto(safe_url, wait_until="domcontentloaded")
            filled_count = 0
            for selector_or_label, value in fields.items():
                self._emergency.check()
                filled = False
                for locator in (
                    page.locator(selector_or_label),
                    page.get_by_label(selector_or_label),
                    page.get_by_placeholder(selector_or_label),
                ):
                    try:
                        if locator.count() > 0:
                            locator.first.fill(str(value))
                            filled = True
                            break
                    except Exception:
                        continue
                if filled:
                    filled_count += 1

            submitted = False
            if submit:
                submit_loc = page.locator("button[type='submit'], input[type='submit']")
                if submit_loc.count() > 0:
                    submit_loc.first.click()
                    submitted = True
            return {
                "url": page.url,
                "filled": filled_count,
                "submitted": submitted,
                "cancelled": False,
            }

        return self._run_on_browser_thread(_op)

    def abort_async(self) -> None:
        """Called by EmergencyStopController to close active browser session safely."""
        try:
            self._executor.submit(self._close_sync)
        except Exception:
            pass

    def _close_sync(self) -> None:
        for obj_name in ("_page", "_browser"):
            obj = getattr(self, obj_name, None)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
                setattr(self, obj_name, None)
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    def close(self) -> None:
        """Shutdown Playwright resources cleanly."""
        self._emergency.unregister_abort_hook(self.abort_async)
        try:
            self._executor.submit(self._close_sync).result(timeout=5)
        except Exception:
            pass
        self._executor.shutdown(wait=False)
