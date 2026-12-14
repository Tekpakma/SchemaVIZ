from __future__ import annotations

import sys
from typing import Any

from django.apps import apps
from django.core.checks import Error, Tags, Warning, register
from django.core.exceptions import ImproperlyConfigured
from django.db.models.fields.related import (
    ForeignKey,
    ManyToManyField,
    ManyToManyRel,
    ManyToOneRel,
    OneToOneField,
    OneToOneRel,
)

from django_schema_viz.conf import get_setting
from django_schema_viz.utils.model_metadata import (
    ALLOWED_METADATA_ATTRS,
    VALID_TIERS,
    resolve_model_metadata,
)
from django_schema_viz.utils.qlab_access import assert_registry_ready


@register()
def check_qlab_registry(app_configs, **kwargs):
    if "test" in sys.argv:
        return []

    try:
        model_registry = assert_registry_ready()
    except ImproperlyConfigured as exc:
        return [
            Warning(
                str(exc),
                hint="Run Django migrations so QLab can create and register its model registry.",
                id="django_schema_viz.W001",
            )
        ]

    if not model_registry.objects.exists():
        return [
            Warning(
                "QLab ModelRegistry is empty, so schema-viz model-facing endpoints "
                "will expose no models.",
                hint="Run `python manage.py migrate` so QLab can register allowed "
                "models, then review or enable them through QLab-backed admin tooling.",
                id="django_schema_viz.W002",
            )
        ]

    return []


def _get_model_relation_names(model) -> set[str]:
    names: set[str] = set()
    for field in model._meta.get_fields():
        if isinstance(field, (ForeignKey, OneToOneField, ManyToManyField)):
            names.add(field.name)
        elif isinstance(field, (ManyToOneRel, ManyToManyRel, OneToOneRel)):
            accessor = field.get_accessor_name() or field.name
            if accessor:
                names.add(accessor)
    return names


def _extract_raw_model_meta(model) -> dict[str, Any]:
    declared: dict[str, Any] = {}
    meta_cls = getattr(model, "SchemaVizMeta", None)
    if meta_cls is not None:
        for base in reversed(getattr(meta_cls, "__mro__", (meta_cls,))):
            if base is object:
                continue
            for attr, value in vars(base).items():
                if not attr.startswith("_"):
                    declared[attr] = value
    decorator_meta = getattr(model, "_schema_viz_meta", None)
    if isinstance(decorator_meta, dict):
        declared.update(decorator_meta)
    return declared


