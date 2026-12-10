"""
Framework-agnostic, user-scoped helper functions for AI agents integrating
with django-schema-viz (PydanticAI, MCP, custom bots, etc.).

Every model and record read goes through both the QLab model registry
(``is_model_accessible_for_user``) and ``SCHEMA_VIZ["RECORD_SCOPE"]``
(``scope_model_queryset``), so agents enforce the same boundaries as the
REST API without coupling django-schema-viz to any agent framework.

Visual quality for AI-created diagrams is handled deterministically here:
the LLM supplies only the domain graph (which models and relationships to
include), while this module applies semantic colors, clean compact cards,
single-line group headers, max-2-level nesting, automatic reference edges,
and data-aware field selection (skipping empty or ``"unknown"`` fields).
"""

import uuid
from typing import Any
from urllib.parse import quote

from asgiref.sync import sync_to_async
from django.apps import apps
from django.db import models
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .models import GenerationTemplate
from .models import GenerationTemplateVersion
from .record_scope import scope_model_queryset
from .utils.generation_definition import build_model_ref
from .utils.generation_definition import normalize_generation_definition
from .utils.generation_definition import validate_generation_definition
from .utils.generation_engine import GenerationEngine
from .utils.generation_steps import GenerationStepValidationError
from .utils.generation_steps import resolve_related_model
from .utils.qlab_access import is_model_accessible_for_user

DEFAULT_MAX_TEMPLATES = 25
DEFAULT_MAX_RECORDS = 20
MAX_CUSTOM_STEPS = 12
_MAX_SEARCH_FIELDS = 8
_MAX_CARD_SUBTITLE_FIELDS = 3
_SENSITIVE_FIELD_MARKERS = ("password", "passwd", "secret", "token", "key", "hash")
_NOISY_RELATION_MARKERS = (
    "tag",
    "managed_file",
    "audit",
    "log",
    "history",
    "note",
    "permission",
    "user_permission",
    "responsible",
    "schedule",
    "lock",
    "request",
)
_IGNORED_DISPLAY_FIELDS = {
    "id",
    "pk",
    "uuid",
    "name",
    "title",
    "created",
    "created_at",
    "updated",
    "updated_at",
    "last_updated",
    "perm_group",
    "cfgmgmt_id",
    "server_id",
    "image_id",
    "network_id",
    "subnet_id",
    "resource_id",
    "customer_business_service_id",
}
_DISPLAY_FIELD_PRIORITY = (
    "state",
    "status",
    "type",
    "usage_type",
    "instance_number",
    "address_range",
    "cidr",
    "os_version",
    "business_criticality",
    "network_type",
    "short_name",
    "kind",
    "version",
    "environment",
    "tier",
    "role",
    "description",
)
_UNINFORMATIVE_VALUES = {"", "none", "null", "unknown", "n/a", "-", "not_enabled"}

# Domain-aligned accent colors that remain legible in both light and dark themes.
_SEMANTIC_PALETTE: tuple[tuple[tuple[str, ...], str], ...] = (
    (("businessgroup", "company", "tenant", "contract", "customer", "org"), "#E20074"),
    (("application", "landscape", "app"), "#8B5CF6"),
    (("service", "api", "worker", "microservice"), "#10B981"),
    (("server", "host", "vm", "compute", "machine", "node"), "#F59E0B"),
    (("stack", "cluster", "cloud", "provider", "region", "zone"), "#06B6D4"),
    (("load_balancer", "balancer", "gateway", "proxy", "vip", "ingress"), "#EC4899"),
    (("subnet", "cidr", "ip", "vlan"), "#84CC16"),
    (("network", "vpc", "dns", "port"), "#14B8A6"),
    (("database", "db", "storage", "disk", "volume", "backup", "cache"), "#3B82F6"),
    (("flavor", "level", "template", "type"), "#64748B"),
)
_FALLBACK_COLORS = ("#8B5CF6", "#10B981", "#F59E0B", "#06B6D4", "#EC4899", "#3B82F6")


