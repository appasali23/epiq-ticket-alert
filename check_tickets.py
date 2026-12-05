import os
import sys
import urllib.parse
import urllib.request
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

VENUE_URL = "https://in.bookmyshow.com/cinemas/chennai/rakki-cinemas-omr-kelambakkam/buytickets/RAKK/20261219"
MOVIE_URL = "https://in.bookmyshow.com/movies/chennai/avengers-doomsday/buytickets/ET00526312/20261219"


def send_telegram(message: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": message}).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        print("Telegram status:", resp.status)


def main() -> None:
    if "--test" in sys.argv:
        send_telegram("Test alert: Your Avengers Doomsday Rakki EPIQ bot is working.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        page = context.new_page()

        # Check 1: Rakki Cinemas page specifically for Dec 19, 2026
        page.goto(VENUE_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4000)
        final_venue_url = page.url
        venue_text = page.inner_text("body").lower()

        if "attention required" in venue_text or "just a moment" in venue_text:
            print("BLOCKED: Cloudflare challenged Check 1 (Venue URL).")
        else:
            # Cut off footer so "Movies Now Showing" does not cause false alerts
            main_content = venue_text.split("know more about bookmyshow")[0]
            if "20261219" in final_venue_url and "doomsday" in main_content and "epiq" in main_content:
                send_telegram(
                    "BOOKING OPEN! Avengers: Doomsday (EPIQ) is live at Rakki Cinemas for 19 Dec!\n\n"
                    f"Book now: {VENUE_URL}"
                )
                browser.close()
                return
            print(f"Venue check complete. Loaded URL: {final_venue_url} | Not open yet.")

        # Check 2: Avengers Doomsday Chennai Dec 19 showtimes list
        page.goto(MOVIE_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4000)
        final_movie_url = page.url
        movie_text = page.inner_text("body").lower()

        if "attention required" in movie_text or "just a moment" in movie_text:
            print("BLOCKED: Cloudflare challenged Check 2 (Movie URL).")
        else:
            main_content = movie_text.split("know more about bookmyshow")[0]
            if "20261219" in final_movie_url and "rakki" in main_content:
                send_telegram(
                    "BOOKING OPEN! Rakki Cinemas is now listed for Avengers: Doomsday on 19 Dec!\n\n"
                    f"Book now: {VENUE_URL}"
                )
                browser.close()
                return
            print(f"Movie check complete. Loaded URL: {final_movie_url} | Rakki not listed yet.")

        browser.close()


if __name__ == "__main__":
    main()