def _validate_metadata_entry(
    *,
    model,
    declared: dict[str, Any],
    source: str,
    allowed_categories: frozenset[str] | None,
    is_model_source: bool = False,
) -> list:
    issues: list = []
    obj = model if is_model_source else None

    unknown = sorted(set(declared.keys()) - ALLOWED_METADATA_ATTRS)
    if unknown:
        issues.append(
            Error(
                f"{source} defines unknown attribute(s): {', '.join(unknown)}.",
                hint=f"Allowed attributes: {', '.join(sorted(ALLOWED_METADATA_ATTRS))}.",
                obj=obj,
                id="django_schema_viz.E001",
            )
        )

    if "tier" in declared:
        tier = declared["tier"]
        if not isinstance(tier, str) or tier.strip().lower() not in VALID_TIERS:
            issues.append(
                Error(
                    f"{source}.tier has invalid value {tier!r}.",
                    hint=f"Use one of: {', '.join(sorted(VALID_TIERS))}.",
                    obj=obj,
                    id="django_schema_viz.E002",
                )
            )

    for str_attr in ("display_name", "plural_name", "description", "category"):
        if str_attr in declared:
            val = declared[str_attr]
            if not isinstance(val, str) or not val.strip():
                issues.append(
                    Error(
                        f"{source}.{str_attr} must be a non-empty string.",
                        obj=obj,
                        id="django_schema_viz.E003",
                    )
                )

    if (
        allowed_categories is not None
        and "category" in declared
        and isinstance(declared["category"], str)
        and declared["category"].strip()
        and declared["category"].strip() not in allowed_categories
    ):
        issues.append(
            Error(
                f"{source}.category {declared['category']!r} is not in SCHEMA_VIZ['MODEL_CATEGORIES'].",
                hint=f"Allowed categories: {', '.join(sorted(allowed_categories))}.",
                obj=obj,
                id="django_schema_viz.E006",
            )
        )

    valid_relations = _get_model_relation_names(model)

    if "preferred_relations" in declared:
        prefs = declared["preferred_relations"]
        if not isinstance(prefs, (list, tuple)):
            issues.append(
                Error(
                    f"{source}.preferred_relations must be a list or tuple of relation names.",
                    obj=obj,
                    id="django_schema_viz.E004",
                )
            )
        else:
            seen: set[str] = set()
            for rel_name in prefs:
                if not isinstance(rel_name, str) or not rel_name.strip():
                    issues.append(
                        Error(
                            f"{source}.preferred_relations contains a non-string or empty entry: {rel_name!r}.",
                            obj=obj,
                            id="django_schema_viz.E004",
                        )
                    )
                elif rel_name in seen:
                    issues.append(
                        Error(
                            f"{source}.preferred_relations contains duplicate entry {rel_name!r}.",
                            obj=obj,
                            id="django_schema_viz.E004",
                        )
                    )
                elif rel_name not in valid_relations:
                    issues.append(
                        Error(
                            f"{source}.preferred_relations references non-existent relation {rel_name!r} "
                            f"on {model._meta.label}.",
                            obj=obj,
                            id="django_schema_viz.E004",
                        )
                    )
                if isinstance(rel_name, str):
                    seen.add(rel_name)

    if "relation_labels" in declared:
        rel_labels = declared["relation_labels"]
        if not isinstance(rel_labels, dict):
            issues.append(
                Error(
                    f"{source}.relation_labels must be a dict mapping relation names to labels.",
                    obj=obj,
                    id="django_schema_viz.E005",
                )
            )
        else:
            for rel_name, rel_label in rel_labels.items():
                if not isinstance(rel_name, str) or not rel_name.strip():
                    issues.append(
                        Error(
                            f"{source}.relation_labels contains an invalid relation key: {rel_name!r}.",
                            obj=obj,
                            id="django_schema_viz.E005",
                        )
                    )
                elif rel_name not in valid_relations:
                    issues.append(
                        Error(
                            f"{source}.relation_labels references non-existent relation {rel_name!r} "
                            f"on {model._meta.label}.",
                            obj=obj,
                            id="django_schema_viz.E005",
                        )
                    )
                if not isinstance(rel_label, str) or not rel_label.strip():
                    issues.append(
                        Error(
                            f"{source}.relation_labels[{rel_name!r}] must be a non-empty string.",
                            obj=obj,
                            id="django_schema_viz.E005",
                        )
                    )

    return issues


def _resolve_settings_model_ref(
    model_ref: str,
    models_by_full_key: dict[str, Any],
    models_by_short_name: dict[str, list[Any]],
):
    normalized = model_ref.strip().lower()
    if "." in normalized:
        return models_by_full_key.get(normalized)
    matches = models_by_short_name.get(normalized, [])
    return matches[0] if len(matches) == 1 else None


