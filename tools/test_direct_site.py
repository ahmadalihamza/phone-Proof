"""Exercise the final Pages ZIP on loopback, including same-length corruption."""
import argparse
import hashlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def verify(archive, apk):
    with TemporaryDirectory() as tmp, ZipFile(archive) as site, sync_playwright() as pw:
        site.extractall(tmp)
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=tmp))
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width":360, "height":780})
            page.goto(f"http://127.0.0.1:{server.server_port}")
            part = next(Path(tmp).glob("apk/*/0.bin"))
            clean = part.read_bytes()
            part.write_bytes(bytes([clean[0] ^ 1])+clean[1:])
            trigger = page.locator("#get-apk")
            trigger.click()
            expect(trigger).to_have_text("Retry download", timeout=30000)
            assert trigger.get_attribute("download") is None
            part.write_bytes(clean)
            trigger.click()
            expect(trigger).to_have_text("Save APK", timeout=90000)
            with page.expect_download() as saved:
                trigger.click()
            assert hashlib.sha256(saved.value.path().read_bytes()).digest() == hashlib.sha256(apk.read_bytes()).digest()
            print("PASS same-length corruption blocked, retry recovered, saved APK byte digest matched")
            browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("apk", type=Path)
    args = parser.parse_args()
    verify(args.archive, args.apk)
