"""
Framework-agnostic, user-scoped helper functions for AI agents integrating
with django-schema-viz (PydanticAI, MCP, custom bots, etc.).

Every model and record read goes through both the QLab model registry
(``is_model_accessible_for_user``) and ``SCHEMA_VIZ["RECORD_SCOPE"]``
(``scope_model_queryset``), so agents enforce the same boundaries as the
REST API without coupling django-schema-viz to any agent framework.

Visual quality for AI-created diagrams is handled cleanly here with smart
defaults AND full opt-in control: agents can pass just the domain graph
(models + relationships) or refine ``group_mode``, ``filter``, ``styles``
(shape, color, title/subtitle fields), ``layout_direction``, ``edge_labels``,
and ``layer_labels``.
"""

from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import quote

from asgiref.sync import sync_to_async
from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db import transaction
from django.db.models import Max
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .conf import get_setting
from .models import GenerationTemplate
from .models import GenerationTemplateVersion
from .record_scope import scope_model_queryset
from .utils.model_metadata import load_db_metadata_map
from .utils.model_metadata import resolve_model_metadata
from .utils.generation_definition import GROUP_MODE_BREAKOUT
from .utils.generation_definition import GROUP_MODE_GROUP
from .utils.generation_definition import GROUP_MODE_NONE
from .utils.generation_definition import GROUP_MODE_REFERENCE
from .utils.generation_definition import build_model_ref
from .utils.generation_definition import normalize_generation_definition
from .utils.generation_definition import validate_generation_definition
from .utils.generation_engine import GenerationEngine
from .utils.generation_steps import GenerationStepValidationError
from .utils.generation_steps import resolve_related_model
from .utils.generation_steps import validate_step_filter
from .utils.qlab_access import get_accessible_models_for_user
from .utils.qlab_access import is_model_accessible_for_user

DEFAULT_MAX_TEMPLATES = 25
DEFAULT_MAX_RECORDS = 20
DEFAULT_MAX_MODELS = 50
MAX_CUSTOM_STEPS = 12
_MAX_SEARCH_FIELDS = 8
_MAX_CARD_SUBTITLE_FIELDS = 3
_MAX_EXPLICIT_SUBTITLE_FIELDS = 4
_MAX_SAMPLE_VALUES = 3
_LARGE_DIAGRAM_WARNING_THRESHOLD = 60

DIAGRAM_SHAPES: tuple[str, ...] = (
    "default",
    "server",
    "chamfer",
    "hexagon",
    "pill",
    "folder",
    "stack",
    "network",
    "cylinder",
    "diamond",
    "gateway",
    "shield",
    "cloud",
    "queue",
    "document",
    "person",
)
LAYOUT_DIRECTIONS: tuple[str, ...] = ("LR", "RL", "TB", "BT")
EDGE_LABEL_MODES: tuple[str, ...] = ("auto", "none", "all")
STEP_GROUP_MODES: tuple[str, ...] = (
    "auto",
    "group",
    "edge",
    "none",
    "breakout",
    "reference",
)

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_TRIVIAL_VERSION_RE = re.compile(r"^[01]$")

_SENSITIVE_FIELD_MARKERS = (
    "password",
    "passwd",
    "masterpw",
    "secret",
    "token",
    "key",
    "hash",
)
_CORE_RELATION_MARKERS = (
    "application",
    "service",
    "server",
    "stack",
    "cluster",
    "network",
    "subnet",
    "flavor",
    "load_balancer",
    "balancer",
    "database",
    "storage",
    "volume",
    "security",
    "firewall",
    "region",
    "zone",
    "provider",
    "cloud",
    "environment",
    "template",
    "ip",
    "port",
    "gateway",
    "queue",
)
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
    "commercial",
    "payment",
    "billable",
    "export_",
    "notification",
    "wikilink",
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
    "env_type",
    "subnet_type",
    "usage_type",
    "instance_type",
    "instance_number",
    "cpu",
    "vcpus",
    "vcpu",
    "ram",
    "memory",
    "hostname",
    "ip_address",
    "ip",
    "address_range",
    "cidr_block",
    "cidr",
    "os_version",
    "os_family",
    "code",
    "location",
    "business_criticality",
    "network_type",
    "protocol",
    "port_range",
    "severity",
    "short_name",
    "kind",
    "environment",
    "tier",
    "role",
    "version",
    "description",
)
_FIELD_DISPLAY_HINTS: dict[str, tuple[str, str]] = {
    "cpu": ("", " vCPU"),
    "vcpus": ("", " vCPU"),
    "vcpu": ("", " vCPU"),
    "cores": ("", " cores"),
    "ram": ("", " MB RAM"),
    "memory": ("", " MB"),
    "memory_mb": ("", " MB"),
    "disk": ("", " GB"),
    "disk_gb": ("", " GB"),
    "port": ("port ", ""),
    "version": ("v", ""),
}
_UNINFORMATIVE_VALUES = {"", "none", "null", "unknown", "n/a", "-", "not_enabled"}

# Domain-aligned accent colors matched strictly against model_name tokens
# (never app_label, so e.g. "configdb.flavor" won't match "db").
_SEMANTIC_PALETTE: tuple[tuple[frozenset[str], str], ...] = (
    (
        frozenset(
            {
                "businessgroup",
                "company",
                "tenant",
                "contract",
                "customer",
                "org",
                "organization",
            }
        ),
        "#E20074",
    ),
    (frozenset({"application", "landscape", "app"}), "#8B5CF6"),
    (
        frozenset({"load_balancer", "loadbalancer", "balancer", "gateway", "proxy", "vip", "ingress", "router"}),
        "#EC4899",
    ),
    (
        frozenset({"flavor", "servertemplate", "template", "image", "servicelevel", "level"}),
        "#64748B",
    ),
    (frozenset({"service", "api", "worker", "microservice", "component"}), "#10B981"),
    (frozenset({"server", "host", "vm", "compute", "machine", "node", "instance"}), "#F59E0B"),
    (
        frozenset({"stack", "cluster", "cloud", "provider", "cloudprovider", "region", "zone", "environment", "env"}),
        "#06B6D4",
    ),
    (frozenset({"subnet", "cidr", "ip", "vlan"}), "#84CC16"),
    (frozenset({"network", "vpc", "dns", "port", "nw"}), "#14B8A6"),
    (
        frozenset({"security", "firewall", "shield", "rule", "policy", "secret", "certificate", "waf", "alert"}),
        "#EF4444",
    ),
    (
        frozenset({"database", "db", "storage", "disk", "volume", "backup", "cache", "bucket"}),
        "#3B82F6",
    ),
    (frozenset({"type"}), "#64748B"),
)
_FALLBACK_COLORS = ("#8B5CF6", "#10B981", "#F59E0B", "#06B6D4", "#EC4899", "#3B82F6")

