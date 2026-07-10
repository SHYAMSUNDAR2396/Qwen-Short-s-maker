"""Asset store for keyframes, clips, audio, final renders.

In MOCK mode this returns local paths so the pipeline runs without cloud
credentials. In real mode it uploads to Backblaze B2 (S3-compatible) via the
Genblaze S3 backend and returns a durable URL.
"""
from __future__ import annotations

from pathlib import Path

from .. import config
from . import _genblaze


class OSSClient:
    def put(self, local_path: str, key: str | None = None) -> str:
        if config.MOCK:
            return local_path  # local path stands in for the remote URL
        key = key or Path(local_path).name
        backend = _genblaze.b2_backend()
        with open(local_path, "rb") as fh:
            backend.put(key, fh)
        return backend.get_durable_url(key)
