"""
Three-layer semantic display metadata for Django models in SchemaVIZ.

Resolves human-friendly labels, categories, tiers, descriptions, and preferred
relations **strictly within SchemaVIZ** — never mutating ``model._meta`` or
affecting Django Admin.

Resolution precedence (highest → lowest):
    1. Admin DB override (``ModelDisplayMetadata``)
    2. Project Django setting (``SCHEMA_VIZ["MODEL_METADATA"]``)
    3. Declarative model annotation (``class SchemaVizMeta:`` or ``@schema_viz_model(...)``)
    4. Django native fallback (``model._meta.verbose_name`` / ``verbose_name_plural``)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

from django.db import OperationalError, ProgrammingError, models

from ..conf import get_setting

SchemaVizTier = Literal["core", "advanced"]
_ModelT = TypeVar("_ModelT", bound=type[models.Model])

VALID_TIERS = frozenset({"core", "advanced"})
ALLOWED_METADATA_ATTRS = frozenset(
    {
        "display_name",
        "plural_name",
        "description",
        "category",
        "tier",
        "relation_labels",
        "preferred_relations",
    }
)


@dataclass(frozen=True)
class ResolvedModelMetadata:
    display_name: str
    plural_name: str
    description: str | None = None
    category: str | None = None
    tier: str | None = None
    relation_labels: dict[str, str] | None = None
    preferred_relations: tuple[str, ...] = ()

    def get_relation_label(self, relation_name: str) -> str | None:
        if not self.relation_labels:
            return None
        return self.relation_labels.get(relation_name)

    def is_preferred_relation(self, relation_name: str) -> bool:
        return relation_name in self.preferred_relations


def normalize_model_ref(app_label: str, model_name: str) -> str:
    return f"{app_label.strip().lower()}.{model_name.strip().lower()}"


def schema_viz_model(
    *,
    display_name: str | None = None,
    plural_name: str | None = None,
    description: str | None = None,
    category: str | None = None,
    tier: SchemaVizTier | None = None,
    relation_labels: Mapping[str, str] | None = None,
    preferred_relations: Sequence[str] | None = None,
):
    """Class decorator attaching SchemaVIZ-only display metadata to a Django model.

    Never touches ``model._meta``, so Django Admin and migrations remain unaffected.
    Preserves the decorated model class type for static type checkers.
    """
    payload: dict[str, Any] = {}
    if display_name is not None:
        payload["display_name"] = display_name
    if plural_name is not None:
        payload["plural_name"] = plural_name
    if description is not None:
        payload["description"] = description
    if category is not None:
        payload["category"] = category
    if tier is not None:
        payload["tier"] = tier
    if relation_labels is not None:
        payload["relation_labels"] = dict(relation_labels)
    if preferred_relations is not None:
        payload["preferred_relations"] = list(preferred_relations)

    def decorator(cls: _ModelT) -> _ModelT:
        existing = getattr(cls, "_schema_viz_meta", None)
        merged = dict(existing) if isinstance(existing, dict) else {}
        merged.update(payload)
        cls._schema_viz_meta = merged
        return cls

    return decorator


def _clean_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _default_pluralize(display_name: str) -> str:
    """Derive a default English plural when ``display_name`` is set without ``plural_name``."""
    stripped = display_name.strip()
    if not stripped:
        return stripped
    lower = stripped.lower()
    if len(stripped) >= 2 and lower.endswith("y") and lower[-2] not in "aeiou":
        return f"{stripped[:-1]}ies"
    if lower.endswith(("s", "x", "z", "ch", "sh")):
        return f"{stripped}es"
    return f"{stripped}s"


def _clean_tier(value: Any) -> str | None:
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in VALID_TIERS:
            return normalized
    return None


def _clean_relation_labels(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, str] = {}
    for key, label in value.items():
        if isinstance(key, str) and isinstance(label, str):
            k = key.strip()
            v = label.strip()
            if k and v:
                cleaned[k] = v
    return cleaned


def _clean_preferred_relations(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple, set)):
        return ()
    seen: set[str] = set()
    ordered: list[str] = []
    for item in value:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                ordered.append(cleaned)
    return tuple(ordered)


def _extract_model_class_layer(model: type[models.Model]) -> dict[str, Any]:
    """Read metadata from ``class SchemaVizMeta:`` and/or ``@schema_viz_model``."""
    raw: dict[str, Any] = {}
    meta_cls = getattr(model, "SchemaVizMeta", None)
    if meta_cls is not None:
        for attr in ALLOWED_METADATA_ATTRS:
            if hasattr(meta_cls, attr):
                raw[attr] = getattr(meta_cls, attr)

    decorator_meta = getattr(model, "_schema_viz_meta", None)
    if isinstance(decorator_meta, dict):
        raw.update(decorator_meta)
    return raw


def _extract_settings_layer(model: type[models.Model]) -> dict[str, Any]:
    """Read metadata from ``SCHEMA_VIZ["MODEL_METADATA"]`` (case-insensitive lookup)."""
    configured = get_setting("MODEL_METADATA")
    if not isinstance(configured, dict) or not configured:
        return {}

    app_label = model._meta.app_label.lower()
    model_name = (model._meta.model_name or model.__name__).lower()
    full_key = f"{app_label}.{model_name}"

    normalized_map = {
        str(k).strip().lower(): v
        for k, v in configured.items()
        if isinstance(v, dict)
    }
    entry = normalized_map.get(full_key) or normalized_map.get(model_name)
    return dict(entry) if isinstance(entry, dict) else {}


def load_db_metadata_map() -> dict[str, dict[str, Any]]:
    """Batch-load all admin ``ModelDisplayMetadata`` rows in one query."""
    from ..models import ModelDisplayMetadata

    try:
        rows = ModelDisplayMetadata.objects.all()
        return {
            row.model_ref.strip().lower(): {
                "display_name": row.display_name,
                "plural_name": row.plural_name,
                "description": row.description,
                "category": row.category,
                "tier": row.tier,
                "relation_labels": row.relation_labels,
                "preferred_relations": row.preferred_relations,
            }
            for row in rows
        }
    except (OperationalError, ProgrammingError):
        # Table may not exist yet before migrations run in a host project.
        return {}


def resolve_model_metadata(
    model: type[models.Model],
    *,
    db_metadata_map: dict[str, dict[str, Any]] | None = None,
) -> ResolvedModelMetadata:
    """Resolve SchemaVIZ metadata for *model* across all 3 layers without touching ``_meta``."""
    ref = normalize_model_ref(
        model._meta.app_label,
        model._meta.model_name or model.__name__,
    )
    db_map = db_metadata_map if db_metadata_map is not None else load_db_metadata_map()

    # Apply lowest → highest priority so higher layers override field-by-field.
    layers = [
        _extract_model_class_layer(model),
        _extract_settings_layer(model),
        db_map.get(ref, {}),
    ]

    display_name = str(model._meta.verbose_name)
    plural_name = str(model._meta.verbose_name_plural)
    display_name_layer = -1
    plural_name_layer = -1
    description: str | None = None
    category: str | None = None
    tier: str | None = None
    relation_labels: dict[str, str] = {}
    preferred_relations: tuple[str, ...] = ()

    for idx, layer in enumerate(layers):
        if not layer:
            continue
        if (val := _clean_str(layer.get("display_name"))) is not None:
            display_name = val
            display_name_layer = idx
        if (val := _clean_str(layer.get("plural_name"))) is not None:
            plural_name = val
            plural_name_layer = idx
        if (val := _clean_str(layer.get("description"))) is not None:
            description = val
        if (val := _clean_str(layer.get("category"))) is not None:
            category = val
        if (val := _clean_tier(layer.get("tier"))) is not None:
            tier = val
        relation_labels.update(_clean_relation_labels(layer.get("relation_labels")))
        prefs = _clean_preferred_relations(layer.get("preferred_relations"))
        if prefs:
            preferred_relations = prefs

    if display_name_layer > plural_name_layer:
        plural_name = _default_pluralize(display_name)

    return ResolvedModelMetadata(
        display_name=display_name,
        plural_name=plural_name,
        description=description,
        category=category,
        tier=tier,
        relation_labels=relation_labels or None,
        preferred_relations=preferred_relations,
    )
