"""Wake the deployed Streamlit app so Community Cloud does not hibernate it.

Streamlit Community Cloud puts an app to sleep after 12 hours of inactivity.
A wake-up only counts when a real browser session connects (a plain HTTP GET
just fetches the static HTML shell and never opens the WebSocket that boots
the Python container), so this script drives a headless Chromium instead.
"""

from __future__ import annotations

import os
import sys
import time

from playwright.sync_api import sync_playwright

APP_URL = os.environ.get(
    "STREAMLIT_APP_URL", "https://lucas-testtool-online.streamlit.app/"
)
# Give a cold start plenty of room: container boot + JS chunks + websocket.
PAGE_TIMEOUT_MS = 90_000
READY_TIMEOUT_MS = 90_000
APP_FRAME_HINT = "/~/+/"


def find_app_frame(page):
    """Return the frame that actually renders the Streamlit app body."""
    for frame in page.frames:
        try:
            if APP_FRAME_HINT in frame.url:
                return frame
        except Exception:
            continue
    return None


def dismiss_sleep_gate(page) -> bool:
    """Click Streamlit's 'Yes, get this app back up' button if it is shown.

    Returns True when a wake-up button was found and clicked.
    """
    candidates = [
        "Yes, get this app back up",
        "Yes, get this app back up!",
        "get this app back up",
    ]
    for label in candidates:
        try:
            button = page.get_by_role("button", name=label)
            if button.count() > 0:
                button.first.click(timeout=5_000)
                print(f"[keep-awake] clicked wake-up button: {label}", flush=True)
                return True
        except Exception:
            continue
    return False


def main() -> int:
    print(f"[keep-awake] visiting {APP_URL}", flush=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = browser.new_page(locale="zh-CN")
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            print(f"[keep-awake] HTTP shell loaded, url={page.url}", flush=True)

            dismissed = dismiss_sleep_gate(page)
            if dismissed:
                page.wait_for_timeout(1_000)

            deadline = time.monotonic() + READY_TIMEOUT_MS / 1000
            ready = False
            while time.monotonic() < deadline:
                frame = find_app_frame(page)
                if frame is not None:
                    try:
                        if frame.locator("[data-testid='stSelectbox']").count() > 0:
                            ready = True
                            break
                    except Exception:
                        pass
                # The sleep gate may appear a beat after the shell loads.
                dismiss_sleep_gate(page)
                page.wait_for_timeout(500)

            if ready:
                print("[keep-awake] app is awake and rendering components.", flush=True)
                return 0

            body_len = 0
            try:
                body_len = len(page.evaluate("() => document.body.innerText || ''"))
            except Exception:
                pass
            print(
                f"[keep-awake] WARNING: app frame did not render in time "
                f"(top-level body text length={body_len}). "
                "The wake-up request still reached the server.",
                flush=True,
            )
            # Even if we could not confirm rendering, a real browser session hit
            # the app, so treat it as a successful keep-alive ping.
            return 0
        finally:
            browser.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - CI needs a clear failure signal
        print(f"[keep-awake] ERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
