import os
import urllib.parse
import urllib.request
from datetime import datetime
from playwright.sync_api import sync_playwright

URL = "https://terminvergabe.muelheim-ruhr.de/"
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "").strip()


def send_notification(message: str):
    print(f"[NOTIFY] {message}")
    if BOT_TOKEN and CHAT_ID:
        text = urllib.parse.quote(message)
        api_url = (
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            f"?chat_id={CHAT_ID}&text={text}"
        )
        urllib.request.urlopen(api_url, timeout=15)

    if NTFY_TOPIC:
        req = urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=message.encode("utf-8"),
            headers={"Title": "Muelheim Auslaenderamt Termin!", "Priority": "high"},
        )
        urllib.request.urlopen(req, timeout=15)


def run():
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="de-DE", permissions=[])
        page = context.new_page()

        try:
            page.goto(URL, timeout=30000)

            # Step 1: Ausländeramt
            page.get_by_text("Ausländeramt", exact=True).click()

            # Step 2: Studierende -> + Verlängerung Aufenthaltserlaubnis -> Weiter
            page.get_by_text("Studierende und Anerkennung der Berufsqualifikation").click()
            row = page.locator("tr, div.row, li").filter(
                has_text="Verlängerung Aufenthaltserlaubnis"
            ).first
            row.get_by_role("button", name="+").click()
            page.get_by_role("button", name="Weiter").click()

            # Modal "Hinweis": Tick all checkboxes -> OK
            modal = page.locator(".modal-content, [role='dialog']").filter(has_text="Hinweis")
            modal.wait_for(state="visible", timeout=10000)
            checkboxes = modal.locator("input[type='checkbox']")
            for i in range(checkboxes.count()):
                cb = checkboxes.nth(i)
                if not cb.is_checked():
                    cb.check(force=True)
            modal.get_by_role("button", name="OK").click()

            # Step 3: Standortauswahl -> Weiter
            page.get_by_text("Schritt 3").wait_for(state="visible", timeout=10000)
            page.get_by_role("button", name="Weiter").click()

            # Step 4: Check result
            page.get_by_text("Schritt 4").wait_for(state="visible", timeout=10000)
            body_text = page.inner_text("body")

            if "Kein freier Termin verfügbar" in body_text:
                print(f"[{now}] No slots available.")
            else:
                lines = [
                    line.strip()
                    for line in body_text.splitlines()
                    if any(
                        k in line
                        for k in ["2026", "2027", "Uhr", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]
                    )
                ]
                preview = " | ".join(lines[:6]) if lines else "Slots visible on Step 4!"
                send_notification(
                    f"TERMIN FREE in Mülheim ({now})!\n{preview}\nBook here: {URL}"
                )
        finally:
            browser.close()


if __name__ == "__main__":
    run()
