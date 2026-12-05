import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from patchright.sync_api import sync_playwright

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

VENUE_URL = "https://in.bookmyshow.com/cinemas/chennai/rakki-cinemas-omr-kelambakkam/buytickets/RAKK/20261219"

# Matches non-regular screens only (excludes regular Dolby Atmos and generic MS-Infinity Vsn)
NON_REGULAR_RE = re.compile(r"\b(epiq|imax|dolby cinema|4dx|mx4d)\b", re.IGNORECASE)
TARGET_DATE_RE = re.compile(r"\bsat\s*19\s*dec\b", re.IGNORECASE)


def send_telegram(message: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": message}).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        print("Telegram status:", resp.status)


def extract_doomsday_blocks(page) -> list[str]:
    return page.evaluate(
        """() => {
            const timeRegex = /\\b\\d{1,2}:\\d{2}\\s*(am|pm)\\b/i;
            const blocks = new Set();
            const candidates = Array.from(document.querySelectorAll("a, h1, h2, h3, h4, span, div"));

            for (const el of candidates) {
                if (el.closest("footer")) continue;
                const ownText = (el.innerText || "").trim();
                if (!ownText || ownText.length > 120) continue;
                if (!ownText.toLowerCase().includes("doomsday")) continue;

                let node = el;
                for (let depth = 0; depth < 8 && node && node !== document.body; depth++) {
                    const text = (node.innerText || "").trim();
                    const lower = text.toLowerCase();

                    if (text.length > 4000 || lower.includes("know more about bookmyshow")) {
                        break;
                    }

                    const otherMovieLinks = Array.from(node.querySelectorAll('a[href*="/movies/"]')).filter(
                        (a) => !a.href.toLowerCase().includes("doomsday")
                    );
                    if (otherMovieLinks.length > 0) break;

                    if (timeRegex.test(text)) {
                        blocks.add(text);
                        break;
                    }
                    node = node.parentElement;
                }
            }
            return Array.from(blocks);
        }"""
    )


def main() -> None:
    if "--test" in sys.argv:
        send_telegram("Test alert: Patchright Rakki EPIQ (19 Dec) monitor is active.")
        return

    with tempfile.TemporaryDirectory() as profile_dir:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel="chrome",
                headless=False,
                no_viewport=True,
                locale="en-IN",
                timezone_id="Asia/Kolkata",
            )
            try:
                page = context.pages[0] if context.pages else context.new_page()
                response = page.goto(VENUE_URL, wait_until="domcontentloaded", timeout=45000)
                status = response.status if response else None
                page.wait_for_timeout(6000)

                # Give passive Cloudflare checks extra time to clear if needed
                if "just a moment" in page.title().lower():
                    page.wait_for_timeout(8000)

                final_url = page.url
                title = page.title()
                body_text = page.inner_text("body")
                lower_body = body_text.lower()

                if "rakki" not in lower_body:
                    snippet = " ".join(body_text.split())[:300]
                    print(
                        f"BLOCKED/UNEXPECTED | HTTP: {status} | Title: {title} | "
                        f"URL: {final_url} | Snippet: {snippet}"
                    )
                    return

                main_content = body_text.split("Know more about BookMyShow")[0]

                if "20261219" not in final_url or not TARGET_DATE_RE.search(main_content):
                    print(f"OK (page loaded cleanly). Sat 19 Dec is not open at Rakki Cinemas yet. URL: {final_url}")
                    return

                doomsday_blocks = extract_doomsday_blocks(page)
                if not doomsday_blocks:
                    print("OK: Sat 19 Dec is open at Rakki, but Avengers: Doomsday is not listed yet.")
                    return

                premium_matches = []
                for block in doomsday_blocks:
                    if NON_REGULAR_RE.search(block):
                        cleaned = " | ".join(line.strip() for line in block.splitlines() if line.strip())
                        premium_matches.append(cleaned[:300])

                if premium_matches:
                    details = "\n\n".join(premium_matches[:3])
                    send_telegram(
                        "EPIQ BOOKING OPEN! Avengers: Doomsday (non-regular screen) is live at Rakki Cinemas for Sat 19 Dec!\n\n"
                        f"{details}\n\n"
                        f"Book now: {VENUE_URL}"
                    )
                    print("ALERT SENT: Non-regular screen match found for Sat 19 Dec.")
                else:
                    print("Avengers: Doomsday is listed on Sat 19 Dec at Rakki, but only on regular screens so far. Ignored.")
            finally:
                context.close()


if __name__ == "__main__":
    main()
