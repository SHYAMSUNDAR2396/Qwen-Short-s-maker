"""Alibaba Cloud OSS asset store (keyframes, clips, audio, final renders).

In MOCK mode this is a no-op that returns local paths, so the pipeline runs
without cloud credentials. In real mode it uploads and returns signed URLs.
"""
from __future__ import annotations

from pathlib import Path

from .. import config


class OSSClient:
    def __init__(self):
        self._bucket = None
        if not config.MOCK:
            import os

            import oss2

            auth = oss2.Auth(
                os.getenv("OSS_ACCESS_KEY_ID", ""),
                os.getenv("OSS_ACCESS_KEY_SECRET", ""),
            )
            self._bucket = oss2.Bucket(
                auth, os.getenv("OSS_ENDPOINT", ""), os.getenv("OSS_BUCKET", "")
            )

    def put(self, local_path: str, key: str | None = None) -> str:
        if config.MOCK:
            return local_path  # local path stands in for the OSS URL
        key = key or Path(local_path).name
        self._bucket.put_object_from_file(key, local_path)
        return self._bucket.sign_url("GET", key, 3600)
