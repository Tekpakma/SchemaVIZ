"""
Reusable PydanticAI toolset & input models shipped directly by django-schema-viz.

Host applications (such as COSMOS Nova) only need to wire their dependency
accessors (``get_user``, ``get_base_url``, optional ``report_status``) into
:func:`register_schema_viz_tools` instead of maintaining duplicate tool
schemas, Pydantic models, or prompt instructions.

``pydantic-ai`` is imported lazily / optionally so ``django-schema-viz`` does
not require ``pydantic-ai`` as a hard dependency for non-agent installs.
"""

import inspect
from collections.abc import Awaitable
from collections.abc import Callable
from typing import Any
from typing import Generic
from typing import Literal
from typing import TypeVar

from pydantic import BaseModel
from pydantic import Field

from .agent_tools import abuild_verified_diagram_link
from .agent_tools import acreate_custom_diagram
from .agent_tools import afind_records
from .agent_tools import ainspect_model_details
from .agent_tools import alist_accessible_models
from .agent_tools import alist_published_templates
from .agent_tools import aupdate_custom_diagram

_DepsT = TypeVar("_DepsT")

try:
    from pydantic_ai import RunContext
except ImportError:  # pragma: no cover - optional runtime dependency
    class RunContext(Generic[_DepsT]):  # type: ignore[no-redef]
        deps: _DepsT

ShapeName = Literal[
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
]
StepGroupMode = Literal["auto", "group", "edge", "breakout", "reference"]
RootGroupMode = Literal["auto", "group", "edge"]
LayoutDirection = Literal["LR", "RL", "TB", "BT"]
EdgeLabelMode = Literal["auto", "none", "all"]


class DiagramStepInput(BaseModel):
    """One traversal hop in a custom SchemaVIZ diagram."""

    from_model: str = Field(
        description='Source model already present in the diagram (e.g. "app.Model").'
    )
    relationship: str = Field(
        description="Exact relationship/accessor name verified via inspect_model_details."
    )
    group_mode: StepGroupMode = Field(
        default="auto",
        description=(
            '"auto" picks clean defaults (auto-groups containers and breaks out shared lookups); '
            '"group" turns THIS model into a container box (only use when this step has child steps beneath it, never on leaf steps); '
            '"edge" draws this model as a shaped card connected by arrows (or nested inside its parent container); '
            '"breakout" draws shared lookup records once outside containers with bundled edges; '
            '"reference" draws a cross-link edge to records already shown elsewhere.'
        ),
    )
    label: str | None = Field(
        default=None,
        description="Optional card eyebrow / step display label (e.g. 'Host Server').",
    )
    layer_label: str | None = Field(
        default=None,
        description="Optional canvas layer heading for this step (e.g. 'Flavors').",
    )
    filter: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional record filter, e.g. {'field': 'state', 'op': 'is', 'value': 'running'} "
            "or {'andOperation': [{'field': 'type', 'op': 'is_not', 'value': 'onboarding'}]}. "
            "Valid ops: is, is_not, lt, lte, gt, gte, icontains."
        ),
    )


class ModelStyleInput(BaseModel):
    """Optional per-model visual overrides for custom SchemaVIZ diagrams."""

    shape: ShapeName | None = Field(
        default=None,
        description=(
            "Canvas shape: default (clean card), server (rack bezel card for VMs/hosts), "
            "chamfer (octagonal compute/hardware), hexagon (services/APIs/workers), "
            "pill (capsule badge for flavors/SKUs/specs/levels), folder (apps/packages/workspaces), "
            "stack (stacks/clusters/pools), network (dashed card with corner nodes for VPCs/subnets), "
            "cylinder (DB/storage/volumes), diamond (load balancer/router/proxy), "
            "gateway (directional banner for gateways/ingress/pipelines), shield (security/firewall/policy), "
            "cloud (provider/region/zone), queue (broker/topic), document (template/config/contract), person."
        ),
    )
    color: str | None = Field(
        default=None,
        pattern=r"^#[0-9a-fA-F]{6}$",
        description="Accent/border color as #rrggbb. Omit for semantic defaults.",
    )
    label: str | None = Field(
        default=None,
        description="Optional uppercase eyebrow category label on the card.",
    )
    title_field: str | None = Field(
        default=None,
        description="Field name for the card title, or '$display' for the model's __str__().",
    )
    subtitle_fields: list[str] | None = Field(
        default=None,
        max_length=4,
        description="Up to 4 scalar field names (verified via inspect_model_details) for the card subtitle.",
    )