# Auto-selected shapes matched against model_name tokens. Every shape keeps a
# clean interior for card text (including the upgraded server bezel and network
# corner nodes).
_AUTO_SHAPE_HINTS: tuple[tuple[frozenset[str], str], ...] = (
    (
        frozenset(
            {
                "flavor",
                "sku",
                "spec",
                "tier",
                "plan",
                "servicelevel",
                "level",
                "tag",
                "badge",
            }
        ),
        "pill",
    ),
    (
        frozenset(
            {
                "template",
                "servertemplate",
                "document",
                "contract",
                "config",
                "configuration",
                "manifest",
                "report",
                "license",
                "runbook",
            }
        ),
        "document",
    ),
    (
        frozenset(
            {
                "security",
                "firewall",
                "acl",
                "certificate",
                "secret",
                "waf",
                "policy",
                "alert",
            }
        ),
        "shield",
    ),
    (
        frozenset(
            {"balancer", "loadbalancer", "router", "proxy", "vip", "dns"}
        ),
        "diamond",
    ),
    (
        frozenset(
            {"gateway", "ingress", "egress", "pipeline", "workflow", "endpoint", "route"}
        ),
        "gateway",
    ),
    (frozenset({"queue", "topic", "stream", "broker", "event", "kafka"}), "queue"),
    (
        frozenset(
            {
                "database",
                "db",
                "storage",
                "bucket",
                "volume",
                "volumegroup",
                "lvol",
                "pvol",
                "disk",
                "cache",
                "backup",
                "snapshot",
            }
        ),
        "cylinder",
    ),
    (frozenset({"network", "subnet", "vpc", "vlan", "cidr", "segment", "nw"}), "network"),
    (
        frozenset({"stack", "cluster", "pool", "replica", "autoscaling", "deployment"}),
        "stack",
    ),
    (
        frozenset(
            {
                "application",
                "app",
                "landscape",
                "module",
                "package",
                "workspace",
                "namespace",
                "project",
            }
        ),
        "folder",
    ),
    (
        frozenset({"service", "microservice", "api", "worker", "component"}),
        "hexagon",
    ),
    (
        frozenset(
            {
                "cloud",
                "provider",
                "cloudprovider",
                "region",
                "zone",
                "availability_zone",
                "datacenter",
                "site",
            }
        ),
        "cloud",
    ),
    (frozenset({"server", "host", "vm", "machine", "instance"}), "server"),
    (frozenset({"compute", "node", "appliance", "device", "hardware"}), "chamfer"),
    (
        frozenset(
            {"person", "user", "owner", "team", "contact", "responsible", "employee"}
        ),
        "person",
    ),
)

_SHAPE_MIN_SIZES: dict[str, tuple[int, int]] = {
    "default": (195, 64),
    "pill": (220, 74),
    "server": (220, 96),
    "chamfer": (220, 84),
    "hexagon": (245, 96),
    "folder": (225, 94),
    "stack": (225, 92),
    "network": (220, 84),
    "cylinder": (210, 114),
    "diamond": (255, 144),
    "gateway": (245, 92),
    "shield": (215, 122),
    "cloud": (235, 118),
    "queue": (235, 98),
    "document": (220, 108),
    "person": (205, 134),
}

_LOOKUP_MODEL_WORDS = frozenset(
    {
        "flavor",
        "template",
        "servertemplate",
        "image",
        "region",
        "zone",
        "provider",
        "cloudprovider",
        "servicelevel",
        "level",
        "os",
        "owner",
        "user",
        "database_type",
    }
)


def _extract_model_name(model_ref: str) -> str:
    return model_ref.split(".", 1)[-1].strip()


def _model_name_words(model_ref: str) -> list[str]:
    model_name = _extract_model_name(model_ref)
    if not model_name:
        return []
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", model_name)
    snake = re.sub(r"[-\s]+", "_", snake).lower()
    raw_words = [part for part in snake.split("_") if part]
    tokens: list[str] = []
    compact = model_name.lower()
    if compact:
        tokens.append(compact)
    if snake and snake != compact:
        tokens.append(snake)
    for word in raw_words:
        tokens.append(word)
        if word.endswith("s") and len(word) > 2:
            tokens.append(word[:-1])
    return tokens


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


def _default_layer_label(
    model_cls: type[models.Model] | None,
    step_label: str | None,
    *,
    is_root: bool,
) -> str:
    if step_label and step_label.strip():
        return step_label.strip()
    if model_cls is None:
        return "Layer"
    raw = (
        str(model_cls._meta.verbose_name)
        if is_root
        else str(model_cls._meta.verbose_name_plural)
    )
    cleaned = raw.strip()
    if not cleaned:
        return _human_label(model_cls.__name__)
    return cleaned.title() if cleaned.islower() else cleaned


def _semantic_color(model_ref: str, index: int = 0) -> str:
    tokens = set(_model_name_words(model_ref))
    for keywords, color in _SEMANTIC_PALETTE:
        if tokens & keywords:
            return color
    return _FALLBACK_COLORS[index % len(_FALLBACK_COLORS)]


def _guess_shape(model_ref: str) -> str:
    tokens = set(_model_name_words(model_ref))
    for keywords, shape in _AUTO_SHAPE_HINTS:
        if tokens & keywords:
            return shape
    return "default"


def _read_configured_style_hint(model_ref: str) -> dict[str, Any]:
    hints = get_setting("MODEL_STYLE_HINTS")
    if not isinstance(hints, dict) or not hints:
        return {}
    lower_ref = model_ref.strip().lower()
    lower_name = _extract_model_name(model_ref).lower()
    for raw_key, value in hints.items():
        if not isinstance(value, dict):
            continue
        k = str(raw_key).strip().lower()
        if k == lower_ref or k == lower_name:
            return value
    return {}


def _infer_visuals_from_fields(
    model_cls: type[models.Model] | None,
) -> tuple[str | None, str | None, str | None]:
    """Infer ``(shape, color, reason)`` from concrete scalar field names."""
    if model_cls is None:
        return None, None, None
    field_names = {
        f.name.lower() for f in model_cls._meta.concrete_fields if not f.is_relation
    }
    if field_names & {
        "cidr",
        "cidr_block",
        "address_range",
        "subnet_mask",
        "vlan_id",
        "network_type",
    }:
        return "network", "#14B8A6", "fields: network/CIDR"
    if (
        (field_names & {"cpu", "vcpus", "vcpu", "cores"})
        and (field_names & {"ram", "memory", "memory_mb"})
        and not (field_names & {"hostname", "ip_address"})
    ):
        return "pill", "#64748B", "fields: cpu, ram"
    if (field_names & {"port_range", "source_cidr"}) and (
        field_names & {"protocol", "direction"}
    ):
        return "shield", "#EF4444", "fields: firewall/security"
    if field_names & {"hostname", "ip_address", "os_version", "os_family", "instance_type"}:
        return "server", "#F59E0B", "fields: host/OS"
    if field_names & {
        "db_engine",
        "mountpoint",
        "storage_size",
        "size_gb",
        "disk_gb",
    }:
        return "cylinder", "#3B82F6", "fields: storage/database"
    if (field_names & {"email", "first_name", "last_name"}) and (
        field_names & {"username", "department"}
    ):
        return "person", "#A855F7", "fields: user/person"
    return None, None, None


def _infer_group_variant(model_ref: str, *, is_root: bool = False) -> str:
    tokens = set(_model_name_words(model_ref))
    if is_root or tokens & {
        "businessgroup",
        "company",
        "tenant",
        "contract",
        "customer",
        "org",
        "organization",
        "account",
    }:
        return "tenant"
    if tokens & {"network", "vpc", "vlan"}:
        return "network"
    if tokens & {
        "application",
        "app",
        "landscape",
        "module",
        "package",
        "workspace",
        "namespace",
        "project",
    }:
        return "package"
    return "zone"


def _infer_presentation(model_ref: str, shape: str) -> str:
    tokens = set(_model_name_words(model_ref))
    if shape == "network" or (tokens & {"subnet", "cidr", "vlan"}):
        return "subnet-bar"
    return "icon-first"


def infer_model_visuals(
    model_ref: str,
    model_cls: type[models.Model] | None = None,
    *,
    index: int = 0,
    is_breakout: bool = False,
    is_root: bool = False,
) -> dict[str, str]:
    """
    3-stage smart visual assignment:
    1. ``SCHEMA_VIZ["MODEL_STYLE_HINTS"]`` (project override)
    2. Word-token match on ``model_name``
    3. Concrete field-signature inference on *model_cls*
    4. Graph role fallback (breakout lookup -> ``chamfer`` CPU chip)
    """
    hint = _read_configured_style_hint(model_ref)
    configured_shape = str(hint.get("shape") or "").strip().lower()
    configured_color = str(hint.get("color") or "").strip()
    configured_pres = str(hint.get("presentation") or "").strip().lower()
    configured_group_variant = str(hint.get("group_variant") or "").strip().lower()

    shape: str | None = (
        configured_shape if configured_shape in DIAGRAM_SHAPES else None
    )
    color: str | None = (
        configured_color if _HEX_COLOR_RE.match(configured_color) else None
    )
    reason = "settings: MODEL_STYLE_HINTS" if (shape or color) else ""

    name_shape = _guess_shape(model_ref)
    if shape is None and name_shape != "default":
        shape = name_shape
        reason = f"model name -> {shape}"

    field_shape, field_color, field_reason = _infer_visuals_from_fields(model_cls)
    if shape is None and field_shape:
        shape = field_shape
        reason = field_reason or f"fields -> {shape}"

    if shape is None:
        if is_breakout:
            shape = "pill"
            reason = "role: shared breakout lookup"
        else:
            shape = "default"
            reason = reason or "default symbol"

    if color is None:
        tokens = set(_model_name_words(model_ref))
        palette_color = next(
            (c for keywords, c in _SEMANTIC_PALETTE if tokens & keywords),
            None,
        )
        color = palette_color or field_color or _FALLBACK_COLORS[index % len(_FALLBACK_COLORS)]

    presentation = (
        configured_pres
        if configured_pres in ("icon-first", "subnet-bar", "card")
        else _infer_presentation(model_ref, shape)
    )
    group_variant = (
        configured_group_variant
        if configured_group_variant in ("tenant", "package", "network", "zone")
        else _infer_group_variant(model_ref, is_root=is_root)
    )

    return {
        "shape": shape,
        "presentation": presentation,
        "group_variant": group_variant,
        "color": color,
        "reason": reason,
    }


