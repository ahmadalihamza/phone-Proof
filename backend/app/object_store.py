"""Use the same S3 transport policy for media and readiness probes."""
from urllib.parse import urlsplit

from .config import settings


def client(*, probe=False):
    import boto3
    from botocore.config import Config

    options = {}
    if probe:
        options.update(connect_timeout=1, read_timeout=1, retries={"max_attempts": 0})
    host = urlsplit(settings.s3_endpoint).hostname or ""
    if host.endswith(".backblazeb2.com"):
        # Match our B2 encrypted round-trip check. Other providers keep SDK defaults.
        options["request_checksum_calculation"] = "when_required"
    return boto3.client(
        "s3", endpoint_url=settings.s3_endpoint or None, region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key or None,
        aws_secret_access_key=settings.s3_secret_key or None,
        config=Config(**options),
    )