def _human_label(model_name: str) -> str:
    spaced = model_name.replace("_", " ")
    # Split CamelCase words without mangling acronyms like DNS/SAP.
    parts: list[str] = []
    for idx, ch in enumerate(spaced):
        if idx > 0 and ch.isupper() and spaced[idx - 1].islower():
            parts.append(" ")
        parts.append(ch)
    cleaned = "".join(parts).strip()
    return cleaned.title() if cleaned.islower() else cleaned


def _semantic_color(model_ref: str, index: int = 0) -> str:
    lower = model_ref.lower()
    for keywords, color in _SEMANTIC_PALETTE:
        if any(word in lower for word in keywords):
            return color
    return _FALLBACK_COLORS[index % len(_FALLBACK_COLORS)]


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


def _lexical_paragraph(children: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "paragraph",
        "format": "",
        "indent": 0,
        "direction": None,
        "version": 1,
        "children": children,
    }


def _lexical_text(value: str, *, bold: bool = False, style: str | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {
        "type": "text",
        "text": value,
        "format": 1 if bold else 0,
        "detail": 0,
        "mode": "normal",
        "version": 1,
    }
    if style:
        node["style"] = style
    return node


def _lexical_data_ref(path: str, *, styles: dict[str, str] | None = None) -> dict[str, Any]:
    return {
        "type": "data-reference",
        "path": path,
        "styles": styles or {},
        "version": 1,
    }


def _card_style_draft(
    *,
    label: str,
    color: str,
    title_field: str,
    subtitle_fields: list[str],
) -> dict[str, Any]:
    children: list[dict[str, Any]] = [
        _lexical_paragraph(
            [
                _lexical_text(
                    label.upper(),
                    bold=True,
                    style=f"font-size: 9px; letter-spacing: 0.06em; color: {color};",
                )
            ]
        ),
        _lexical_paragraph(
            [
                _lexical_data_ref(
                    title_field,
                    styles={"fontWeight": "600", "fontSize": "12px"},
                )
            ]
        ),
    ]
    if subtitle_fields:
        sub_children: list[dict[str, Any]] = []
        muted = {"fontSize": "10px", "color": "#9ca3af"}
        for idx, field_name in enumerate(subtitle_fields):
            if idx > 0:
                sub_children.append(_lexical_text(" · ", style="font-size: 10px; color: #6b7280;"))
            sub_children.append(_lexical_data_ref(field_name, styles=muted))
        children.append(_lexical_paragraph(sub_children))

    return {
        "sourceTemplateId": None,
        "persistedTemplateId": None,
        "name": f"{label} card",
        "textContent": {
            "root": {
                "type": "root",
                "format": "",
                "indent": 0,
                "direction": None,
                "version": 1,
                "children": children,
            }
        },
        "visualStyles": {},
        "dimensions": {
            "width": 210 if len(subtitle_fields) >= 2 else 195,
            "height": 76 if subtitle_fields else 60,
        },
        "typeSpecificData": {
            "shapeKey": "default",
            "accent": color,
            "borderColor": color,
        },
    }


def _group_style_draft(*, label: str, color: str) -> dict[str, Any]:
    # Keep textContent=None so SchemaVIZ renders its native single-line group header.
    return {
        "sourceTemplateId": None,
        "persistedTemplateId": None,
        "name": f"{label} group",
        "textContent": None,
        "visualStyles": {},
        "dimensions": {},
        "typeSpecificData": {
            "accent": color,
            "borderColor": color,
        },
    }


def _pick_live_subtitle_fields(
    model: type[models.Model],
    sample_nodes: list[Any],
) -> list[str]:
    """
    Pick up to 3 informative scalar fields for *model*, preferring fields that
    actually contain meaningful (non-empty, non-``"unknown"``) values in
    *sample_nodes*.
    """
    scalar_names: set[str] = set()
    for field in model._meta.concrete_fields:
        if field.is_relation:
            continue
        lower = field.name.lower()
        if lower in _IGNORED_DISPLAY_FIELDS:
            continue
        if any(marker in lower for marker in _SENSITIVE_FIELD_MARKERS):
            continue
        if isinstance(field, (models.CharField, models.TextField, models.IntegerField, models.BooleanField)):
            scalar_names.add(field.name)

    ordered_candidates = [f for f in _DISPLAY_FIELD_PRIORITY if f in scalar_names]
    if not ordered_candidates:
        return []

    if not sample_nodes:
        return ordered_candidates[:2]

    informative: list[str] = []
    for field_name in ordered_candidates:
        has_good_value = False
        for node in sample_nodes:
            raw = (node.fields or {}).get(field_name)
            if raw is None or isinstance(raw, (dict, list)):
                continue
            text = str(raw).strip()
            if text and text.lower() not in _UNINFORMATIVE_VALUES and len(text) <= 40:
                has_good_value = True
                break
        if has_good_value:
            informative.append(field_name)
            if len(informative) >= _MAX_CARD_SUBTITLE_FIELDS:
                break

    return informative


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

    model_label = build_model_ref(model)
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


def inspect_model_relations(
    user,
    model_ref: str,
    *,
    default_app_label: str | None = None,
) -> dict[str, Any]:
    """
    List accessible relationships on *model_ref* that can be traversed in
    ``create_custom_diagram``. Core architectural relations come first; noisy
    utility relations (tags, logs, managed files) are sorted last.
    """
    model, error = _resolve_accessible_model(
        user,
        model_ref,
        default_app_label=default_app_label,
    )
    if error or model is None:
        return {"error": error or "Model unavailable.", "relations": []}

    canonical = build_model_ref(model)
    relations: list[dict[str, Any]] = []
    seen: set[str] = set()

    for field in model._meta.get_fields():
        related = getattr(field, "related_model", None)
        if related is None or related is model:
            continue
        if not is_model_accessible_for_user(
            user, related._meta.app_label, related._meta.model_name
        ):
            continue

        if field.auto_created:
            accessor = field.get_accessor_name()
            if not accessor or accessor.endswith("+"):
                continue
            rel_name = accessor
            direction = "reverse"
        else:
            rel_name = field.name
            direction = "forward"

        if rel_name in seen:
            continue
        seen.add(rel_name)

        lower = rel_name.lower()
        is_noisy = any(marker in lower for marker in _NOISY_RELATION_MARKERS)
        relations.append(
            {
                "relationship": rel_name,
                "target_model": build_model_ref(related),
                "direction": direction,
                "many": bool(getattr(field, "many_to_many", False) or getattr(field, "one_to_many", False)),
                "_noisy": is_noisy,
            }
        )

    relations.sort(key=lambda r: (r["_noisy"], r["relationship"]))
    for rel in relations:
        rel.pop("_noisy", None)

    return {
        "model": canonical,
        "relations": relations[:30],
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


def _unique_template_name(user, base_name: str) -> str:
    candidate = base_name.strip()[:180] or "Custom Diagram"
    existing = set(
        GenerationTemplate.objects.filter(owner=user, is_global=False).values_list(
            "name", flat=True
        )
    )
    existing_lower = {name.lower() for name in existing}
    if candidate.lower() not in existing_lower:
        return candidate
    for idx in range(2, 100):
        numbered = f"{candidate} ({idx})"
        if numbered.lower() not in existing_lower:
            return numbered
    return f"{candidate} ({uuid.uuid4().hex[:6]})"


def create_custom_diagram(
    user,
    *,
    title: str,
    root_model: str,
    record_id: str,
    steps: list[dict[str, Any]],
    base_url: str,
    default_app_label: str | None = None,
) -> dict[str, Any]:
    """
    Build, validate, style, and publish a personal SchemaVIZ diagram from
    scratch for *user*.

    Each item in *steps* only needs ``{"from_model": ..., "relationship": ...}``
    (``to_model`` is resolved automatically from Django's schema). Grouping
    (max 2 container levels), cross-reference edges, semantic colors, and
    data-aware card fields are computed deterministically for visual quality.
    """
    root_cls, error = _resolve_accessible_model(
        user, root_model, default_app_label=default_app_label
    )
    if error or root_cls is None:
        return {"error": error or "Root model is not accessible."}

    canonical_root = build_model_ref(root_cls)
    pk = str(record_id).strip()
    record = scope_model_queryset(root_cls, user).filter(pk=pk).first()
    if record is None:
        return {
            "error": f"Record '{pk}' of '{canonical_root}' was not found or is not accessible."
        }

    if len(steps) > MAX_CUSTOM_STEPS:
        return {"error": f"Too many steps (max {MAX_CUSTOM_STEPS}). Keep diagrams focused."}

    # 1. Build normalized step tree keyed by canonical model IDs.
    model_classes: dict[str, type[models.Model]] = {canonical_root: root_cls}
    depth_by_step: dict[str, int] = {canonical_root: 0}
    steps_by_id: dict[str, dict[str, Any]] = {
        canonical_root: {
            "id": canonical_root,
            "parentId": None,
            "childIds": [],
            "relationship": None,
            "resolvedModelId": canonical_root,
            "visibility": "visible",
            "groupMode": "none",
            "styleTemplateId": None,
            "groupTemplateId": None,
            "label": _human_label(root_cls.__name__),
            "filter": None,
        }
    }

    for raw_step in steps:
        from_ref = str(raw_step.get("from_model") or "").strip()
        relationship = str(raw_step.get("relationship") or "").strip()
        if not from_ref or not relationship:
            return {"error": "Each step requires 'from_model' and 'relationship'."}

        parent_cls, parent_err = _resolve_accessible_model(
            user, from_ref, default_app_label=default_app_label
        )
        if parent_err or parent_cls is None:
            return {"error": parent_err or f"Parent model '{from_ref}' is not accessible."}

        parent_id = build_model_ref(parent_cls)
        if parent_id not in steps_by_id:
            return {
                "error": (
                    f"Step parent '{parent_id}' is not yet in the diagram. "
                    "Order steps from the root outward."
                )
            }

        try:
            target_cls = resolve_related_model(parent_cls, relationship, user=user)
        except GenerationStepValidationError as exc:
            return {"error": str(exc)}

        target_id = build_model_ref(target_cls)
        parent_step = steps_by_id[parent_id]

        # If the target model already exists as a node in the diagram, connect via
        # a clean reference edge instead of duplicating nodes.
        if target_id in steps_by_id:
            ref_step_id = f"{parent_id}:{relationship}:ref"
            if ref_step_id not in steps_by_id:
                parent_step["childIds"].append(ref_step_id)
                steps_by_id[ref_step_id] = {
                    "id": ref_step_id,
                    "parentId": parent_id,
                    "childIds": [],
                    "relationship": relationship,
                    "resolvedModelId": target_id,
                    "visibility": "visible",
                    "groupMode": "reference",
                    "styleTemplateId": None,
                    "groupTemplateId": None,
                    "label": None,
                    "filter": None,
                }
            continue

        model_classes[target_id] = target_cls
        depth_by_step[target_id] = depth_by_step[parent_id] + 1
        parent_step["childIds"].append(target_id)
        steps_by_id[target_id] = {
            "id": target_id,
            "parentId": parent_id,
            "childIds": [],
            "relationship": relationship,
            "resolvedModelId": target_id,
            "visibility": "visible",
            "groupMode": "none",
            "styleTemplateId": None,
            "groupTemplateId": None,
            "label": _human_label(target_cls.__name__),
            "filter": None,
        }

    # 2. Apply max-2-level grouping rule: root is a group if it has children;
    # depth-1 steps become groups only if they have non-reference children.
    for step_id, step in steps_by_id.items():
        if step["groupMode"] == "reference":
            continue
        non_ref_children = [
            cid
            for cid in step["childIds"]
            if steps_by_id[cid]["groupMode"] != "reference"
        ]
        depth = depth_by_step.get(step_id, 2)
        if depth == 0 and non_ref_children:
            step["groupMode"] = "group"
        elif depth == 1 and non_ref_children:
            step["groupMode"] = "group"

    definition = normalize_generation_definition(
        {"rootStepId": canonical_root, "stepsById": steps_by_id},
        user=user,
    )
    try:
        validate_generation_definition(canonical_root, definition, user=user)
    except GenerationStepValidationError as exc:
        return {"error": f"Invalid diagram definition: {exc}"}

    # 3. Execute live against the chosen record so we can inspect actual field
    # values and avoid displaying empty or "unknown" fields on cards.
    try:
        gen_result = GenerationEngine(
            root_model=canonical_root,
            definition=definition,
            user=user,
        ).execute(record_pk=pk)
    except Exception as exc:
        return {"error": f"Failed to execute diagram against record '{pk}': {exc}"}

    nodes_by_model_lower: dict[str, list[Any]] = {}
    for node in gen_result.nodes:
        key = f"{node.app_label}.{node.model_name}".lower()
        nodes_by_model_lower.setdefault(key, []).append(node)

    # 4. Build clean deterministic styles (native 1-line group headers + compact cards).
    style_drafts: dict[str, dict[str, Any]] = {}
    for idx, (step_id, step) in enumerate(definition["stepsById"].items()):
        if step["groupMode"] == "reference":
            continue
        model_ref = step["resolvedModelId"]
        model_cls = model_classes.get(model_ref)
        label = step.get("label") or (
            _human_label(model_cls.__name__) if model_cls else model_ref
        )
        color = _semantic_color(model_ref, index=idx)

        if step["groupMode"] == "group":
            style_drafts[step_id] = _group_style_draft(label=label, color=color)
        else:
            sample_nodes = nodes_by_model_lower.get(model_ref.lower(), [])
            subtitle_fields = (
                _pick_live_subtitle_fields(model_cls, sample_nodes)
                if model_cls is not None
                else []
            )
            has_name_field = bool(model_cls and any(f.name == "name" for f in model_cls._meta.concrete_fields))
            style_drafts[step_id] = _card_style_draft(
                label=label,
                color=color,
                title_field="name" if has_name_field else "$display",
                subtitle_fields=subtitle_fields,
            )

    record_label = str(getattr(record, "name", "") or str(record))
    layout_settings: dict[str, Any] = {
        "layoutAlgorithm": "Layered",
        "layoutDirection": "LR",
        "edgeLabels": "auto",
        "styleDrafts": style_drafts,
        "examples": [
            {
                "id": f"ex-{root_cls._meta.model_name}-{record.pk}",
                "label": record_label,
                "kind": root_cls._meta.model_name,
                "idValue": f"{root_cls._meta.app_label}:{record.pk}",
                "isDefault": True,
            }
        ],
    }

    # 5. Persist and publish as a personal template for *user*.
    template_name = _unique_template_name(user, title)
    slug_base = slugify(template_name)[:90] or "custom-diagram"
    share_slug = f"{slug_base}-{uuid.uuid4().hex[:6]}"
    now = timezone.now()

    with transaction.atomic():
        template = GenerationTemplate.objects.create(
            name=template_name,
            description=f"Generated by Nova for {record_label}.",
            root_model=canonical_root,
            export_name=share_slug,
            steps={},
            layout_settings=layout_settings,
            is_global=False,
            is_featured=False,
            owner=user,
            published_at=now,
            published_by=user,
        )
        version = GenerationTemplateVersion.objects.create(
            template=template,
            version_number=1,
            root_model=canonical_root,
            definition=definition,
            layout_settings=layout_settings,
            created_by=user,
        )
        template.draft_version = version
        template.published_version = version
        template.save(update_fields=["draft_version", "published_version"])

    clean_base = base_url.rstrip("/")
    diagram_url = (
        f"{clean_base}/generate/{quote(share_slug, safe='')}/{quote(str(record.pk), safe='')}"
    )
    builder_url = f"{clean_base}/builder?templateId={quote(str(template.id), safe='')}"
    included_models = sorted(
        {f"{node.app_label}.{node.model_name}" for node in gen_result.nodes}
    )

    return {
        "template_id": str(template.id),
        "template_name": template.name,
        "template_slug": share_slug,
        "record_id": str(record.pk),
        "record_label": record_label,
        "node_count": len(gen_result.nodes),
        "edge_count": len(gen_result.edges),
        "models_included": included_models,
        "diagram_url": diagram_url,
        "builder_url": builder_url,
    }


alist_published_templates = sync_to_async(
    list_published_templates, thread_sensitive=True
)
afind_records = sync_to_async(find_records, thread_sensitive=True)
ainspect_model_relations = sync_to_async(
    inspect_model_relations, thread_sensitive=True
)
abuild_verified_diagram_link = sync_to_async(
    build_verified_diagram_link, thread_sensitive=True
)
acreate_custom_diagram = sync_to_async(
    create_custom_diagram, thread_sensitive=True
)
