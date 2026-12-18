"""
Tenant-safe, version-aware server-side caching for SchemaVIZ generation runs and
home-page sample previews.

Uses Django's configured ``default`` cache (Valkey/Redis in production) so all
Gunicorn workers share warm responses under high load, while isolating cache keys
per user scope and automatically invalidating whenever a template, version,
QLab registry entry, or display-metadata override changes.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from django.core.cache import cache

from ..conf import get_setting

EPOCH_CACHE_KEY = "schema_viz:gen_cache_epoch:v1"


def get_generation_cache_ttl(*, is_sample: bool = False) -> int:
    key = "SAMPLE_PREVIEW_CACHE_TTL" if is_sample else "GENERATION_CACHE_TTL"
    try:
        ttl = int(get_setting(key) or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, ttl)


def get_generation_cache_epoch() -> str:
    try:
        epoch = cache.get(EPOCH_CACHE_KEY)
        if isinstance(epoch, str) and epoch:
            return epoch
        epoch = uuid.uuid4().hex[:12]
        cache.set(EPOCH_CACHE_KEY, epoch, timeout=None)
        return epoch
    except Exception:
        return "0"


def bump_generation_cache_epoch() -> None:
    try:
        cache.set(EPOCH_CACHE_KEY, uuid.uuid4().hex[:12], timeout=None)
    except Exception:
        pass


def should_bypass_generation_cache(request) -> bool:
    if request is None:
        return False
    refresh_param = str(request.query_params.get("refresh", "")).strip().lower()
    if refresh_param in ("1", "true", "yes"):
        return True
    cache_control = str(request.META.get("HTTP_CACHE_CONTROL", "")).lower()
    return "no-cache" in cache_control


def _user_scope_bucket(user) -> str:
    if user is None or not getattr(user, "is_authenticated", False):
        return "anon"
    if (
        getattr(user, "is_superuser", False)
        or getattr(user, "is_cosmos_admin", False)
        or getattr(user, "is_cosmos_readall", False)
    ):
        return "global-admin"
    return f"u:{getattr(user, 'pk', 'unknown')}"


def build_generation_cache_key(
    *,
    kind: str,
    user,
    template_id: Any,
    version_id: Any,
    updated_at: Any,
    record_pk: Any,
    mode: str,
    locale: str | None = None,
    serialize_nested: bool = True,
    extra: dict[str, Any] | None = None,
) -> str:
    epoch = get_generation_cache_epoch()
    fingerprint = {
        "epoch": epoch,
        "kind": kind,
        "scope": _user_scope_bucket(user),
        "template_id": str(template_id or ""),
        "version_id": str(version_id or ""),
        "updated_at": str(updated_at or ""),
        "record_pk": str(record_pk or ""),
        "mode": mode,
        "locale": str(locale or ""),
        "nested": bool(serialize_nested),
        "extra": extra or {},
    }
    digest = hashlib.sha256(
        json.dumps(fingerprint, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:32]
    return f"schema_viz:gen:{kind}:{digest}"


def get_cached_generation_payload(cache_key: str):
    try:
        return cache.get(cache_key)
    except Exception:
        return None


def set_cached_generation_payload(cache_key: str, payload: Any, ttl: int) -> None:
    if ttl <= 0:
        return
    try:
        cache.set(cache_key, payload, timeout=ttl)
    except Exception:
        pass
