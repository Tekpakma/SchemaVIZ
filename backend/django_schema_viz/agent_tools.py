"""
Framework-agnostic, user-scoped helper functions for AI agents integrating
with django-schema-viz (PydanticAI, MCP, custom bots, etc.).

Every model and record read goes through both the QLab model registry
(``is_model_accessible_for_user``) and ``SCHEMA_VIZ["RECORD_SCOPE"]``
(``scope_model_queryset``), so agents enforce the same boundaries as the
REST API without coupling django-schema-viz to any agent framework.
"""

from typing import Any
from urllib.parse import quote

from asgiref.sync import sync_to_async
from django.apps import apps
from django.db import models
from django.db.models import Q

from .models import GenerationTemplate
from .record_scope import scope_model_queryset
from .utils.qlab_access import is_model_accessible_for_user

DEFAULT_MAX_TEMPLATES = 25
DEFAULT_MAX_RECORDS = 20
_MAX_SEARCH_FIELDS = 8
_SENSITIVE_FIELD_MARKERS = ("password", "passwd", "secret", "token", "key", "hash")


def _searchable_text_fields(model: type[models.Model]) -> list[str]:
    """Return safe concrete char/text/slug fields on *model* for icontains search."""
    candidates: list[str] = []
    for field in model._meta.concrete_fields:
        if not isinstance(field, (models.CharField, models.TextField)):
            continue
        lower = field.name.lower()
        if any(marker in lower for marker in _SENSITIVE_FIELD_MARKERS):
            continue
        candidates.append(field.name)
    # Prioritize common identifying fields first.
    priority = {"name": 0, "title": 1, "slug": 2, "hostname": 3, "description": 4}
    candidates.sort(key=lambda name: (priority.get(name.lower(), 10), name))
    return candidates[:_MAX_SEARCH_FIELDS]


def _resolve_accessible_model(
    user,
    model_ref: str,
    *,
    default_app_label: str | None = None,
) -> tuple[type[models.Model] | None, str | None]:
    cleaned = model_ref.strip()
    if "." in cleaned:
        app_label, model_name = cleaned.split(".", 1)
    elif default_app_label:
        app_label, model_name = default_app_label.strip(), cleaned
    else:
        return None, 'Model must be in "app_label.ModelName" format.'

    if not is_model_accessible_for_user(user, app_label, model_name):
        return None, f"Model '{app_label}.{model_name}' is not accessible."

    try:
        model = apps.get_model(app_label, model_name)
    except LookupError:
        return None, f"Model '{app_label}.{model_name}' does not exist."
    return model, None


def list_published_templates(
    user,
    *,
    root_model: str | None = None,
    limit: int = DEFAULT_MAX_TEMPLATES,
) -> list[dict[str, Any]]:
    """Return published, shareable generation templates visible to *user*."""
    bounded_limit = max(1, min(limit, 100))
    qs = (
        GenerationTemplate.objects.accessible_by_user(user)
        .filter(published_version__isnull=False)
        .exclude(export_name__isnull=True)
        .exclude(export_name="")
        .order_by("-is_featured", "feature_rank", "name")
    )
    if root_model and root_model.strip():
        qs = qs.filter(root_model__iexact=root_model.strip())

    return [
        {
            "name": tpl.name,
            "share_slug": tpl.export_name,
            "root_model": tpl.root_model,
            "description": tpl.description,
            "featured": tpl.is_featured,
        }
        for tpl in qs[:bounded_limit]
    ]


def find_records(
    user,
    model_ref: str,
    *,
    query: str = "",
    limit: int = 10,
    default_app_label: str | None = None,
) -> dict[str, Any]:
    """Search rows of *model_ref* visible to *user* under QLab + ``RECORD_SCOPE``."""
    model, error = _resolve_accessible_model(
        user,
        model_ref,
        default_app_label=default_app_label,
    )
    if error or model is None:
        return {"error": error or "Model unavailable.", "count": 0, "results": []}

    model_label = f"{model._meta.app_label}.{model.__name__}"
    bounded_limit = max(1, min(limit, DEFAULT_MAX_RECORDS))
    qs = scope_model_queryset(model, user)

    cleaned_query = query.strip()
    if cleaned_query:
        text_filter = Q()
        for field_name in _searchable_text_fields(model):
            text_filter |= Q(**{f"{field_name}__icontains": cleaned_query})
        if cleaned_query.isdigit() and isinstance(
            model._meta.pk, (models.AutoField, models.BigAutoField, models.IntegerField)
        ):
            text_filter |= Q(pk=int(cleaned_query))
        if not text_filter:
            return {
                "model": model_label,
                "count": 0,
                "results": [],
                "error": f"No searchable fields found on '{model_label}' for query '{cleaned_query}'.",
            }
        qs = qs.filter(text_filter)

    rows = [
        {
            "id": str(obj.pk),
            "name": str(getattr(obj, "name", "") or str(obj)),
            "display_name": str(obj),
            "model": model_label,
        }
        for obj in qs[:bounded_limit]
    ]
    return {
        "model": model_label,
        "count": len(rows),
        "results": rows,
    }


def build_verified_diagram_link(
    user,
    *,
    template_slug: str,
    record_id: str,
    base_url: str,
) -> dict[str, Any]:
    """
    Verify that *user* can access both the published template *template_slug*
    and *record_id* under ``RECORD_SCOPE``, then return the diagram URL.
    """
    slug = template_slug.strip()
    pk = str(record_id).strip()
    if not slug or not pk:
        return {"error": "Both template_slug and record_id are required."}

    template = (
        GenerationTemplate.objects.accessible_by_user(user)
        .select_related("published_version")
        .filter(export_name=slug, published_version__isnull=False)
        .first()
    )
    if template is None or template.published_version is None:
        return {"error": f"Published diagram template '{slug}' was not found."}

    root_model_ref = template.published_version.root_model
    model, error = _resolve_accessible_model(user, root_model_ref)
    if error or model is None:
        return {"error": error or "Root model is not accessible."}

    record = scope_model_queryset(model, user).filter(pk=pk).first()
    if record is None:
        return {
            "error": (
                f"Record '{pk}' of '{root_model_ref}' was not found or is not accessible."
            )
        }

    url = (
        f"{base_url.rstrip('/')}/generate/"
        f"{quote(slug, safe='')}/{quote(str(record.pk), safe='')}"
    )
    return {
        "template_name": template.name,
        "template_slug": slug,
        "root_model": root_model_ref,
        "record_id": str(record.pk),
        "record_label": str(getattr(record, "name", "") or str(record)),
        "diagram_url": url,
    }


alist_published_templates = sync_to_async(
    list_published_templates, thread_sensitive=True
)
afind_records = sync_to_async(find_records, thread_sensitive=True)
abuild_verified_diagram_link = sync_to_async(
    build_verified_diagram_link, thread_sensitive=True
)
