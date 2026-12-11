"""Configure the private S3 bucket for ClaimShield V3.

The bucket must never be public. Lob fetches PDFs through short-lived
presigned GET URLs, so the bucket needs:

* Block Public Access fully on;
* CORS allowing GET/HEAD from Lob;
* a TLS-only bucket policy (deny any non-HTTPS request);
* versioning plus a lifecycle rule so old case files expire.

Run once per environment:

    python -m scripts.configure_s3
    python -m scripts.configure_s3 --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _client():
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )


def build_plans() -> list[tuple[str, dict, callable]]:
    bucket = settings.s3_bucket_name or ""
    origins = [
        origin.strip()
        for origin in settings.s3_cors_allowed_origins.split(",")
        if origin.strip()
    ]
    cors = {
        "CORSRules": [
            {
                "AllowedOrigins": origins or ["*"],
                "AllowedMethods": ["GET", "HEAD"],
                "AllowedHeaders": ["*"],
                "ExposeHeaders": ["ETag", "Content-Length", "Content-Type"],
                "MaxAgeSeconds": 3000,
            }
        ]
    }
    public_access = {
        "BlockPublicAcls": True,
        "IgnorePublicAcls": True,
        "BlockPublicPolicy": True,
        "RestrictPublicBuckets": True,
    }
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "DenyInsecureTransport",
                "Effect": "Deny",
                "Principal": "*",
                "Action": "s3:*",
                "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
                "Condition": {"Bool": {"aws:SecureTransport": "false"}},
            }
        ],
    }
    lifecycle = {
        "Rules": [
            {
                "ID": "expire-case-artifacts",
                "Filter": {"Prefix": "cases/"},
                "Status": "Enabled",
                "Expiration": {"Days": settings.soft_delete_retention_days},
                "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
            },
            {
                "ID": "abort-incomplete-uploads",
                "Filter": {"Prefix": ""},
                "Status": "Enabled",
                "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 7},
            },
        ]
    }
    return [
        (
            "block-public-access",
            public_access,
            lambda c: c.put_public_access_block(
                Bucket=bucket, PublicAccessBlockConfiguration=public_access
            ),
        ),
        ("cors", cors, lambda c: c.put_bucket_cors(Bucket=bucket, CORSConfiguration=cors)),
        (
            "versioning",
            {"Status": "Enabled"},
            lambda c: c.put_bucket_versioning(
                Bucket=bucket, VersioningConfiguration={"Status": "Enabled"}
            ),
        ),
        (
            "policy",
            policy,
            lambda c: c.put_bucket_policy(Bucket=bucket, Policy=json.dumps(policy)),
        ),
        (
            "lifecycle",
            lifecycle,
            lambda c: c.put_bucket_lifecycle_configuration(
                Bucket=bucket, LifecycleConfiguration=lifecycle
            ),
        ),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harden the ClaimShield S3 bucket")
    parser.add_argument("--dry-run", action="store_true", help="print plans only")
    args = parser.parse_args(argv)

    if not settings.s3_bucket_name:
        print("S3_BUCKET_NAME is not configured", file=sys.stderr)
        return 2

    plans = build_plans()
    if args.dry_run:
        for name, plan, _ in plans:
            print(f"== {name} ==")
            print(json.dumps(plan, indent=2))
        return 0

    client = _client()
    for name, _plan, apply in plans:
        try:
            apply(client)
        except (BotoCoreError, ClientError) as exc:
            print(f"{name} failed: {exc}", file=sys.stderr)
            return 1
        print(f"{name}: ok")
    logger.info("s3_configured", bucket=settings.s3_bucket_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
