"""Local UI fixtures only. Use verify_android_backend.py separately for real login and role checks."""
import argparse
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "backend/app/web"
SITE = ROOT / "website"
PORTALS = {"/admin": "admin-dashboard.html", "/user": "user-dashboard.html", "/shop": "dashboard.html"}


class LocalPages(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        route = urlsplit(path).path
        if route in PORTALS:
            return str(WEB / PORTALS[route])
        if route.startswith("/portal-assets/"):
            return str(WEB / Path(route).name)
        return super().translate_path(path)

    def log_message(self, *args):
        pass


def fixture(route):
    path = urlsplit(route.request.url)
    if not path.path.startswith("/api/"):
        return route.continue_()
    if path.path.endswith("/auth/me"):
        return route.fulfill(json={"id":"fixture-buyer","email": "buyer@example.test", "role": "buyer"})
    if path.path.endswith("/shop/guests"):
        return route.fulfill(json={"plan":"Pro","expires":"2030-01-01T00:00:00Z","available":99,
                                   "reserved":1,"used":0,"open":[]})
    if path.path.endswith("/shop/profile"):
        return route.fulfill(json={"shop": {"name": "Sample shop", "status": "APPROVED"}})
    if path.path.endswith("/reports"):
        offset = int(parse_qs(path.query).get("offset", ["0"])[0])
        return route.fulfill(json=[
            {"id": str(i), "payload": {"device": {"model": f"Model {i}"}}, "status": "VALID"}
            for i in range(offset, min(offset + 100, 101))
        ])
    if path.path.endswith("/account/inspections"):
        if path.query and "q=sample" in path.query:
            return route.fulfill(json=[{"id": "sample", "model": "Example phone", "status": "PAUSED"}])
        return route.fulfill(json=[])
    if path.path.endswith("/account/inspections/sample"):
        return route.fulfill(json={"model": "Example phone", "status": "PAUSED", "checks": [
            {"id": f"check.{i}", "title": f"Check {i}", "status": "NOT_TESTED"} for i in range(6)
        ]})
    return route.fulfill(status=401, json={"detail": "Sign in"})


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def verify(browser, origin, output, apk):
    page = browser.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", fixture)
    page.goto(origin)
    link = page.get_by_role("link", name="Download Android APK")
    expect(link).to_have_attribute("href", "https://github.com/ahmadalihamza/phone-Proof/releases/download/direct-1.0.1/app-direct.apk")
    expect(page.get_by_text("Direct 1.0.1 · 67.3 MiB · Android 10+", exact=True)).to_be_visible()
    digest = re.search(r"[0-9A-F]{64}", page.content())[0]
    if apk:
        assert sha256(apk.read_bytes()).hexdigest().upper() == digest
    for width in (1360, 320, 390):
        page.set_viewport_size({"width": width, "height": 850})
        fit(page)
        page.screenshot(path=output / f"landing-{width}.png", full_page=True)
    page.get_by_role("link", name="How to install and verify").click()
    expect(page.locator("#install summary")).to_be_focused()
    for section in page.locator("details").all():
        section.evaluate("node => node.open = true")
    fit(page)
    page.goto(origin + "/user#reports")
    expect(page.get_by_text("Model 0", exact=True)).to_be_visible()
    fit(page)
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.get_by_text("Model 100", exact=True)).to_be_visible()
    page.get_by_role("link", name="Skip to content").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#work")).to_be_focused()
    expect(page.get_by_text("Model 100", exact=True)).to_be_visible()
    page.get_by_role("link", name="My inspections").click()
    expect(page.get_by_text("No matching inspections.")).to_be_visible()
    page.locator("input[name=q]").fill("sample")
    page.get_by_role("button", name="Filter", exact=True).click()
    page.get_by_role("button", name="Open", exact=True).click()
    page.get_by_label("Find a check").fill("check.3")
    expect(page.get_by_role("dialog").locator("tbody tr")).to_have_count(1)
    expect(page.get_by_text("Not tested", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    # Chromium consumes Escape to clear a populated search input first.
    expect(page.get_by_label("Find a check")).to_have_value("")
    expect(page.get_by_role("dialog").locator("tbody tr")).to_have_count(6)
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden()
    page.get_by_role("button", name="Clear filters").click()
    expect(page.locator("input[name=q]")).to_have_value("")
    # Local interception only. No provider checkout URL or external navigation.
    orders = []
    plans = [dict(provider="creem_live", id=key, name=name, price=price, currency="USD",
                  report_limit=limit, period_days=30, checkout_available=True)
             for key,name,price,limit in [("creem-pro-30d-live-v1","Pro","5.42",100),
                                          ("creem-pro-plus-30d-live-v1","Pro Plus","7.23",150)]]

    def billing_route(route):
        path=urlsplit(route.request.url).path.split("/api/v1/")[1]
        if path=="payments/create":
            orders.append(route.request.post_data_json)
            return route.fulfill(json={"status":"PENDING","id":"fixture-order"})
        if path=="subscriptions/current":
            return route.fulfill(body="null",content_type="application/json")
        data={"transactions":[],"subscriptions/history":[],"billing/entitlements":{"source":"free","remaining":1},
              "plans":{"providers":["creem_live"],"plans":plans},"credits/offers":{"offers":[]},
              "credits/wallet":{"balance":0,"entries":[]}}
        if path in data:
            return route.fulfill(json=data[path])
        return route.fallback()

    page.route("**/api/v1/**",billing_route)
    for index, plan in enumerate(plans):
        page.goto(origin+"/user#billing")
        pay=page.get_by_role("button",name="Pay with Creem",exact=True)
        expect(pay).to_have_count(2)
        fit(page)
        pay.nth(index).click()
        dialog=page.get_by_role("dialog")
        expect(dialog).to_contain_text("USD "+plan["price"])
        expect(dialog).to_contain_text("No automatic renewal.")
        page.keyboard.press("Escape")
        assert len(orders)==index
        pay.nth(index).click()
        dialog.get_by_role("button",name="Confirm purchase").click()
        expect(page).to_have_url(origin+"/user#payments")
        assert orders[index]["provider"]=="creem_live" and orders[index]["plan_id"]==plan["id"]
        assert set(orders[index])=={"provider","plan_id","idempotency_key"}
        expect(page.get_by_text("No payment transactions yet.")).to_be_visible()
    page.unroute("**/api/v1/**",billing_route)
    print("PASS isolated prepaid Pro and Pro Plus confirmations, cancellation and pending return")
    page.goto(origin + "/shop#invite")
    expect(page.get_by_role("button", name="Create guest QR")).to_be_enabled()
    expect(page.get_by_role("button", name="Create invitation")).to_be_visible()
    fit(page)
    page.goto(origin + "/admin")
    expect(page.get_by_role("heading", name="Administrator access required")).to_be_visible()
    fit(page)
    page.evaluate("location.hash = 'users'")
    expect(page.get_by_role("heading", name="Administrator access required")).to_be_visible()
    page.route("**/api/v1/auth/me", lambda route: route.abort(), times=1)
    page.goto(origin + "/shop#invite")
    expect(page.get_by_role("heading", name="Connection problem")).to_be_visible()
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_role("heading", name="New inspection", exact=True)).to_be_visible()
    assert not errors, errors
    print("PASS landing, keyboard, narrow layouts, reports, filters, shop invitation and role-denial UI fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser-channel", default="chrome")
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "output/astra/web")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(LocalPages, directory=str(SITE))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as playwright:
                chrome = playwright.chromium.launch(channel=args.browser_channel)
                verify(chrome, f"http://127.0.0.1:{server.server_port}", args.output, args.apk)
                chrome.close()
        finally:
            server.shutdown()
