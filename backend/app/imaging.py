"""Bounded upload decoding and metadata-free output for evidence and payment proofs."""
import io
import struct

import cv2
import imagesize
import numpy as np
import qrcode


def decode(raw, limit=24_000_000):
    if not (raw.startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n'))
            or raw.startswith(b'RIFF') and raw[8:12] == b'WEBP'):
        raise ValueError('Unsupported image format')
    try:
        info = imagesize.get_info(io.BytesIO(raw), dpi=False, channels=False, colors=False,
                                  exif_rotation=False)
        if min(info.width, info.height) < 1 or info.width * info.height > limit:
            raise ValueError('Invalid or oversized image')
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        if img is None or img.shape[:2] != (info.height, info.width):
            raise ValueError('Image dimensions do not match')
        if info.rotation in (5, 6, 7, 8):
            img = cv2.transpose(img)
        flip = {2: 1, 3: -1, 4: 0, 6: 1, 7: -1, 8: 0}.get(info.rotation)
        return cv2.flip(img, flip) if flip is not None else img
    except (cv2.error, OSError, IndexError, OverflowError, struct.error, EOFError) as exc:
        raise ValueError('Invalid or unsafe image') from exc


def thumbnail(img, bound):
    height, width = img.shape[:2]
    scale = bound / max(width, height)
    if scale >= 1:
        return img
    return cv2.resize(img, (max(1, round(width*scale)), max(1, round(height*scale))),
                      interpolation=cv2.INTER_AREA)


def jpeg(img, quality):
    ok, data = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError('Image encoding failed')
    return data.tobytes()


def qr_png(value, box=10, border=4):
    qr = qrcode.QRCode(border=border, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(value)
    matrix = np.where(qr.get_matrix(), 0, 255).astype(np.uint8)
    ok, data = cv2.imencode('.png', matrix.repeat(box, 0).repeat(box, 1))
    if not ok:
        raise ValueError('QR encoding failed')
    return data.tobytes()
