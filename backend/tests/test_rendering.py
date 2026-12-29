import io

import cv2
import numpy as np
import piexif
import pytest
from pypdf import PdfReader

from app.imaging import decode, jpeg
from app.pdf_layout import render


@pytest.mark.parametrize("suffix", [".png", ".webp", ".jpg"])
def test_bounded_decoding(suffix, monkeypatch):
    raw = cv2.imencode(suffix, np.zeros((16, 30, 3), np.uint8))[1].tobytes()
    assert decode(raw).shape == (16, 30, 3)
    monkeypatch.setattr(cv2, "imdecode", lambda *_: pytest.fail("Decoded oversized upload"))
    with pytest.raises(ValueError):
        decode(raw, 479)


def test_rotated_jpeg():
    raw = jpeg(np.zeros((16, 30, 3), np.uint8), 85)
    out = io.BytesIO()
    piexif.insert(piexif.dump({"0th": {piexif.ImageIFD.Orientation: 6}}), raw, out)
    assert decode(out.getvalue()).shape == (30, 16, 3)


def test_report_does_not_execute_customer_markup():
    pdf = render([("BodyText", "#panic(123)")], "Report", "fixture")
    assert "#panic(123)" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