def _is_lookup_model(model_ref: str) -> bool:
    return bool(set(_model_name_words(model_ref)) & _LOOKUP_MODEL_WORDS)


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


def _is_forward_single_relation(parent_model: type[models.Model], relationship: str) -> bool:
    try:
        field = parent_model._meta.get_field(relationship)
    except FieldDoesNotExist:
        return False
    return bool(
        not field.auto_created
        and getattr(field, "is_relation", False)
        and not getattr(field, "many_to_many", False)
        and not getattr(field, "one_to_many", False)
    )


def _lexical_paragraph(children: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "paragraph",
        "format": "",
        "indent": 0,
        "direction": None,
        "version": 1,
        "children": children,
    }


def _lexical_text(
    value: str, *, bold: bool = False, style: str | None = None
) -> dict[str, Any]:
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


def _lexical_data_ref(
    path: str, *, styles: dict[str, str] | None = None
) -> dict[str, Any]:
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
    shape: str = "default",
    presentation: str = "icon-first",
    use_computed_ram: bool = False,
) -> dict[str, Any]:
    resolved_shape = shape if shape in DIAGRAM_SHAPES else "default"
    resolved_pres = (
        presentation
        if presentation in ("icon-first", "subnet-bar", "card")
        else "icon-first"
    )
    children: list[dict[str, Any]] = []

    # Legacy boxed cards keep an uppercase eyebrow; icon-first and subnet-bar
    # communicate their architectural type directly through their vector symbol.
    if resolved_pres == "card":
        children.append(
            _lexical_paragraph(
                [
                    _lexical_text(
                        label.upper(),
                        bold=True,
                        style=f"font-size: 9px; letter-spacing: 0.06em; color: {color};",
                    )
                ]
            )
        )

    title_size = "11px" if resolved_pres == "subnet-bar" else "11.5px"
    children.append(
        _lexical_paragraph(
            [
                _lexical_data_ref(
                    title_field,
                    styles={"fontWeight": "700", "fontSize": title_size},
                )
            ]
        )
    )

    visible_subtitles = (
        subtitle_fields[:2] if resolved_pres in ("icon-first", "subnet-bar") else subtitle_fields
    )
    if visible_subtitles:
        sub_children: list[dict[str, Any]] = []
        muted = {"fontSize": "10px", "color": "#8e8e8e"}
        muted_css = "font-size: 10px; color: #8e8e8e;"
        for idx, field_name in enumerate(visible_subtitles):
            if idx > 0:
                sub_children.append(
                    _lexical_text(" · ", style="font-size: 10px; color: #737373;")
                )
            lower_field = field_name.lower()
            if use_computed_ram and lower_field in ("ram", "memory", "memory_mb"):
                sub_children.append(_lexical_data_ref("$ram", styles=muted))
                continue
            prefix, suffix = _FIELD_DISPLAY_HINTS.get(lower_field, ("", ""))
            if prefix:
                sub_children.append(_lexical_text(prefix, style=muted_css))
            sub_children.append(_lexical_data_ref(field_name, styles=muted))
            if suffix:
                sub_children.append(_lexical_text(suffix, style=muted_css))
        children.append(_lexical_paragraph(sub_children))

    if resolved_pres == "icon-first":
        width = 148
        height = 84
    elif resolved_pres == "subnet-bar":
        width = 224
        height = 46
    else:
        min_w, min_h = _SHAPE_MIN_SIZES.get(resolved_shape, (195, 64))
        base_w = 215 if len(visible_subtitles) >= 2 else 195
        base_h = 76 if visible_subtitles else 60
        width = max(min_w, base_w)
        height = max(min_h, base_h)

    return {
        "sourceTemplateId": None,
        "persistedTemplateId": None,
        "name": f"{label} node",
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
            "width": width,
            "height": height,
        },
        "typeSpecificData": {
            "shapeKey": resolved_shape,
            "presentation": resolved_pres,
            "accent": color,
            "borderColor": color,
        },
    }


def _group_style_draft(
    *, label: str, color: str, group_variant: str = "zone"
) -> dict[str, Any]:
    # Keep textContent=None so SchemaVIZ renders its Konva-native Swiss-Grid header.
    return {
        "sourceTemplateId": None,
        "persistedTemplateId": None,
        "name": f"{label} group",
        "textContent": None,
        "visualStyles": {},
        "dimensions": {},
        "typeSpecificData": {
            "groupVariant": group_variant,
            "accent": color,
            "borderColor": color,
        },
    }


def _is_informative_sample_value(field_name: str, raw: Any) -> bool:
    if raw is None or isinstance(raw, (dict, list, bool)):
        return False
    text = str(raw).strip()
    if not text or text.lower() in _UNINFORMATIVE_VALUES or len(text) > 40:
        return False
    if field_name.lower() == "version" and _TRIVIAL_VERSION_RE.match(text):
        return False
    return True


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
        if isinstance(
            field,
            (
                models.CharField,
                models.TextField,
                models.IntegerField,
                models.FloatField,
                models.DecimalField,
                models.GenericIPAddressField,
            ),
        ):
            scalar_names.add(field.name)

    ordered_candidates = [f for f in _DISPLAY_FIELD_PRIORITY if f in scalar_names]
    if not ordered_candidates:
        return []

    if not sample_nodes:
        return ordered_candidates[:2]

    informative: list[str] = []
    for field_name in ordered_candidates:
        has_good_value = any(
            _is_informative_sample_value(field_name, (node.fields or {}).get(field_name))
            for node in sample_nodes
        )
        if has_good_value:
            informative.append(field_name)
            if len(informative) >= _MAX_CARD_SUBTITLE_FIELDS:
                break

    return informative


def _pick_live_title_field(
    model: type[models.Model] | None,
    sample_nodes: list[Any],
    subtitle_fields: list[str],
) -> str:
    if model is None:
        return "$display"

    concrete_names = {f.name for f in model._meta.concrete_fields if not f.is_relation}
    preferred = (
        "name"
        if "name" in concrete_names
        else ("hostname" if "hostname" in concrete_names else "$display")
    )
    if preferred == "$display":
        return "$display"

    # If the model has no informative subtitle fields but __str__ carries
    # richer human-readable details (e.g. "e2-standard-4 - 4vCPU, 16 GB"),
    # use "$display" so the card isn't bare.
    if not subtitle_fields and sample_nodes:
        for node in sample_nodes:
            name_val = str((node.fields or {}).get(preferred) or "").strip()
            display_val = str(getattr(node, "display_name", "") or "").strip()
            if (
                name_val
                and display_val
                and display_val != name_val
                and len(display_val) <= 48
            ):
                return "$display"

    return preferred


