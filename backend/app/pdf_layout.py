"""Compile static templates. Report fields are data only, never Typst source."""
import json
from pathlib import Path
from threading import BoundedSemaphore

import typst

TEMPLATES = Path(__file__).parent / "templates"
# Bound native layout memory on the single free API instance.
_LAYOUT = BoundedSemaphore(1)


def render(blocks, title, reference, qr=b''):
    data = json.dumps(dict(blocks=blocks, title=title, reference=reference, qr=list(qr)),
                      ensure_ascii=False, allow_nan=False)
    with _LAYOUT:
        return typst.compile(str(TEMPLATES / 'report.typ'), root=str(TEMPLATES),
                             sys_inputs={'document': data}, ignore_system_fonts=True, timestamp=0)
