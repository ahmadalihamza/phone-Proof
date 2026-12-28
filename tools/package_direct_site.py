"""Create a Pages upload. Only package the reviewed release pinned by index.html."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "website"
FILES = "index.html _headers _worker.js _routes.json mark.svg touch.svg site.js site.css robots.txt sitemap.xml".split()


def package(apk, output):
    html = (SITE / "index.html").read_text(encoding="utf-8")
    version = re.search(r'/direct-([0-9.]+)/app-direct.apk', html)[1]
    expected = re.search(r'<code>([A-F0-9]{64})</code>', html)[1]
    data = apk.read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != expected:
        raise ValueError("APK is different from the reviewed website checksum")
    chunk = 4 * 1024 * 1024
    prefix = f"apk/{version}/"
    hashes = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(SITE / name, name)
        for start in range(0, len(data), chunk):
            part = data[start:start+chunk]
            archive.writestr(f"{prefix}{len(hashes)}.bin", part)
            hashes.append(hashlib.sha256(part).hexdigest())
        archive.writestr(prefix+"parts.json", json.dumps(hashes))
    print(f"Direct {version}, {len(hashes)} verified parts, {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("apk", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.apk, args.output)