def list_accessible_models(
    user,
    *,
    app_label: str | None = None,
    query: str = "",
    limit: int = DEFAULT_MAX_MODELS,
) -> dict[str, Any]:
    """List QLab-enabled Django models accessible to *user*."""
    bounded_limit = max(1, min(limit, 200))
    needle = query.strip().lower()
    entries: list[dict[str, Any]] = []

    db_metadata_map = load_db_metadata_map()
    for app_config, model in get_accessible_models_for_user(user, app_label=app_label):
        model_id = build_model_ref(model)
        verbose_name = str(model._meta.verbose_name)
        verbose_name_plural = str(model._meta.verbose_name_plural)
        meta = resolve_model_metadata(model, db_metadata_map=db_metadata_map)
        if needle:
            haystack = (
                f"{model_id} {verbose_name} {verbose_name_plural} "
                f"{meta.display_name} {meta.plural_name} {meta.category or ''} "
                f"{meta.description or ''} {app_config.label}"
            ).lower()
            if needle not in haystack:
                continue

        visuals = infer_model_visuals(model_id, model)
        entry: dict[str, Any] = {
            "model_id": model_id,
            "app_label": app_config.label,
            "model_name": model.__name__,
            "verbose_name": verbose_name,
            "verbose_name_plural": verbose_name_plural,
            "display_name": meta.display_name,
            "recommended_shape": visuals["shape"],
            "recommended_color": visuals["color"],
            "inference_reason": visuals["reason"],
        }
        if meta.category:
            entry["category"] = meta.category
        if meta.tier:
            entry["tier"] = meta.tier
        if meta.description:
            entry["description"] = meta.description
        entries.append(entry)
        if len(entries) >= bounded_limit:
            break

    return {
        "count": len(entries),
        "models": entries,
    }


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
            model._meta.pk,
            (models.AutoField, models.BigAutoField, models.IntegerField),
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


def _collect_accessible_relations(
    user, model: type[models.Model]
) -> list[dict[str, Any]]:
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
        target_ref = build_model_ref(related)
        target_lower = target_ref.lower()
        is_noisy = any(
            marker in lower or marker in target_lower
            for marker in _NOISY_RELATION_MARKERS
        )
        is_core = not is_noisy and any(
            marker in lower or marker in target_lower
            for marker in _CORE_RELATION_MARKERS
        )
        is_many = bool(
            getattr(field, "many_to_many", False)
            or getattr(field, "one_to_many", False)
        )
        relations.append(
            {
                "relationship": rel_name,
                "target_model": target_ref,
                "direction": direction,
                "many": is_many,
                "suggested_group_mode": (
                    "breakout"
                    if direction == "forward" and not is_many and _is_lookup_model(target_ref)
                    else ("group" if is_many else "edge")
                ),
                "_noisy": is_noisy,
                "_core": is_core,
            }
        )

    relations.sort(key=lambda r: (r["_noisy"], not r["_core"], r["relationship"]))
    for rel in relations:
        rel.pop("_noisy", None)
        rel.pop("_core", None)

    return relations[:30]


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

    return {
        "model": build_model_ref(model),
        "relations": _collect_accessible_relations(user, model),
    }


def inspect_model_details(
    user,
    model_ref: str,
    *,
    default_app_label: str | None = None,
    include_sample_values: bool = True,
) -> dict[str, Any]:
    """
    Return accessible relationships AND safe scalar fields (with optional
    choices and user-scoped sample values) for *model_ref*.

    Agents should prefer this over ``inspect_model_relations`` when choosing
    card subtitle fields, filters, or grouping strategies.
    """
    model, error = _resolve_accessible_model(
        user,
        model_ref,
        default_app_label=default_app_label,
    )
    if error or model is None:
        return {"error": error or "Model unavailable.", "fields": [], "relations": []}

    canonical = build_model_ref(model)
    sample_rows: list[models.Model] = []
    if include_sample_values:
        sample_rows = list(scope_model_queryset(model, user)[:15])

    fields_info: list[dict[str, Any]] = []
    priority_index = {name: idx for idx, name in enumerate(_DISPLAY_FIELD_PRIORITY)}

    for field in model._meta.concrete_fields:
        if field.is_relation:
            continue
        lower = field.name.lower()
        if any(marker in lower for marker in _SENSITIVE_FIELD_MARKERS):
            continue
        if isinstance(field, (models.BinaryField, models.FileField, models.ImageField)):
            continue

        entry: dict[str, Any] = {
            "name": field.name,
            "type": field.get_internal_type(),
        }
        raw_choices = getattr(field, "choices", None)
        if raw_choices:
            choices: list[str] = []
            for item in raw_choices:
                if isinstance(item, (tuple, list)) and item:
                    choices.append(str(item[0]))
                if len(choices) >= 12:
                    break
            if choices:
                entry["choices"] = choices

        if include_sample_values and sample_rows:
            samples: list[str] = []
            seen_samples: set[str] = set()
            for row in sample_rows:
                val = getattr(row, field.name, None)
                if val is None or isinstance(val, (dict, list)):
                    continue
                text = str(val).strip()
                if not text or text in seen_samples:
                    continue
                seen_samples.add(text)
                samples.append(text[:50])
                if len(samples) >= _MAX_SAMPLE_VALUES:
                    break
            if samples:
                entry["sample_values"] = samples

        fields_info.append(entry)

    fields_info.sort(
        key=lambda f: (
            0 if f["name"] in ("name", "hostname", "title") else 1,
            priority_index.get(f["name"], 999),
            f["name"],
        )
    )

    display_examples = [str(row)[:60] for row in sample_rows[:3]]
    visuals = infer_model_visuals(canonical, model)
    meta = resolve_model_metadata(model)
    result: dict[str, Any] = {
        "model": canonical,
        "verbose_name": str(model._meta.verbose_name),
        "verbose_name_plural": str(model._meta.verbose_name_plural),
        "display_name": meta.display_name,
        "recommended_shape": visuals["shape"],
        "recommended_color": visuals["color"],
        "inference_reason": visuals["reason"],
        "display_examples": display_examples,
        "fields": fields_info[:14],
        "relations": _collect_accessible_relations(user, model)[:20],
    }
    if meta.category:
        result["category"] = meta.category
    if meta.tier:
        result["tier"] = meta.tier
    if meta.description:
        result["description"] = meta.description
    return result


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


def _unique_template_name(
    user, base_name: str, *, exclude_template_id: Any = None
) -> str:
    candidate = base_name.strip()[:180] or "Custom Diagram"
    qs = GenerationTemplate.objects.filter(owner=user, is_global=False)
    if exclude_template_id is not None:
        qs = qs.exclude(pk=exclude_template_id)
    existing = set(qs.values_list("name", flat=True))
    existing_lower = {name.lower() for name in existing}
    if candidate.lower() not in existing_lower:
        return candidate
    for idx in range(2, 100):
        numbered = f"{candidate} ({idx})"
        if numbered.lower() not in existing_lower:
            return numbered
    return f"{candidate} ({uuid.uuid4().hex[:6]})"


def _normalize_style_overrides(
    user,
    raw_styles: dict[str, dict[str, Any]] | None,
    *,
    default_app_label: str | None,
) -> tuple[dict[str, dict[str, Any]], str | None]:
    if not raw_styles:
        return {}, None
    if not isinstance(raw_styles, dict):
        return {}, "styles must be an object keyed by model name."

    normalized: dict[str, dict[str, Any]] = {}
    for model_key, raw_spec in raw_styles.items():
        if not isinstance(raw_spec, dict):
            return {}, f"Style entry for '{model_key}' must be an object."
        cls, err = _resolve_accessible_model(
            user, str(model_key), default_app_label=default_app_label
        )
        canonical_key = build_model_ref(cls) if (not err and cls) else str(model_key).strip()
        spec: dict[str, Any] = {}

        if raw_spec.get("shape") is not None:
            shape = str(raw_spec["shape"]).strip().lower()
            if shape not in DIAGRAM_SHAPES:
                return {}, (
                    f"Unsupported shape '{shape}' for '{canonical_key}'. "
                    f"Choose one of: {', '.join(DIAGRAM_SHAPES)}."
                )
            spec["shape"] = shape

        if raw_spec.get("color") is not None:
            color = str(raw_spec["color"]).strip()
            if not _HEX_COLOR_RE.match(color):
                return {}, f"Invalid hex color '{color}' for '{canonical_key}'. Use #rrggbb."
            spec["color"] = color

        if raw_spec.get("label") is not None:
            lbl = str(raw_spec["label"]).strip()
            if lbl:
                spec["label"] = lbl

        if raw_spec.get("title_field") is not None:
            tf = str(raw_spec["title_field"]).strip()
            if tf:
                spec["title_field"] = tf

        raw_sub = raw_spec.get("subtitle_fields")
        if raw_sub is None and "fields" in raw_spec:
            raw_sub = raw_spec.get("fields")
        if raw_sub is not None:
            if not isinstance(raw_sub, list):
                return {}, f"subtitle_fields for '{canonical_key}' must be a list of field names."
            cleaned_fields = [
                str(f).strip()
                for f in raw_sub[:_MAX_EXPLICIT_SUBTITLE_FIELDS]
                if str(f).strip()
            ]
            spec["subtitle_fields"] = cleaned_fields

        normalized[canonical_key.lower()] = spec

    return normalized, None


