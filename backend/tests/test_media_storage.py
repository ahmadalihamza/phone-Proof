"""Sanitized media uses one bounded object policy on local disk and S3."""
import io

import numpy as np
import pytest
import cv2
import piexif

from app import media
from app.config import settings


@pytest.mark.parametrize("host,b2", [
    ("s3.us-east-005.backblazeb2.com", True),
    ("s3.us-east-005.backblazeb2.com.example.org", False),
    ("s3.amazonaws.com", False),
])
def test_probe_and_media_use_matching_transport(monkeypatch, host, b2):
    import boto3
    from app import readiness

    monkeypatch.setattr(settings, "s3_endpoint", "https://" + host)
    monkeypatch.setattr(boto3, "client", lambda service, **kw: kw["config"])
    normal, probe = media.storage_client(), readiness.s3_client()
    for config in (normal, probe):
        assert config.request_checksum_calculation == ("when_required" if b2 else None)
    assert probe.read_timeout == probe.connect_timeout == 1
    assert probe.retries == {"max_attempts": 0}
    assert normal.read_timeout > probe.read_timeout


def test_expanded_sanitized_image_round_trips_s3_without_truncation(monkeypatch):
    image = np.random.default_rng(17).integers(0, 256, (4800, 4900, 3), dtype=np.uint8)
    incoming = io.BytesIO(cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY,40])[1].tobytes())
    assert len(incoming.getvalue()) <= media.MAX_BYTES
    sanitized, quality, _ = media.quality_check(incoming.getvalue())
    assert quality['accepted'], quality
    assert media.MAX_BYTES < len(sanitized) <= media.MAX_STORED_BYTES
    objects = {}
    bodies = []
    class ObjectStore:
        def put_object(self, **kwargs):
            objects[kwargs['Key']] = kwargs['Body']
        def get_object(self, **kwargs):
            body = io.BytesIO(objects[kwargs['Key']])
            bodies.append(body)
            return {'Body': body, 'ContentLength': len(objects[kwargs['Key']])}
    monkeypatch.setattr(settings, 's3_bucket', 'synthetic-private-bucket')
    monkeypatch.setattr(media, 'storage_client', ObjectStore)
    media.store_object('fixture.jpg', sanitized)
    restored = media.read_object('fixture.jpg')
    assert restored == sanitized
    assert bodies[0].closed
    assert cv2.imdecode(np.frombuffer(restored, np.uint8), cv2.IMREAD_COLOR).shape == (4800,4900,3)
    assert not any(piexif.load(restored).values())
    assert b'Exif\x00\x00' not in restored



@pytest.mark.parametrize('declared_length', [None, 129])
def test_oversized_s3_object_is_rejected_and_body_closed(monkeypatch, declared_length):
    body = io.BytesIO(b'x' * 129)
    class ObjectStore:
        def get_object(self, **kwargs):
            return {'Body': body, **({'ContentLength': declared_length} if declared_length else {})}
    monkeypatch.setattr(settings, 's3_bucket', 'synthetic-private-bucket')
    monkeypatch.setattr(media, 'MAX_STORED_BYTES', 128)
    monkeypatch.setattr(media, 'storage_client', ObjectStore)
    with pytest.raises(ValueError, match='Stored image exceeds'):
        media.read_object('fixture.jpg')
    assert body.closed


def test_s3_body_closes_on_read_failure(monkeypatch):
    class FailedBody(io.BytesIO):
        def read(self, *args):
            raise OSError('Synthetic storage failure')
    body = FailedBody()
    class ObjectStore:
        def get_object(self, **kwargs):
            return {'Body': body}
    monkeypatch.setattr(settings, 's3_bucket', 'synthetic-private-bucket')
    monkeypatch.setattr(media, 'storage_client', ObjectStore)
    with pytest.raises(OSError):
        media.read_object('fixture.jpg')
    assert body.closed


def test_local_reads_and_sanitization_obey_stored_object_bound(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, 's3_bucket', '')
    monkeypatch.setattr(settings, 'media_dir', str(tmp_path))
    monkeypatch.setattr(media, 'MAX_STORED_BYTES', 128)
    with pytest.raises(ValueError, match='Stored image exceeds'):
        media.store_object('oversized.jpg', b'x' * 129)
    (tmp_path / 'legacy.jpg').write_bytes(b'x' * 129)
    with pytest.raises(ValueError, match='Stored image exceeds'):
        media.read_object('legacy.jpg')
    raw = io.BytesIO(cv2.imencode('.jpg',np.full((800,800,3),128,np.uint8))[1].tobytes())
    with pytest.raises(ValueError, match='Sanitized image exceeds'):
        media.quality_check(raw.getvalue())