SCHEMA_VIZ_AGENT_INSTRUCTIONS = """SchemaVIZ diagram rules:
- Never invent model names, record IDs, template slugs, relationship names, field names, or URLs. Always resolve them with the SchemaVIZ tools first.
- When the user's request is vague or underspecified (e.g. no BusinessGroup/Application named, or unclear what they want to see):
  1. Quickly check `find_diagram_records` on the likely root model (e.g. `businessgroup`) to see what the user has access to. If they have exactly 1 record and asked for an overview, proceed directly; if multiple records match or the scope is unclear, ask a brief, concrete follow-up question (1-2 sentences) offering clear options (e.g. standard BusinessGroup overview vs. a focused view on networks, compute/servers, or databases).
- For a standard overview:
  1. Call `list_diagram_templates` and `find_diagram_records`.
  2. If a matching published template exists, call `get_diagram_link` with its `template_slug` and `record_id`.
- For a custom or ad-hoc diagram from scratch:
  1. Call `find_diagram_records` to get the exact `record_id`.
  2. Start at the root model with `inspect_model_details` — it already lists all accessible target model names and `suggested_group_mode` values. Do NOT call `list_diagram_models` repeatedly per model (call it at most once with an empty query if you don't know the root model).
  3. Keep diagrams focused (2-5 architectural steps; skip noisy relations like tags, logs, or managed_files).
  4. Call `create_custom_diagram` with clean generic `layer_labels` / `layer_label` role names (e.g. `"Business Group"`, `"Networks"`, `"Applications"`, `"Compute"`, `"Flavors"` — NEVER a specific record name like `"gcp0503"` so switching records stays clean). Prefer `group_mode="breakout"` for shared lookups (flavors, templates, regions) and `group_mode="edge"` for intermediate 1:1 nodes (e.g. services pointing to host servers). Styling, classic icons, and clean card formatting are applied automatically.
  5. Check `warnings` and `counts_by_model` in the tool response; if something looks off or the user asks for changes in a follow-up message, call `update_custom_diagram` with the existing `template_id` instead of creating a duplicate template.
- Always include the exact returned `diagram_url` directly in your Markdown answer so the frontend embeds it inline (and mention `builder_url` for custom diagrams so the user can open it in the editor).
- If multiple records match a search, ask the user which one they mean instead of guessing."""


async def _emit_status(
    report_status: Callable[[Any, str], Any] | None,
    deps: Any,
    message: str,
) -> None:
    if report_status is None:
        return
    maybe = report_status(deps, message)
    if inspect.isawaitable(maybe):
        await maybe