def _normalize_layer_labels(
    user,
    raw_layer_labels: dict[str, str] | None,
    *,
    default_app_label: str | None,
) -> dict[str, str]:
    if not isinstance(raw_layer_labels, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in raw_layer_labels.items():
        label = str(value or "").strip()
        if not label:
            continue
        raw_key = str(key).strip()
        result[raw_key.lower()] = label
        cls, err = _resolve_accessible_model(
            user, raw_key, default_app_label=default_app_label
        )
        if not err and cls is not None:
            result[build_model_ref(cls).lower()] = label
    return result


_FILTER_OP_ALIASES: dict[str, str] = {
    "eq": "is",
    "equals": "is",
    "==": "is",
    "ne": "is_not",
    "neq": "is_not",
    "not_equals": "is_not",
    "!=": "is_not",
    "contains": "icontains",
}


def _normalize_step_filter(raw_filter: Any) -> dict[str, Any] | None:
    if not raw_filter:
        return None
    if not isinstance(raw_filter, dict):
        return raw_filter  # Let validate_step_filter raise a clean error.

    def _fix_node(node: Any) -> Any:
        if isinstance(node, list):
            return [_fix_node(item) for item in node]
        if not isinstance(node, dict):
            return node
        updated = {k: _fix_node(v) for k, v in node.items()}
        if "op" in updated and isinstance(updated["op"], str):
            alias = _FILTER_OP_ALIASES.get(updated["op"].strip().lower())
            if alias:
                updated["op"] = alias
        return updated

    fixed = _fix_node(raw_filter)
    # Allow LLMs to pass a single condition dict without wrapping in andOperation.
    if (
        isinstance(fixed, dict)
        and "field" in fixed
        and "op" in fixed
        and not any(
            k in fixed
            for k in (
                "andOperation",
                "orOperation",
                "notOperation",
                "and_operation",
                "or_operation",
                "not_operation",
            )
        )
    ):
        return {"andOperation": [fixed]}
    return fixed


def _build_steps_definition(
    user,
    *,
    root_cls: type[models.Model],
    steps: list[dict[str, Any]],
    root_label: str | None,
    root_group_mode: str,
    default_app_label: str | None,
) -> tuple[
    dict[str, Any] | None,
    dict[str, type[models.Model]],
    dict[str, str],
    set[str],
    set[str],
    str | None,
]:
    """
    Compile user/LLM step list into a validated generation definition.

    Returns ``(definition, model_classes, step_layer_labels, auto_step_ids,
    forward_fk_step_ids, error)``.
    """
    if len(steps) > MAX_CUSTOM_STEPS:
        return (
            None,
            {},
            {},
            set(),
            set(),
            f"Too many steps (max {MAX_CUSTOM_STEPS}). Keep diagrams focused.",
        )

    canonical_root = build_model_ref(root_cls)
    model_classes: dict[str, type[models.Model]] = {canonical_root: root_cls}
    depth_by_step: dict[str, int] = {canonical_root: 0}
    step_layer_labels: dict[str, str] = {}
    auto_step_ids: set[str] = set()
    forward_fk_step_ids: set[str] = set()

    normalized_root_mode = (root_group_mode or "auto").strip().lower()
    if normalized_root_mode not in ("auto", "group", "edge", "none"):
        return (
            None,
            {},
            {},
            set(),
            set(),
            f"Invalid root_group_mode '{root_group_mode}'. Use 'auto', 'group', or 'edge'.",
        )
    if normalized_root_mode == "auto":
        auto_step_ids.add(canonical_root)

    steps_by_id: dict[str, dict[str, Any]] = {
        canonical_root: {
            "id": canonical_root,
            "parentId": None,
            "childIds": [],
            "relationship": None,
            "resolvedModelId": canonical_root,
            "visibility": "visible",
            "groupMode": (
                GROUP_MODE_GROUP if normalized_root_mode == "group" else GROUP_MODE_NONE
            ),
            "styleTemplateId": None,
            "groupTemplateId": None,
            "label": (root_label or "").strip() or _human_label(root_cls.__name__),
            "filter": None,
        }
    }

    for raw_step in steps:
        from_ref = str(raw_step.get("from_model") or "").strip()
        relationship = str(raw_step.get("relationship") or "").strip()
        if not from_ref or not relationship:
            return (
                None,
                {},
                {},
                set(),
                set(),
                "Each step requires 'from_model' and 'relationship'.",
            )

        requested_mode = str(raw_step.get("group_mode") or "auto").strip().lower()
        if requested_mode not in STEP_GROUP_MODES:
            return (
                None,
                {},
                {},
                set(),
                set(),
                f"Invalid group_mode '{requested_mode}' for '{from_ref}.{relationship}'. "
                f"Use one of: {', '.join(STEP_GROUP_MODES)}.",
            )

        parent_cls, parent_err = _resolve_accessible_model(
            user, from_ref, default_app_label=default_app_label
        )
        if parent_err or parent_cls is None:
            return (
                None,
                {},
                {},
                set(),
                set(),
                parent_err or f"Parent model '{from_ref}' is not accessible.",
            )

        parent_id = build_model_ref(parent_cls)
        if parent_id not in steps_by_id:
            return (
                None,
                {},
                {},
                set(),
                set(),
                (
                    f"Step parent '{parent_id}' is not yet in the diagram. "
                    "Order steps from the root outward."
                ),
            )

        try:
            target_cls = resolve_related_model(parent_cls, relationship, user=user)
        except GenerationStepValidationError as exc:
            return None, {}, {}, set(), set(), str(exc)

        target_id = build_model_ref(target_cls)
        parent_step = steps_by_id[parent_id]
        raw_filter = _normalize_step_filter(raw_step.get("filter"))
        if raw_filter:
            try:
                validate_step_filter(target_cls, raw_filter)
            except GenerationStepValidationError as exc:
                return (
                    None,
                    {},
                    {},
                    set(),
                    set(),
                    f"Invalid filter on '{target_id}': {exc}",
                )

        # If target already exists as a node, or caller explicitly requested a reference edge:
        if target_id in steps_by_id or requested_mode == "reference":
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
                    "groupMode": GROUP_MODE_REFERENCE,
                    "styleTemplateId": None,
                    "groupTemplateId": None,
                    "label": (str(raw_step.get("label") or "").strip() or None),
                    "filter": raw_filter or None,
                }
            continue

        model_classes[target_id] = target_cls
        depth_by_step[target_id] = depth_by_step[parent_id] + 1
        parent_step["childIds"].append(target_id)

        if _is_forward_single_relation(parent_cls, relationship):
            forward_fk_step_ids.add(target_id)

        if requested_mode == "auto":
            auto_step_ids.add(target_id)
            initial_mode = GROUP_MODE_NONE
        elif requested_mode in ("edge", "none"):
            initial_mode = GROUP_MODE_NONE
        elif requested_mode == "group":
            initial_mode = GROUP_MODE_GROUP
        else:
            initial_mode = GROUP_MODE_BREAKOUT

        explicit_label = str(raw_step.get("label") or "").strip()
        explicit_layer = str(raw_step.get("layer_label") or "").strip()
        if explicit_layer:
            step_layer_labels[target_id] = explicit_layer

        steps_by_id[target_id] = {
            "id": target_id,
            "parentId": parent_id,
            "childIds": [],
            "relationship": relationship,
            "resolvedModelId": target_id,
            "visibility": "visible",
            "groupMode": initial_mode,
            "styleTemplateId": None,
            "groupTemplateId": None,
            "label": explicit_label or _human_label(target_cls.__name__),
            "filter": raw_filter or None,
        }

    # Auto-breakout for lookup leaf models reached via forward FK (e.g. Server -> Flavor).
    for step_id in list(auto_step_ids):
        step = steps_by_id[step_id]
        depth = depth_by_step.get(step_id, 0)
        if (
            depth >= 2
            and not step["childIds"]
            and step_id in forward_fk_step_ids
            and _is_lookup_model(step["resolvedModelId"])
        ):
            step["groupMode"] = GROUP_MODE_BREAKOUT

    # Max-2-level auto-grouping: root and depth-1 nodes become groups when they
    # have non-reference, non-breakout children nested beneath them.
    for step_id, step in steps_by_id.items():
        if step_id not in auto_step_ids:
            continue
        if step["groupMode"] in (GROUP_MODE_REFERENCE, GROUP_MODE_BREAKOUT):
            continue
        structural_children = [
            cid
            for cid in step["childIds"]
            if steps_by_id[cid]["groupMode"]
            not in (GROUP_MODE_REFERENCE, GROUP_MODE_BREAKOUT)
        ]
        depth = depth_by_step.get(step_id, 2)
        if depth in (0, 1) and structural_children:
            step["groupMode"] = GROUP_MODE_GROUP

    # Guardrail 1: never render a leaf step (no nested children) as an empty
    # dashed group container. If a caller explicitly passed group_mode="group"
    # on a leaf (intending to nest it inside its parent), downgrade the leaf to
    # a shaped symbol/card and ensure its parent is a group container instead.
    # Guardrail 2: at depth >= 2, avoid wrapping a single forward-FK target
    # (e.g. Service -> Server) in an extra nested box — render a clean
    # horizontal symbol chain inside the enclosing Application/Stack zone.
    for step_id, step in steps_by_id.items():
        if step_id == canonical_root or step["groupMode"] != GROUP_MODE_GROUP:
            continue
        structural_children = [
            cid
            for cid in step["childIds"]
            if steps_by_id[cid]["groupMode"]
            not in (GROUP_MODE_REFERENCE, GROUP_MODE_BREAKOUT)
        ]
        if not structural_children:
            step["groupMode"] = GROUP_MODE_NONE
            parent_id = step.get("parentId")
            if (
                parent_id
                and parent_id in steps_by_id
                and steps_by_id[parent_id]["groupMode"] == GROUP_MODE_NONE
            ):
                steps_by_id[parent_id]["groupMode"] = GROUP_MODE_GROUP
        elif depth_by_step.get(step_id, 0) >= 2 and all(
            cid in forward_fk_step_ids for cid in structural_children
        ):
            step["groupMode"] = GROUP_MODE_NONE

    definition = normalize_generation_definition(
        {
            "rootStepId": canonical_root,
            "stepsById": steps_by_id,
            "autoLinkReferences": True,
        },
        user=user,
    )
    try:
        validate_generation_definition(canonical_root, definition, user=user)
    except GenerationStepValidationError as exc:
        return None, {}, {}, set(), set(), f"Invalid diagram definition: {exc}"

    return (
        definition,
        model_classes,
        step_layer_labels,
        auto_step_ids,
        forward_fk_step_ids,
        None,
    )