@register(Tags.models)
def check_model_display_metadata(app_configs, **kwargs):
    """Validate ``SchemaVizMeta``, ``@schema_viz_model``, and ``SCHEMA_VIZ['MODEL_METADATA']``."""
    issues: list = []

    raw_categories = get_setting("MODEL_CATEGORIES")
    allowed_categories: frozenset[str] | None = None
    if raw_categories is not None:
        if not isinstance(raw_categories, (list, tuple, set)) or not all(
            isinstance(c, str) and c.strip() for c in raw_categories
        ):
            issues.append(
                Error(
                    "SCHEMA_VIZ['MODEL_CATEGORIES'] must be a list, tuple, or set of non-empty strings.",
                    id="django_schema_viz.E007",
                )
            )
        else:
            allowed_categories = frozenset(c.strip() for c in raw_categories)

    if app_configs is None:
        models_to_check = list(apps.get_models())
    else:
        models_to_check = [
            model for app_config in app_configs for model in app_config.get_models()
        ]

    # 1. Validate model-class SchemaVizMeta / @schema_viz_model declarations.
    annotated_models = []
    for model in models_to_check:
        if hasattr(model, "SchemaVizMeta") or isinstance(
            getattr(model, "_schema_viz_meta", None), dict
        ):
            annotated_models.append(model)
            declared = _extract_raw_model_meta(model)
            source = (
                f"{model._meta.label}.SchemaVizMeta"
                if hasattr(model, "SchemaVizMeta")
                else f"{model._meta.label} (@schema_viz_model)"
            )
            issues.extend(
                _validate_metadata_entry(
                    model=model,
                    declared=declared,
                    source=source,
                    allowed_categories=allowed_categories,
                    is_model_source=True,
                )
            )

    # 2. Validate SCHEMA_VIZ['MODEL_METADATA'] settings entries.
    configured = get_setting("MODEL_METADATA")
    if configured is not None and not isinstance(configured, dict):
        issues.append(
            Error(
                "SCHEMA_VIZ['MODEL_METADATA'] must be a dict mapping 'app_label.ModelName' to metadata dicts.",
                id="django_schema_viz.E008",
            )
        )
    elif isinstance(configured, dict) and configured:
        all_models = list(apps.get_models())
        models_by_full_key = {
            f"{m._meta.app_label.lower()}.{(m._meta.model_name or m.__name__).lower()}": m
            for m in all_models
        }
        models_by_short_name: dict[str, list[Any]] = {}
        for m in all_models:
            key = (m._meta.model_name or m.__name__).lower()
            models_by_short_name.setdefault(key, []).append(m)

        checked_app_labels = (
            None
            if app_configs is None
            else {app_config.label for app_config in app_configs}
        )

        for model_ref, entry in configured.items():
            if not isinstance(model_ref, str) or not model_ref.strip():
                issues.append(
                    Error(
                        f"SCHEMA_VIZ['MODEL_METADATA'] contains an invalid model key: {model_ref!r}.",
                        id="django_schema_viz.E008",
                    )
                )
                continue
            if not isinstance(entry, dict):
                issues.append(
                    Error(
                        f"SCHEMA_VIZ['MODEL_METADATA'][{model_ref!r}] must be a dict.",
                        id="django_schema_viz.E008",
                    )
                )
                continue

            model = _resolve_settings_model_ref(
                model_ref, models_by_full_key, models_by_short_name
            )
            if model is None:
                issues.append(
                    Error(
                        f"SCHEMA_VIZ['MODEL_METADATA'] key {model_ref!r} does not match a unique installed model.",
                        hint="Use 'app_label.ModelName' referencing an installed Django model.",
                        id="django_schema_viz.E008",
                    )
                )
                continue

            if (
                checked_app_labels is not None
                and model._meta.app_label not in checked_app_labels
            ):
                continue

            if model not in annotated_models:
                annotated_models.append(model)

            issues.extend(
                _validate_metadata_entry(
                    model=model,
                    declared=entry,
                    source=f"SCHEMA_VIZ['MODEL_METADATA'][{model_ref!r}]",
                    allowed_categories=allowed_categories,
                )
            )

    # 3. Warn if two annotated models in the same app resolve to identical display names.
    seen_by_app: dict[tuple[str, str], str] = {}
    for model in annotated_models:
        resolved = resolve_model_metadata(model, db_metadata_map={})
        key = (model._meta.app_label, resolved.display_name.strip().lower())
        if key in seen_by_app:
            issues.append(
                Warning(
                    f"Duplicate SchemaVIZ display_name {resolved.display_name!r} on {model._meta.label} "
                    f"(already used by {seen_by_app[key]}).",
                    obj=model,
                    id="django_schema_viz.W003",
                )
            )
        else:
            seen_by_app[key] = model._meta.label

    return issues