def register_schema_viz_tools(
    agent: Any,
    *,
    get_user: Callable[[Any], Any],
    get_base_url: Callable[[Any], str],
    report_status: Callable[[Any, str], Awaitable[None] | None] | None = None,
    default_app_label: str | None = None,
) -> None:
    """Register the full user-scoped SchemaVIZ toolset on a PydanticAI *agent*."""

    @agent.tool
    async def list_diagram_models(
        ctx: RunContext[Any],
        query: str = "",
        app_label: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List accessible Django models (with recommended shapes/colors) that can be visualized in SchemaVIZ."""
        await _emit_status(report_status, ctx.deps, "Discovering accessible SchemaVIZ models...")
        return await alist_accessible_models(
            get_user(ctx.deps),
            app_label=app_label,
            query=query,
            limit=limit,
        )

    @agent.tool
    async def list_diagram_templates(
        ctx: RunContext[Any],
        root_model: str | None = None,
    ) -> dict[str, Any]:
        """List published SchemaVIZ diagram templates accessible to the current user."""
        await _emit_status(report_status, ctx.deps, "Checking available SchemaVIZ templates...")
        templates = await alist_published_templates(
            get_user(ctx.deps),
            root_model=root_model,
        )
        return {"templates": templates}

    @agent.tool
    async def find_diagram_records(
        ctx: RunContext[Any],
        model: str,
        query: str = "",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search records of a model visible to the current user so you have an exact record_id."""
        await _emit_status(report_status, ctx.deps, f"Looking up {model} records...")
        return await afind_records(
            get_user(ctx.deps),
            model,
            query=query,
            limit=limit,
            default_app_label=default_app_label,
        )

    @agent.tool
    async def inspect_model_details(
        ctx: RunContext[Any],
        model: str,
    ) -> dict[str, Any]:
        """Inspect a model's accessible relationships (with suggested group modes), scalar fields, choices, and sample values."""
        await _emit_status(report_status, ctx.deps, f"Inspecting {model} schema and fields...")
        return await ainspect_model_details(
            get_user(ctx.deps),
            model,
            default_app_label=default_app_label,
        )

    @agent.tool
    async def get_diagram_link(
        ctx: RunContext[Any],
        template_slug: str,
        record_id: str,
    ) -> dict[str, Any]:
        """Verify access and return the SchemaVIZ diagram URL for a published template slug and record ID."""
        await _emit_status(report_status, ctx.deps, "Preparing SchemaVIZ diagram...")
        return await abuild_verified_diagram_link(
            get_user(ctx.deps),
            template_slug=template_slug,
            record_id=record_id,
            base_url=get_base_url(ctx.deps),
        )

    @agent.tool
    async def create_custom_diagram(
        ctx: RunContext[Any],
        title: str,
        root_model: str,
        record_id: str,
        steps: list[DiagramStepInput],
        styles: dict[str, ModelStyleInput] | None = None,
        layout_direction: LayoutDirection = "LR",
        edge_labels: EdgeLabelMode = "auto",
        layer_labels: dict[str, str] | None = None,
        root_label: str | None = None,
        root_group_mode: RootGroupMode = "auto",
    ) -> dict[str, Any]:
        """
        Build, style, name layers, and publish a custom SchemaVIZ diagram from scratch.
        Call `inspect_model_details` first to verify relationships and fields.
        Returns `diagram_url`, `builder_url`, `template_id`, `counts_by_model`, and `warnings`.
        """
        await _emit_status(report_status, ctx.deps, "Generating custom SchemaVIZ diagram...")
        return await acreate_custom_diagram(
            get_user(ctx.deps),
            title=title,
            root_model=root_model,
            record_id=record_id,
            steps=[step.model_dump(exclude_none=True) for step in steps],
            styles=(
                {k: v.model_dump(exclude_none=True) for k, v in styles.items()}
                if styles
                else None
            ),
            layout_direction=layout_direction,
            edge_labels=edge_labels,
            layer_labels=layer_labels,
            root_label=root_label,
            root_group_mode=root_group_mode,
            base_url=get_base_url(ctx.deps),
            default_app_label=default_app_label,
        )

    @agent.tool
    async def update_custom_diagram(
        ctx: RunContext[Any],
        template_id: str,
        title: str | None = None,
        record_id: str | None = None,
        steps: list[DiagramStepInput] | None = None,
        styles: dict[str, ModelStyleInput] | None = None,
        layout_direction: LayoutDirection | None = None,
        edge_labels: EdgeLabelMode | None = None,
        layer_labels: dict[str, str] | None = None,
        root_label: str | None = None,
        root_group_mode: RootGroupMode = "auto",
    ) -> dict[str, Any]:
        """
        Refine an existing personal SchemaVIZ diagram (publishing a new version under the same URL).
        Omitted arguments preserve the existing diagram settings.
        """
        await _emit_status(report_status, ctx.deps, "Updating SchemaVIZ diagram...")
        return await aupdate_custom_diagram(
            get_user(ctx.deps),
            template_id=template_id,
            title=title,
            record_id=record_id,
            steps=(
                [step.model_dump(exclude_none=True) for step in steps]
                if steps is not None
                else None
            ),
            styles=(
                {k: v.model_dump(exclude_none=True) for k, v in styles.items()}
                if styles
                else None
            ),
            layout_direction=layout_direction,
            edge_labels=edge_labels,
            layer_labels=layer_labels,
            root_label=root_label,
            root_group_mode=root_group_mode,
            base_url=get_base_url(ctx.deps),
            default_app_label=default_app_label,
        )