def _auto_promote_shared_live_lookups(
    *,
    canonical_root: str,
    definition: dict[str, Any],
    gen_result: Any,
    auto_step_ids: set[str],
    forward_fk_step_ids: set[str],
    user,
    record_pk: str,
) -> tuple[dict[str, Any], Any, list[str]]:
    """
    If an auto-styled leaf step reached via a forward FK renders the same
    record inside 2+ different containers, promote it to ``breakout`` so the
    shared lookup appears once with clean edges instead of being duplicated.
    """
    steps_by_id = definition.get("stepsById") or {}
    candidate_steps = {
        step_id
        for step_id in auto_step_ids
        if step_id in forward_fk_step_ids
        and step_id in steps_by_id
        and steps_by_id[step_id].get("groupMode") == GROUP_MODE_NONE
        and not steps_by_id[step_id].get("childIds")
    }
    if not candidate_steps:
        return definition, gen_result, []

    occurrences_by_step: dict[str, dict[str, int]] = {}
    for node in gen_result.nodes:
        if not node.parent_id:
            continue
        for ui_id in getattr(node, "step_ui_ids", None) or ():
            if ui_id in candidate_steps:
                bucket = occurrences_by_step.setdefault(ui_id, {})
                pk_key = str(node.record_pk)
                bucket[pk_key] = bucket.get(pk_key, 0) + 1

    promoted: list[str] = []
    for step_id, pk_counts in occurrences_by_step.items():
        if any(count >= 2 for count in pk_counts.values()):
            steps_by_id[step_id]["groupMode"] = GROUP_MODE_BREAKOUT
            promoted.append(step_id)

    if not promoted:
        return definition, gen_result, []

    # Re-evaluate depth-1 auto groups: if a depth-1 group only had promoted
    # breakout children left, turn it back into a rich card instead of an empty box.
    root_step_id = definition["rootStepId"]
    for step_id, step in steps_by_id.items():
        if step_id == root_step_id or step_id not in auto_step_ids:
            continue
        if step.get("groupMode") != GROUP_MODE_GROUP:
            continue
        remaining_nested = [
            cid
            for cid in step.get("childIds", [])
            if steps_by_id.get(cid, {}).get("groupMode")
            not in (GROUP_MODE_REFERENCE, GROUP_MODE_BREAKOUT)
        ]
        if not remaining_nested:
            step["groupMode"] = GROUP_MODE_NONE

    rerun = GenerationEngine(
        root_model=canonical_root,
        definition=definition,
        user=user,
    ).execute(record_pk=record_pk)
    notes = [
        f"Promoted shared lookup '{step_id}' to breakout so duplicate nodes are unified."
        for step_id in promoted
    ]
    return definition, rerun, notes


def _compile_layout_and_diagnostics(
    *,
    canonical_root: str,
    root_cls: type[models.Model],
    record: models.Model,
    definition: dict[str, Any],
    gen_result: Any,
    model_classes: dict[str, type[models.Model]],
    style_overrides: dict[str, dict[str, Any]],
    step_layer_labels: dict[str, str],
    layer_labels: dict[str, str],
    layout_direction: str,
    edge_labels: str,
    extra_notes: list[str],
) -> tuple[dict[str, Any], dict[str, int], list[str]]:
    nodes_by_model_lower: dict[str, list[Any]] = {}
    counts_by_model: dict[str, int] = {}
    steps_with_nodes: set[str] = set()
    for node in gen_result.nodes:
        model_key = f"{node.app_label}.{node.model_name}"
        nodes_by_model_lower.setdefault(model_key.lower(), []).append(node)
        counts_by_model[model_key] = counts_by_model.get(model_key, 0) + 1
        for ui_id in getattr(node, "step_ui_ids", None) or ():
            steps_with_nodes.add(ui_id)

    root_step_id = definition["rootStepId"]
    style_drafts: dict[str, dict[str, Any]] = {}
    layers_payload: list[dict[str, Any]] = []
    warnings: list[str] = list(extra_notes)

    for idx, (step_id, step) in enumerate(definition["stepsById"].items()):
        if step["groupMode"] == GROUP_MODE_REFERENCE:
            continue
        model_ref = step["resolvedModelId"]
        model_cls = model_classes.get(model_ref)
        if model_cls is None and "." in model_ref:
            try:
                app_l, mod_n = model_ref.split(".", 1)
                model_cls = apps.get_model(app_l, mod_n)
            except LookupError:
                model_cls = None

        override = style_overrides.get(model_ref.lower()) or style_overrides.get(
            step_id.lower(), {}
        )
        label = (
            override.get("label")
            or step.get("label")
            or (_human_label(model_cls.__name__) if model_cls else model_ref)
        )
        visuals = infer_model_visuals(
            model_ref,
            model_cls,
            index=idx,
            is_breakout=(step["groupMode"] == GROUP_MODE_BREAKOUT),
            is_root=(step_id == root_step_id),
        )
        color = override.get("color") or visuals["color"]

        resolved_layer_label = (
            layer_labels.get(step_id.lower())
            or layer_labels.get(model_ref.lower())
            or step_layer_labels.get(step_id)
            or _default_layer_label(
                model_cls,
                label,
                is_root=(step_id == root_step_id),
            )
        )
        layers_payload.append(
            {
                "id": f"layer-{step_id}",
                "label": resolved_layer_label,
            }
        )

        if step["groupMode"] == GROUP_MODE_GROUP:
            style_drafts[step_id] = _group_style_draft(
                label=label,
                color=color,
                group_variant=visuals["group_variant"],
            )
        else:
            sample_nodes = nodes_by_model_lower.get(model_ref.lower(), [])
            if "subtitle_fields" in override:
                subtitle_fields = list(override["subtitle_fields"])
            elif model_cls is not None:
                subtitle_fields = _pick_live_subtitle_fields(model_cls, sample_nodes)
                # For icon-first nodes that already display a live status dot
                # from `state`/`status`, prioritize richer descriptors (OS/type/usage)
                # when available so the 2-line caption isn't redundant.
                if (
                    visuals["presentation"] == "icon-first"
                    and len(subtitle_fields) >= 3
                    and subtitle_fields[0].lower() in ("state", "status")
                ):
                    subtitle_fields = subtitle_fields[1:3]
            else:
                subtitle_fields = []

            title_field = override.get("title_field") or _pick_live_title_field(
                model_cls, sample_nodes, subtitle_fields
            )
            shape = override.get("shape") or visuals["shape"]
            presentation = (
                "subnet-bar"
                if shape == "network" and visuals["presentation"] == "subnet-bar"
                else visuals["presentation"]
            )
            has_numeric_ram = any(
                isinstance((node.fields or {}).get(f), (int, float))
                and not isinstance((node.fields or {}).get(f), bool)
                and (node.fields or {}).get(f, 0) >= 1024
                for node in sample_nodes
                for f in ("ram", "memory", "memory_mb")
            )
            style_drafts[step_id] = _card_style_draft(
                label=label,
                color=color,
                title_field=title_field,
                subtitle_fields=subtitle_fields,
                shape=shape,
                presentation=presentation,
                use_computed_ram=has_numeric_ram,
            )

        if (
            step_id != root_step_id
            and step_id not in steps_with_nodes
            and model_ref.lower() not in nodes_by_model_lower
        ):
            warnings.append(
                f"Step '{step_id}' ({step.get('relationship')}) matched 0 records for this record."
            )

    if len(gen_result.nodes) > _LARGE_DIAGRAM_WARNING_THRESHOLD:
        warnings.append(
            f"Diagram contains {len(gen_result.nodes)} nodes; consider adding a step filter "
            "or removing detail steps to keep it readable."
        )

    record_label = str(getattr(record, "name", "") or str(record))
    layout_settings: dict[str, Any] = {
        "layoutAlgorithm": "Layered",
        "layoutDirection": layout_direction,
        "edgeLabels": edge_labels,
        "layers": layers_payload,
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
    return layout_settings, counts_by_model, warnings


def create_custom_diagram(
    user,
    *,
    title: str,
    root_model: str,
    record_id: str,
    steps: list[dict[str, Any]],
    base_url: str,
    default_app_label: str | None = None,
    styles: dict[str, dict[str, Any]] | None = None,
    layout_direction: str = "LR",
    edge_labels: str = "auto",
    layer_labels: dict[str, str] | None = None,
    root_label: str | None = None,
    root_group_mode: str = "auto",
) -> dict[str, Any]:
    """
    Build, validate, style, and publish a personal SchemaVIZ diagram from
    scratch for *user*.

    Each item in *steps* needs ``{"from_model": ..., "relationship": ...}``
    and may optionally specify ``group_mode`` (``auto|group|edge|breakout|reference``),
    ``label``, ``layer_label``, and ``filter``. Optional *styles* overrides
    ``shape``, ``color``, ``label``, ``title_field``, and ``subtitle_fields``
    per model.
    """
    direction = (layout_direction or "LR").strip().upper()
    if direction not in LAYOUT_DIRECTIONS:
        return {
            "error": f"Invalid layout_direction '{layout_direction}'. Use one of: {', '.join(LAYOUT_DIRECTIONS)}."
        }
    edge_label_mode = (edge_labels or "auto").strip().lower()
    if edge_label_mode not in EDGE_LABEL_MODES:
        return {
            "error": f"Invalid edge_labels '{edge_labels}'. Use one of: {', '.join(EDGE_LABEL_MODES)}."
        }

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

    style_overrides, style_err = _normalize_style_overrides(
        user, styles, default_app_label=default_app_label
    )
    if style_err:
        return {"error": style_err}

    normalized_layer_labels = _normalize_layer_labels(
        user, layer_labels, default_app_label=default_app_label
    )

    (
        definition,
        model_classes,
        step_layer_labels,
        auto_step_ids,
        forward_fk_step_ids,
        def_err,
    ) = _build_steps_definition(
        user,
        root_cls=root_cls,
        steps=steps,
        root_label=root_label,
        root_group_mode=root_group_mode,
        default_app_label=default_app_label,
    )
    if def_err or definition is None:
        return {"error": def_err or "Invalid diagram definition."}

    try:
        gen_result = GenerationEngine(
            root_model=canonical_root,
            definition=definition,
            user=user,
        ).execute(record_pk=pk)
    except Exception as exc:
        return {"error": f"Failed to execute diagram against record '{pk}': {exc}"}

    definition, gen_result, auto_notes = _auto_promote_shared_live_lookups(
        canonical_root=canonical_root,
        definition=definition,
        gen_result=gen_result,
        auto_step_ids=auto_step_ids,
        forward_fk_step_ids=forward_fk_step_ids,
        user=user,
        record_pk=pk,
    )

    layout_settings, counts_by_model, warnings = _compile_layout_and_diagnostics(
        canonical_root=canonical_root,
        root_cls=root_cls,
        record=record,
        definition=definition,
        gen_result=gen_result,
        model_classes=model_classes,
        style_overrides=style_overrides,
        step_layer_labels=step_layer_labels,
        layer_labels=normalized_layer_labels,
        layout_direction=direction,
        edge_labels=edge_label_mode,
        extra_notes=auto_notes,
    )

    record_label = str(getattr(record, "name", "") or str(record))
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
        "version_number": 1,
        "record_id": str(record.pk),
        "record_label": record_label,
        "node_count": len(gen_result.nodes),
        "edge_count": len(gen_result.edges),
        "models_included": included_models,
        "counts_by_model": counts_by_model,
        "layout_direction": direction,
        "edge_labels": edge_label_mode,
        "layers": layout_settings["layers"],
        "warnings": warnings,
        "diagram_url": diagram_url,
        "builder_url": builder_url,
    }


def _extract_existing_record_pk(layout_settings: dict[str, Any] | None) -> str | None:
    if not isinstance(layout_settings, dict):
        return None
    examples = layout_settings.get("examples")
    if not isinstance(examples, list):
        return None
    for ex in examples:
        if not isinstance(ex, dict):
            continue
        id_value = str(ex.get("idValue") or "").strip()
        if ":" in id_value:
            return id_value.split(":", 1)[1].strip() or None
        if id_value:
            return id_value
    return None


def update_custom_diagram(
    user,
    *,
    template_id: str,
    base_url: str,
    title: str | None = None,
    record_id: str | None = None,
    steps: list[dict[str, Any]] | None = None,
    styles: dict[str, dict[str, Any]] | None = None,
    layout_direction: str | None = None,
    edge_labels: str | None = None,
    layer_labels: dict[str, str] | None = None,
    root_label: str | None = None,
    root_group_mode: str = "auto",
    default_app_label: str | None = None,
) -> dict[str, Any]:
    """
    Publish a new version of an existing personal diagram owned by *user*.

    Omitted parameters preserve the current template's settings so callers can
    iteratively refine layout direction, layer labels, styles, or steps while
    keeping the exact same share URL.
    """
    template = (
        GenerationTemplate.objects.select_related("published_version", "draft_version")
        .filter(pk=template_id, owner=user, is_global=False)
        .first()
    )
    if template is None:
        return {
            "error": f"Personal diagram template '{template_id}' was not found or is not editable."
        }

    current_version = template.published_version or template.draft_version
    if current_version is None:
        return {"error": f"Template '{template_id}' has no existing version to update."}

    existing_layout = (
        current_version.layout_settings
        if isinstance(current_version.layout_settings, dict)
        else {}
    )
    direction = (
        (layout_direction or existing_layout.get("layoutDirection") or "LR")
        .strip()
        .upper()
    )
    if direction not in LAYOUT_DIRECTIONS:
        return {
            "error": f"Invalid layout_direction '{direction}'. Use one of: {', '.join(LAYOUT_DIRECTIONS)}."
        }
    edge_label_mode = (
        (edge_labels or existing_layout.get("edgeLabels") or "auto").strip().lower()
    )
    if edge_label_mode not in EDGE_LABEL_MODES:
        return {
            "error": f"Invalid edge_labels '{edge_label_mode}'. Use one of: {', '.join(EDGE_LABEL_MODES)}."
        }

    canonical_root = current_version.root_model or template.root_model
    root_cls, error = _resolve_accessible_model(
        user, canonical_root, default_app_label=default_app_label
    )
    if error or root_cls is None:
        return {"error": error or "Root model is not accessible."}
    canonical_root = build_model_ref(root_cls)

    pk = str(record_id or _extract_existing_record_pk(existing_layout) or "").strip()
    if not pk:
        return {"error": "record_id is required to update this diagram."}

    record = scope_model_queryset(root_cls, user).filter(pk=pk).first()
    if record is None:
        return {
            "error": f"Record '{pk}' of '{canonical_root}' was not found or is not accessible."
        }

    style_overrides, style_err = _normalize_style_overrides(
        user, styles, default_app_label=default_app_label
    )
    if style_err:
        return {"error": style_err}

    # Preserve existing custom layer labels unless explicitly overridden.
    merged_layer_labels: dict[str, str] = {}
    for entry in existing_layout.get("layers") or []:
        if isinstance(entry, dict) and entry.get("id") and entry.get("label"):
            raw_id = str(entry["id"])
            step_key = raw_id.removeprefix("layer-")
            merged_layer_labels[step_key.lower()] = str(entry["label"])
    merged_layer_labels.update(
        _normalize_layer_labels(user, layer_labels, default_app_label=default_app_label)
    )

    if steps is not None:
        (
            definition,
            model_classes,
            step_layer_labels,
            auto_step_ids,
            forward_fk_step_ids,
            def_err,
        ) = _build_steps_definition(
            user,
            root_cls=root_cls,
            steps=steps,
            root_label=root_label,
            root_group_mode=root_group_mode,
            default_app_label=default_app_label,
        )
        if def_err or definition is None:
            return {"error": def_err or "Invalid diagram definition."}
    else:
        definition = normalize_generation_definition(
            current_version.definition, user=user
        )
        if root_label and definition.get("rootStepId") in definition.get("stepsById", {}):
            definition["stepsById"][definition["rootStepId"]]["label"] = (
                root_label.strip()
            )
        model_classes = {canonical_root: root_cls}
        step_layer_labels = {}
        auto_step_ids = set()
        forward_fk_step_ids = set()

    try:
        gen_result = GenerationEngine(
            root_model=canonical_root,
            definition=definition,
            user=user,
        ).execute(record_pk=pk)
    except Exception as exc:
        return {"error": f"Failed to execute diagram against record '{pk}': {exc}"}

    definition, gen_result, auto_notes = _auto_promote_shared_live_lookups(
        canonical_root=canonical_root,
        definition=definition,
        gen_result=gen_result,
        auto_step_ids=auto_step_ids,
        forward_fk_step_ids=forward_fk_step_ids,
        user=user,
        record_pk=pk,
    )

    layout_settings, counts_by_model, warnings = _compile_layout_and_diagnostics(
        canonical_root=canonical_root,
        root_cls=root_cls,
        record=record,
        definition=definition,
        gen_result=gen_result,
        model_classes=model_classes,
        style_overrides=style_overrides,
        step_layer_labels=step_layer_labels,
        layer_labels=merged_layer_labels,
        layout_direction=direction,
        edge_labels=edge_label_mode,
        extra_notes=auto_notes,
    )

    # Preserve previously customized styleDrafts for steps not overridden in
    # this update, as long as the step kept the same group/card kind.
    existing_drafts = existing_layout.get("styleDrafts")
    if isinstance(existing_drafts, dict):
        for step_id, step in definition.get("stepsById", {}).items():
            if step["groupMode"] == GROUP_MODE_REFERENCE:
                continue
            model_ref = step["resolvedModelId"]
            if (
                step_id.lower() in style_overrides
                or model_ref.lower() in style_overrides
            ):
                continue
            prev_draft = existing_drafts.get(step_id)
            if not isinstance(prev_draft, dict):
                continue
            is_group = step["groupMode"] == GROUP_MODE_GROUP
            prev_is_group = prev_draft.get("textContent") is None
            if is_group == prev_is_group:
                layout_settings["styleDrafts"][step_id] = prev_draft

    now = timezone.now()
    with transaction.atomic():
        latest_number = (
            template.versions.aggregate(max_v=Max("version_number"))["max_v"] or 0
        )
        next_version = latest_number + 1
        version = GenerationTemplateVersion.objects.create(
            template=template,
            version_number=next_version,
            root_model=canonical_root,
            definition=definition,
            layout_settings=layout_settings,
            created_by=user,
        )
        if title and title.strip() and title.strip() != template.name:
            template.name = _unique_template_name(
                user, title, exclude_template_id=template.pk
            )
        if not template.export_name:
            slug_base = slugify(template.name)[:90] or "custom-diagram"
            template.export_name = f"{slug_base}-{uuid.uuid4().hex[:6]}"
        template.layout_settings = layout_settings
        template.draft_version = version
        template.published_version = version
        template.published_at = now
        template.published_by = user
        template.save()

    record_label = str(getattr(record, "name", "") or str(record))
    clean_base = base_url.rstrip("/")
    share_slug = template.export_name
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
        "version_number": next_version,
        "record_id": str(record.pk),
        "record_label": record_label,
        "node_count": len(gen_result.nodes),
        "edge_count": len(gen_result.edges),
        "models_included": included_models,
        "counts_by_model": counts_by_model,
        "layout_direction": direction,
        "edge_labels": edge_label_mode,
        "layers": layout_settings["layers"],
        "warnings": warnings,
        "diagram_url": diagram_url,
        "builder_url": builder_url,
    }


alist_accessible_models = sync_to_async(
    list_accessible_models, thread_sensitive=True
)
alist_published_templates = sync_to_async(
    list_published_templates, thread_sensitive=True
)
afind_records = sync_to_async(find_records, thread_sensitive=True)
ainspect_model_relations = sync_to_async(
    inspect_model_relations, thread_sensitive=True
)
ainspect_model_details = sync_to_async(
    inspect_model_details, thread_sensitive=True
)
abuild_verified_diagram_link = sync_to_async(
    build_verified_diagram_link, thread_sensitive=True
)
acreate_custom_diagram = sync_to_async(
    create_custom_diagram, thread_sensitive=True
)
aupdate_custom_diagram = sync_to_async(
    update_custom_diagram, thread_sensitive=True
)
