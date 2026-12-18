"""
Execution engine for GenerationTemplates.

Takes a normalized generation definition plus a root model and walks Django
relationships to produce React Flow-compatible nodes and edges. Hidden steps
are traversed but not rendered; their visible descendants connect back to the
nearest visible ancestor.
"""

import json

from django.apps import apps
from django.db import models
from django.db.models.fields.related import (
    ForeignKey,
    ManyToManyField,
    ManyToManyRel,
    ManyToOneRel,
    OneToOneField,
    OneToOneRel,
)

from ..conf import get_setting
from ..record_scope import scope_queryset
from ..serializers import DynamicModelSerializer
from .generation_definition import (
    GROUP_MODE_BREAKOUT,
    build_model_ref,
    breaks_out_of_group,
    get_definition_steps_by_id,
    get_step_child_aggregates,
    get_step_group_mode,
    get_step_json_source,
    get_step_match_group,
    get_step_subtitle_fields,
    is_group_step,
    is_reference_step,
    is_step_visible,
)
from .generation_steps import build_step_filter
from .generation_steps import GenerationStepValidationError
from .generation_types import (  # noqa: F401 — re-exported for existing importers
    GeneratedEdge,
    GeneratedNode,
    GenerationFilterImpact,
    GenerationResult,
    GenerationResultSerializer,
)
from .lexical_paths import collect_data_reference_paths, has_relation_segment
from .qlab_access import is_model_accessible_for_user
from .relation_resolution import (
    build_prefetch_plan,
    resolve_relation_paths,
)


class GenerationEngine:
    """
    Walks a normalized generation graph against live data.

    Usage:
        engine = GenerationEngine(root_model="app.Model", definition=definition)
        result = engine.execute(record_pk="42")
    """

    _PREVIEW_KEEP_FIELDS = frozenset(
        {
            "id",
            "pk",
            "name",
            "title",
            "label",
            "state",
            "status",
            "type",
            "usage_type",
            "ram",
            "cpu",
            "fqdn",
            "ip",
            "address_range",
            "instance_number",
            "short_name",
        }
    )

    def __init__(
        self,
        *,
        root_model: str,
        definition: dict,
        user=None,
        layout_settings: dict | None = None,
        preview_only: bool = False,
    ):
        self.root_model = root_model
        self.definition = definition
        self.layout_settings = layout_settings or {}
        self.user = user
        self.preview_only = bool(preview_only)
        try:
            self.max_node_field_bytes = max(
                0, int(get_setting("MAX_NODE_FIELD_BYTES") or 0)
            )
        except (TypeError, ValueError):
            self.max_node_field_bytes = 0
        self.root_step_id = str(definition["rootStepId"])
        self.steps_by_id = get_definition_steps_by_id(definition)
        self.auto_link_references = bool(
            definition.get(
                "autoLinkReferences", definition.get("auto_link_references", False)
            )
        )
        self.hide_empty_groups = bool(
            definition.get(
                "hideEmptyGroups", definition.get("hide_empty_groups", True)
            )
        )
        self._seen_keys: set[str] = set()  # dedup: "app_label.Model:pk"
        self._seen_edge_keys: set[tuple[str, str, str]] = set()
        self._nodes_by_id: dict[str, GeneratedNode] = {}
        self._rendered_records: list[tuple[str, models.Model, type[models.Model]]] = []
        # Reference steps point at records that may only be created later in
        # the walk, so their edges are resolved once traversal is complete.
        self._pending_references: list[tuple[str, str, str]] = []
        self._step_filter_cache: dict[tuple[str, str], object] = {}
        # Relation paths referenced by step text content (lexical state),
        # grouped by the model the path is resolved against. Drives both
        # prefetch planning and per-record resolution. Populated lazily on
        # first use because building it touches the StyleTemplate /
        # GroupTemplate tables, and structure-preview runs don't need it.
        self._referenced_paths_by_model: dict[str, set[str]] | None = None

    @classmethod
    def from_template(cls, template, *, user=None):
        version = template.published_version or template.draft_version
        layout_settings = getattr(version, "layout_settings", None) if version else None
        return cls(
            root_model=template.root_model,
            definition=template.steps,
            user=user,
            layout_settings=layout_settings,
        )

    def execute(self, record_pk: str) -> GenerationResult:
        """Execute the template starting from the given record PK."""
        self._seen_keys.clear()
        self._seen_edge_keys.clear()
        self._nodes_by_id.clear()
        self._rendered_records.clear()
        self._pending_references.clear()
        app_label, model_name = self.root_model.split(".")
        if not is_model_accessible_for_user(self.user, app_label, model_name):
            raise GenerationStepValidationError(
                f'Model "{self.root_model}" is not accessible.'
            )
        model = apps.get_model(app_label, model_name)

        try:
            root_record = self._build_queryset_with_prefetch(
                model, self.root_model
            ).get(pk=record_pk)
        except model.DoesNotExist:
            raise ValueError(
                f"Record with pk={record_pk} not found for {self.root_model}"
            )

        result = GenerationResult()
        self._process_step(
            step_id=self.root_step_id,
            record=root_record,
            model=model,
            visible_ancestor_id=None,
            group_ancestor_id=None,
            result=result,
        )
        self._resolve_match_groups(result)
        self._resolve_child_aggregates(result)
        self._resolve_pending_references(result)
        if self.auto_link_references:
            self._resolve_auto_references(result)
        if self.hide_empty_groups:
            self._prune_empty_groups(result)

        return result

    def _resolve_auto_references(self, result: GenerationResult) -> None:
        """Automatically emit leaf-to-leaf FK/O2O edges between already-rendered records.

        Uses only in-memory raw FK values (``field.attname``) so it runs with
        zero extra SQL queries, never duplicates existing edges, and only links
        leaf nodes (never tethering spatial containment groups together).
        """
        leaf_by_record_key: dict[str, str] = {}
        for node in result.nodes:
            if node.is_group:
                continue
            record_key = f"{node.app_label}.{node.model_name}:{node.record_pk}"
            if node.id == record_key or record_key not in leaf_by_record_key:
                leaf_by_record_key[record_key] = node.id

        if len(leaf_by_record_key) < 2:
            return

        connected_pairs: set[tuple[str, str]] = set()
        for edge in result.edges:
            connected_pairs.add((edge.source, edge.target))
            connected_pairs.add((edge.target, edge.source))

        for source_id, record, model in self._rendered_records:
            source_node = self._nodes_by_id.get(source_id)
            if source_node is None or source_node.is_group:
                continue

            for field in model._meta.concrete_fields:
                if not (field.is_relation and (field.many_to_one or field.one_to_one)):
                    continue
                related_model = field.related_model
                if related_model is None or isinstance(related_model, str):
                    continue
                raw_fk = getattr(record, field.attname, None)
                if raw_fk is None:
                    continue
                rel_app = related_model._meta.app_label
                rel_name = related_model._meta.model_name or ""
                if not is_model_accessible_for_user(self.user, rel_app, rel_name):
                    continue
                target_id = leaf_by_record_key.get(f"{rel_app}.{rel_name}:{raw_fk}")
                if target_id is None or target_id == source_id:
                    continue
                if (source_id, target_id) in connected_pairs:
                    continue
                connected_pairs.add((source_id, target_id))
                connected_pairs.add((target_id, source_id))
                self._append_edge_once(
                    source=source_id,
                    target=target_id,
                    relationship=field.name,
                    result=result,
                )

    def _step_expects_contained_children(
        self,
        step_id: str,
        *,
        _visited: set[str] | None = None,
    ) -> bool:
        """Return True if a step has at least one visible contained descendant step."""
        visited = _visited if _visited is not None else set()
        if step_id in visited:
            return False
        visited.add(step_id)

        step = self.steps_by_id.get(step_id)
        if not isinstance(step, dict):
            return False

        for child_id in step.get("childIds", []):
            child = self.steps_by_id.get(child_id)
            if not isinstance(child, dict):
                continue
            if is_reference_step(child) or breaks_out_of_group(child):
                continue
            if is_step_visible(child):
                return True
            if self._step_expects_contained_children(child_id, _visited=visited):
                return True

        # A group step also expects contained children when another visible step
        # dynamically re-parents records into it via matchGroup.
        for candidate in self.steps_by_id.values():
            if not isinstance(candidate, dict) or not is_step_visible(candidate):
                continue
            match_group = get_step_match_group(candidate)
            if match_group and match_group.get("targetStepId") == step_id:
                return True
        return False

    def _is_prunable_group_step(self, step_id: str) -> bool:
        step = self.steps_by_id.get(step_id)
        if not isinstance(step, dict):
            return False
        if bool(step.get("keepEmptyGroups", step.get("keep_empty_groups", False))):
            return False
        return self._step_expects_contained_children(step_id)

    def _prune_empty_groups(self, result: GenerationResult) -> None:
        """Remove non-root group containers that ended up with no children and no real edges.

        A group step with visible contained child steps exists to frame those
        children; when a record has zero matching children (after filtering or
        scoping) and is not referenced by any external edge, rendering an empty
        box adds visual noise and bloats large diagrams. Steps can opt out with
        ``keepEmptyGroups: True``.
        """
        while True:
            parent_ids_with_children = {
                node.parent_id for node in result.nodes if node.parent_id is not None
            }
            nodes_by_id = {node.id: node for node in result.nodes}
            nodes_with_non_structural_edges: set[str] = set()
            for edge in result.edges:
                target_node = nodes_by_id.get(edge.target)
                is_structural_containment = (
                    target_node is not None and edge.source == target_node.parent_id
                )
                if not is_structural_containment:
                    nodes_with_non_structural_edges.add(edge.source)
                    nodes_with_non_structural_edges.add(edge.target)

            to_prune = {
                node.id
                for node in result.nodes
                if node.is_group
                and node.parent_id is not None
                and node.id not in parent_ids_with_children
                and node.id not in nodes_with_non_structural_edges
                and bool(node.step_ui_ids)
                and all(self._is_prunable_group_step(sid) for sid in node.step_ui_ids)
            }
            if not to_prune:
                break

            result.nodes = [node for node in result.nodes if node.id not in to_prune]
            result.edges = [
                edge
                for edge in result.edges
                if edge.source not in to_prune and edge.target not in to_prune
            ]
            for node_id in to_prune:
                self._nodes_by_id.pop(node_id, None)

    def _resolve_pending_references(self, result: GenerationResult) -> None:
        """Link reference steps to the node that renders their record.

        Records inside a container carry a context suffix in their node id;
        the bare id wins when present, otherwise the first contextual copy.
        """
        if not self._pending_references:
            return
        by_base_key: dict[str, str] = {}
        for node_id in self._nodes_by_id:
            base_key = node_id.split("@", 1)[0]
            if node_id == base_key or base_key not in by_base_key:
                by_base_key[base_key] = node_id
        for source, base_key, relationship in self._pending_references:
            target = by_base_key.get(base_key)
            if target is None or target == source:
                continue
            self._append_edge_once(
                source=source,
                target=target,
                relationship=relationship,
                result=result,
            )
        self._pending_references.clear()

    @staticmethod
    def _lookup_dotted(data: dict, dotted_path: str):
        current = data
        for part in dotted_path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current

    @classmethod
    def _format_subtitle(cls, data: dict, subtitle_fields: list | None) -> str | None:
        """Format declarative ``subtitleFields`` specs against a node's data dict."""
        if not subtitle_fields:
            return None
        parts: list[str] = []
        for spec in subtitle_fields:
            if isinstance(spec, str):
                val = cls._lookup_dotted(data, spec)
                if val is not None and str(val).strip():
                    parts.append(str(val).strip())
            elif isinstance(spec, dict):
                field_name = spec.get("field")
                if not isinstance(field_name, str) or not field_name.strip():
                    continue
                val = cls._lookup_dotted(data, field_name)
                if "whenTrue" in spec or "whenFalse" in spec:
                    if val is None:
                        continue
                    chosen = spec.get("whenTrue") if bool(val) else spec.get("whenFalse")
                    if isinstance(chosen, str) and chosen.strip():
                        parts.append(chosen.strip())
                    continue
                prefix = str(spec.get("prefix") or "")
                suffix = str(spec.get("suffix") or "")
                of_field = spec.get("ofField")
                if isinstance(of_field, str) and of_field.strip():
                    denom = cls._lookup_dotted(data, of_field)
                    val_text = "" if val is None else str(val).strip()
                    denom_text = "" if denom is None else str(denom).strip()
                    if val_text and denom_text:
                        parts.append(f"{prefix}{val_text}/{denom_text}{suffix}")
                    elif denom_text:
                        parts.append(f"{prefix}{denom_text}{suffix}")
                    elif val_text:
                        parts.append(f"{prefix}{val_text}{suffix}")
                    continue
                if val is None:
                    continue
                text = str(val).strip()
                if not text:
                    continue
                parts.append(f"{prefix}{text}{suffix}")
        return " · ".join(parts) if parts else None

    def _process_json_source_step(
        self,
        *,
        step_id: str,
        json_source: dict,
        parent_record: models.Model,
        parent_model: type[models.Model],
        visible_ancestor_id: str | None,
        group_ancestor_id: str | None,
        result: GenerationResult,
    ) -> None:
        """Expand a dict or list inside a parent record's JSON field into GeneratedNodes."""
        step = self.steps_by_id[step_id]
        app_label = parent_model._meta.app_label
        model_name = parent_model._meta.model_name or ""
        if not is_model_accessible_for_user(self.user, app_label, model_name):
            return
        if not is_step_visible(step):
            return

        raw_value = getattr(parent_record, json_source["field"], None)
        if isinstance(raw_value, str):
            try:
                raw_value = json.loads(raw_value)
            except ValueError:
                return
        if raw_value is None:
            return

        path = json_source.get("path")
        target_value = raw_value
        if isinstance(path, str) and path.strip():
            for segment in path.strip().split("."):
                if isinstance(target_value, dict) and segment in target_value:
                    target_value = target_value[segment]
                else:
                    return

        key_field = json_source.get("keyField") or "key"
        id_field = json_source.get("idField")
        display_field = json_source.get("displayField")
        cross_refs = json_source.get("crossRef") or []

        # Precompute reverse-index cross-references from sibling JSON maps
        # (e.g. {"m11": [{"clusterName": "cl01"}]} -> {"cl01": ["m11"]}).
        cross_ref_indexes: list[tuple[str, dict[str, list[str]]]] = []
        if isinstance(raw_value, dict) and isinstance(cross_refs, list):
            for cref in cross_refs:
                if not isinstance(cref, dict):
                    continue
                cref_path = cref.get("path")
                as_name = cref.get("as")
                match_field = cref.get("matchField")
                if not isinstance(cref_path, str) or not isinstance(as_name, str):
                    continue
                cref_map = self._lookup_dotted(raw_value, cref_path)
                if not isinstance(cref_map, dict):
                    continue
                index: dict[str, list[str]] = {}
                for tag_key, entries in cref_map.items():
                    tag_str = str(tag_key).strip()
                    if not tag_str:
                        continue
                    entry_list = entries if isinstance(entries, list) else [entries]
                    for entry in entry_list:
                        if isinstance(entry, dict) and match_field:
                            m_val = entry.get(match_field)
                        elif isinstance(entry, str):
                            m_val = entry
                        else:
                            m_val = None
                        if m_val not in (None, ""):
                            bucket = index.setdefault(str(m_val), [])
                            if tag_str not in bucket:
                                bucket.append(tag_str)
                cross_ref_indexes.append((as_name, index))

        items: list[tuple[str, dict]] = []

        if isinstance(target_value, dict):
            for map_key, entry in target_value.items():
                key_str = str(map_key)
                if isinstance(entry, dict):
                    item_fields = dict(entry)
                    item_fields.setdefault(key_field, key_str)
                else:
                    item_fields = {key_field: key_str, "value": entry}
                for as_name, index in cross_ref_indexes:
                    matched_tags = index.get(key_str)
                    if matched_tags:
                        item_fields[as_name] = ", ".join(matched_tags)
                item_id = (
                    str(item_fields[id_field])
                    if id_field and item_fields.get(id_field) not in (None, "")
                    else key_str
                )
                items.append((item_id, item_fields))
        elif isinstance(target_value, list):
            for idx, entry in enumerate(target_value):
                if isinstance(entry, dict):
                    item_fields = dict(entry)
                else:
                    item_fields = {"value": entry, "index": idx}
                item_id = (
                    str(item_fields[id_field])
                    if id_field and item_fields.get(id_field) not in (None, "")
                    else str(idx)
                )
                lookup_key = str(item_fields.get(key_field) or item_id)
                for as_name, index in cross_ref_indexes:
                    matched_tags = index.get(lookup_key)
                    if matched_tags:
                        item_fields[as_name] = ", ".join(matched_tags)
                items.append((item_id, item_fields))
        else:
            return

        is_group = is_group_step(step)
        break_out_of_group = breaks_out_of_group(step)
        effective_group_ancestor_id = None if break_out_of_group else group_ancestor_id
        parent_pk = str(parent_record.pk)
        subtitle_fields = get_step_subtitle_fields(step)
        style_template_id = step.get("style_template_id", step.get("styleTemplateId"))
        group_template_id = step.get("group_template_id", step.get("groupTemplateId"))

        for item_id, item_fields in items:
            raw_display = (
                item_fields.get(display_field)
                if display_field
                else item_fields.get(key_field)
            )
            display_name = (
                str(raw_display).strip()
                if raw_display not in (None, "")
                else item_id
            )
            subtitle = self._format_subtitle(item_fields, subtitle_fields)
            if subtitle:
                item_fields["$subtitle"] = subtitle

            dedup_key = (
                f"{app_label}.{model_name}:{parent_pk}#json:{step_id}:{item_id}"
                f"@{effective_group_ancestor_id or 'root'}:{'group' if is_group else 'node'}"
            )
            if dedup_key in self._seen_keys:
                continue
            self._seen_keys.add(dedup_key)

            node = GeneratedNode(
                id=dedup_key,
                app_label=app_label,
                model_name=model_name,
                record_pk=f"{parent_pk}:{item_id}",
                label=step.get("label"),
                display_name=display_name,
                fields=item_fields,
                style_template_id=style_template_id,
                group_template_id=group_template_id,
                parent_id=effective_group_ancestor_id,
                is_group=is_group,
                step_ui_ids=[step_id],
            )
            result.nodes.append(node)
            self._nodes_by_id[dedup_key] = node
            self._append_edge_once(
                source=visible_ancestor_id,
                target=dedup_key,
                relationship=path or json_source["field"],
                result=result,
            )

    def _resolve_match_key_map(
        self,
        *,
        records_with_nodes: list[tuple[str, models.Model, type[models.Model]]],
        match_group: dict,
    ) -> dict[str, object]:
        """Resolve ``{node_id: match_value}`` for a ``matchGroup`` step in bulk."""
        source_field = match_group["sourceField"]
        source_relation = match_group.get("sourceRelation")
        if not source_relation:
            return {
                node_id: getattr(record, source_field, None)
                for node_id, record, _model in records_with_nodes
            }

        # Group by concrete model class so we can issue a single scoped bulk query.
        by_model: dict[type[models.Model], list[tuple[str, models.Model]]] = {}
        for node_id, record, model in records_with_nodes:
            by_model.setdefault(model, []).append((node_id, record))

        resolved: dict[str, object] = {}
        source_filter = match_group.get("sourceFilter")

        for model, items in by_model.items():
            try:
                rel_field = model._meta.get_field(source_relation)
            except Exception:
                continue

            related_model = getattr(rel_field, "related_model", None)
            if related_model is None or isinstance(related_model, str):
                continue
            rel_app = related_model._meta.app_label
            rel_name = related_model._meta.model_name or ""
            if not is_model_accessible_for_user(self.user, rel_app, rel_name):
                continue

            q_obj = (
                build_step_filter(related_model, {"filter": source_filter}).q_object
                if source_filter
                else None
            )

            if isinstance(rel_field, (ManyToOneRel, OneToOneRel)):
                parent_pks = [rec.pk for _nid, rec in items]
                qs = related_model._default_manager.filter(
                    **{f"{rel_field.field.name}__in": parent_pks}
                )
                qs = scope_queryset(qs, self.user)
                if q_obj is not None:
                    qs = qs.filter(q_obj)
                value_by_parent_pk: dict[object, object] = {}
                for rel_row in qs:
                    parent_fk_val = getattr(rel_row, rel_field.field.attname, None)
                    if parent_fk_val is not None and parent_fk_val not in value_by_parent_pk:
                        value_by_parent_pk[parent_fk_val] = getattr(
                            rel_row, source_field, None
                        )
                for node_id, rec in items:
                    if rec.pk in value_by_parent_pk:
                        resolved[node_id] = value_by_parent_pk[rec.pk]
            elif isinstance(rel_field, (ForeignKey, OneToOneField)):
                fk_vals = [
                    getattr(rec, rel_field.attname, None)
                    for _nid, rec in items
                    if getattr(rec, rel_field.attname, None) is not None
                ]
                if not fk_vals:
                    continue
                qs = scope_queryset(
                    related_model._default_manager.filter(pk__in=fk_vals),
                    self.user,
                )
                if q_obj is not None:
                    qs = qs.filter(q_obj)
                value_by_rel_pk = {
                    row.pk: getattr(row, source_field, None) for row in qs
                }
                for node_id, rec in items:
                    fk_val = getattr(rec, rel_field.attname, None)
                    if fk_val in value_by_rel_pk:
                        resolved[node_id] = value_by_rel_pk[fk_val]
            elif isinstance(rel_field, (ManyToManyField, ManyToManyRel)):
                for node_id, rec in items:
                    manager = getattr(rec, source_relation, None)
                    if not isinstance(manager, models.Manager):
                        continue
                    qs = scope_queryset(manager.all(), self.user)
                    if q_obj is not None:
                        qs = qs.filter(q_obj)
                    first_rel = qs.first()
                    if first_rel is not None:
                        resolved[node_id] = getattr(first_rel, source_field, None)

        return resolved

    def _creates_parent_cycle(self, node_id: str, candidate_parent_id: str) -> bool:
        current: str | None = candidate_parent_id
        visited: set[str] = set()
        while current is not None and current not in visited:
            if current == node_id:
                return True
            visited.add(current)
            parent_node = self._nodes_by_id.get(current)
            current = parent_node.parent_id if parent_node is not None else None
        return False

    def _resolve_match_groups(self, result: GenerationResult) -> None:
        """Re-parent nodes whose step declares ``matchGroup`` into matching group nodes."""
        steps_with_match = [
            (step_id, step, match_group)
            for step_id, step in self.steps_by_id.items()
            if isinstance(step, dict)
            and (match_group := get_step_match_group(step)) is not None
        ]
        if not steps_with_match:
            return

        for step_id, step, match_group in steps_with_match:
            target_step_id = match_group["targetStepId"]
            target_field = match_group.get("targetField") or "$display"
            case_insensitive = bool(match_group.get("caseInsensitive", True))

            def _normalize_key(raw) -> str | None:
                if raw is None:
                    return None
                text = str(raw).strip()
                if not text:
                    return None
                return text.lower() if case_insensitive else text

            target_group_by_key: dict[str, str] = {}
            for node in result.nodes:
                if not node.is_group or target_step_id not in node.step_ui_ids:
                    continue
                raw_target = (
                    node.display_name
                    if target_field == "$display"
                    else self._lookup_dotted(node.fields, target_field)
                )
                norm = _normalize_key(raw_target)
                if norm is not None and norm not in target_group_by_key:
                    target_group_by_key[norm] = node.id

            if not target_group_by_key:
                continue

            step_records = [
                (node_id, record, model)
                for node_id, record, model in self._rendered_records
                if (node := self._nodes_by_id.get(node_id)) is not None
                and step_id in node.step_ui_ids
            ]
            if not step_records:
                continue

            match_values = self._resolve_match_key_map(
                records_with_nodes=step_records,
                match_group=match_group,
            )

            rewired_pairs: list[tuple[str | None, str, str]] = []
            for node_id, _record, _model in step_records:
                norm_val = _normalize_key(match_values.get(node_id))
                if norm_val is None:
                    continue
                target_group_id = target_group_by_key.get(norm_val)
                if target_group_id is None:
                    continue
                node = self._nodes_by_id.get(node_id)
                if node is None or node.parent_id == target_group_id:
                    continue
                if self._creates_parent_cycle(node_id, target_group_id):
                    continue
                old_parent_id = node.parent_id
                node.parent_id = target_group_id
                rewired_pairs.append((old_parent_id, target_group_id, node_id))

            if rewired_pairs:
                stale_structural = {
                    (old_parent, child_id)
                    for old_parent, _new_parent, child_id in rewired_pairs
                    if old_parent is not None
                }
                if stale_structural:
                    kept_edges: list[GeneratedEdge] = []
                    for edge in result.edges:
                        if (edge.source, edge.target) in stale_structural:
                            self._seen_edge_keys.discard(
                                (edge.source, edge.target, edge.relationship)
                            )
                        else:
                            kept_edges.append(edge)
                    result.edges = kept_edges

                rel_name = step.get("relationship") or "member"
                for _old_parent, new_parent, child_id in rewired_pairs:
                    self._append_edge_once(
                        source=new_parent,
                        target=child_id,
                        relationship=rel_name,
                        result=result,
                    )

    def _resolve_child_aggregates(self, result: GenerationResult) -> None:
        """Compute declarative ``childAggregates`` on group nodes and refresh ``$subtitle``."""
        steps_with_aggs = [
            (step_id, step, aggs)
            for step_id, step in self.steps_by_id.items()
            if isinstance(step, dict)
            and (aggs := get_step_child_aggregates(step)) is not None
        ]
        if not steps_with_aggs:
            return

        # Build parent -> direct children adjacency so nested descendants resolve cleanly.
        children_by_parent: dict[str, list[GeneratedNode]] = {}
        for node in result.nodes:
            if node.parent_id is not None:
                children_by_parent.setdefault(node.parent_id, []).append(node)

        def _collect_descendants(group_id: str) -> list[GeneratedNode]:
            found: list[GeneratedNode] = []
            stack = list(children_by_parent.get(group_id, ()))
            seen: set[str] = set()
            while stack:
                child = stack.pop()
                if child.id in seen:
                    continue
                seen.add(child.id)
                found.append(child)
                stack.extend(children_by_parent.get(child.id, ()))
            return found

        for step_id, step, aggs in steps_with_aggs:
            subtitle_fields = get_step_subtitle_fields(step)
            for group_node in result.nodes:
                if not group_node.is_group or step_id not in group_node.step_ui_ids:
                    continue
                descendants = _collect_descendants(group_node.id)
                for agg in aggs:
                    as_name = agg["as"]
                    op = agg["op"]
                    filter_step_id = agg.get("stepId")
                    matching = (
                        [n for n in descendants if filter_step_id in n.step_ui_ids]
                        if filter_step_id
                        else [n for n in descendants if not n.is_group]
                    )
                    if op == "count":
                        group_node.fields[as_name] = len(matching)
                    elif op == "sum":
                        field_path = agg["field"]
                        total = 0.0
                        for child in matching:
                            raw = self._lookup_dotted(child.fields, field_path)
                            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                                total += float(raw)
                            elif isinstance(raw, str):
                                try:
                                    total += float(raw)
                                except ValueError:
                                    pass
                        scale = agg.get("scale")
                        if isinstance(scale, (int, float)) and not isinstance(scale, bool):
                            total *= float(scale)
                        round_digits = agg.get("round")
                        if isinstance(round_digits, int):
                            total = round(total, round_digits)
                            if round_digits <= 0:
                                group_node.fields[as_name] = int(total)
                            else:
                                group_node.fields[as_name] = total
                        else:
                            group_node.fields[as_name] = (
                                int(total) if total.is_integer() else total
                            )
                    elif op == "distinct":
                        field_path = agg["field"]
                        vals: list[str] = []
                        for child in matching:
                            raw = self._lookup_dotted(child.fields, field_path)
                            if raw is not None:
                                text = str(raw).strip()
                                if text and text not in vals:
                                    vals.append(text)
                        group_node.fields[as_name] = ", ".join(sorted(vals))

                if subtitle_fields:
                    refreshed = self._format_subtitle(group_node.fields, subtitle_fields)
                    if refreshed:
                        group_node.fields["$subtitle"] = refreshed
                    else:
                        group_node.fields.pop("$subtitle", None)

    def preview_structure(self) -> GenerationResult:
        self._seen_keys.clear()
        self._seen_edge_keys.clear()
        self._nodes_by_id.clear()
        app_label, model_name = self.root_model.split(".")
        if not is_model_accessible_for_user(self.user, app_label, model_name):
            raise GenerationStepValidationError(
                f'Model "{self.root_model}" is not accessible.'
            )
        root_model = apps.get_model(app_label, model_name)
        result = GenerationResult()
        self._pending_references.clear()

        self._process_structure_step(
            step_id=self.root_step_id,
            model=root_model,
            visible_ancestor_id=None,
            group_ancestor_id=None,
            result=result,
        )
        self._resolve_pending_structure_references(result)
        return result

    def _resolve_pending_structure_references(self, result: GenerationResult) -> None:
        if not self._pending_references:
            return
        node_id_by_model: dict[str, str] = {}
        for node in result.nodes:
            node_id_by_model.setdefault(f"{node.app_label}.{node.model_name}", node.id)
        for source, model_key, relationship in self._pending_references:
            target = node_id_by_model.get(model_key)
            if target is None or target == source:
                continue
            self._append_edge_once(
                source=source,
                target=target,
                relationship=relationship,
                result=result,
            )
        self._pending_references.clear()

    def _process_step(
        self,
        step_id: str,
        record: models.Model,
        model: type[models.Model],
        visible_ancestor_id: str | None,
        group_ancestor_id: str | None,
        result: GenerationResult,
    ) -> None:
        """
        Process a single step in the traversal tree.

        If the step is visible, creates a node and an edge from the
        nearest visible ancestor. Then recurses into children.
        If hidden, passes the current visible ancestor through unchanged.
        """
        step = self.steps_by_id[step_id]
        app_label = model._meta.app_label
        model_name = model._meta.model_name or ""
        if not is_model_accessible_for_user(self.user, app_label, model_name):
            return
        record_pk = str(record.pk)

        if is_reference_step(step):
            if visible_ancestor_id is not None:
                self._pending_references.append(
                    (
                        visible_ancestor_id,
                        f"{app_label}.{model_name}:{record_pk}",
                        step.get("relationship") or "",
                    )
                )
            return

        is_visible = is_step_visible(step)
        is_group = is_group_step(step)
        break_out_of_group = breaks_out_of_group(step)
        effective_group_ancestor_id = None if break_out_of_group else group_ancestor_id

        # Dedup — avoid processing the same record twice in the same grouping
        # and visibility context. Separating hidden vs. visible lets a hidden
        # lookup step (e.g. traversing to a parent group) coexist with a sibling
        # visible step for the same record without suppressing the visible node.
        visibility_key = "visible" if is_visible else "hidden"
        dedup_key = f"{app_label}.{model_name}:{record_pk}@{effective_group_ancestor_id or 'root'}:{'group' if is_group else 'node'}:{visibility_key}"
        # Build node ID (stable, unique within the result).
        # Keep legacy IDs for ungrouped nodes, but namespace grouped-context
        # nodes so the same record can appear in multiple groups safely.
        base_node_id = f"{app_label}.{model_name}:{record_pk}"
        node_id = (
            base_node_id
            if effective_group_ancestor_id is None and not is_group
            else f"{base_node_id}@{effective_group_ancestor_id or 'root'}:{'group' if is_group else 'node'}"
        )

        if dedup_key in self._seen_keys:
            existing_node = self._nodes_by_id.get(node_id)
            step_was_added = self._ensure_step_ui_id(existing_node, step_id)

            if is_visible:
                self._append_edge_once(
                    source=visible_ancestor_id,
                    target=node_id,
                    relationship=step.get("relationship") or "",
                    result=result,
                )
                if not step_was_added:
                    return
            else:
                for child_step_id in step.get("childIds", []):
                    self._follow_relationship(
                        child_step_id=child_step_id,
                        parent_record=record,
                        parent_model=model,
                        visible_ancestor_id=visible_ancestor_id,
                        group_ancestor_id=effective_group_ancestor_id,
                        result=result,
                    )
                return

            current_ancestor = node_id
            current_group_ancestor = (
                node_id if is_group else effective_group_ancestor_id
            )
            for child_step_id in step.get("childIds", []):
                self._follow_relationship(
                    child_step_id=child_step_id,
                    parent_record=record,
                    parent_model=model,
                    visible_ancestor_id=current_ancestor,
                    group_ancestor_id=current_group_ancestor,
                    result=result,
                )
            return
        self._seen_keys.add(dedup_key)

        current_ancestor = visible_ancestor_id
        current_group_ancestor = effective_group_ancestor_id

        if is_visible:
            # Serialize the record
            serializer_class = DynamicModelSerializer.for_model(model, include_m2m=False)
            fields_data = dict(serializer_class(record).data)
            # Resolve any relation paths (``templates.name`` style) referenced
            # in this step's lexical content so the frontend renderer can walk
            # the nested data without a follow-up round trip.
            model_id = build_model_ref(model)
            relation_paths = self._relation_paths_for_model(model_id)
            if relation_paths:
                resolved = resolve_relation_paths(
                    record,
                    relation_paths,
                    user=self.user,
                    accessibility_check=is_model_accessible_for_user,
                    queryset_scope=scope_queryset,
                )
                fields_data.update(resolved)
            subtitle_fields = get_step_subtitle_fields(step)
            if subtitle_fields:
                subtitle = self._format_subtitle(fields_data, subtitle_fields)
                fields_data["$subtitle"] = subtitle or ""
            fields_data = self._trim_node_fields(fields_data, model_id)
            style_template_id = step.get(
                "style_template_id", step.get("styleTemplateId")
            )
            group_template_id = step.get(
                "group_template_id", step.get("groupTemplateId")
            )

            node = GeneratedNode(
                id=node_id,
                app_label=app_label,
                model_name=model_name,
                record_pk=record_pk,
                label=step.get("label"),
                display_name=str(record),
                fields=fields_data,
                style_template_id=style_template_id,
                group_template_id=group_template_id,
                parent_id=effective_group_ancestor_id,
                is_group=is_group,
                step_ui_ids=[step_id],
            )
            result.nodes.append(node)
            self._nodes_by_id[node_id] = node
            self._rendered_records.append((node_id, record, model))

            # Edge from ancestor (skip for root which has no ancestor)
            self._append_edge_once(
                source=visible_ancestor_id,
                target=node_id,
                relationship=step.get("relationship") or "",
                result=result,
            )

            # This node becomes the ancestor for its children
            current_ancestor = node_id
            if is_group:
                current_group_ancestor = node_id

        # Recurse into children
        for child_step_id in step.get("childIds", []):
            self._follow_relationship(
                child_step_id=child_step_id,
                parent_record=record,
                parent_model=model,
                visible_ancestor_id=current_ancestor,
                group_ancestor_id=current_group_ancestor,
                result=result,
            )

    def _append_edge_once(
        self,
        *,
        source: str | None,
        target: str,
        relationship: str,
        result: GenerationResult,
    ) -> None:
        if source is None:
            return

        edge_key = (source, target, relationship)
        if edge_key in self._seen_edge_keys:
            return
        self._seen_edge_keys.add(edge_key)
        result.edges.append(
            GeneratedEdge(
                source=source,
                target=target,
                relationship=relationship,
            )
        )

    @staticmethod
    def _ensure_step_ui_id(node: GeneratedNode | None, step_id: str) -> bool:
        if node is None or step_id in node.step_ui_ids:
            return False

        node.step_ui_ids.append(step_id)
        return True

    def _follow_relationship(
        self,
        child_step_id: str,
        parent_record: models.Model,
        parent_model: type[models.Model],
        visible_ancestor_id: str | None,
        group_ancestor_id: str | None,
        result: GenerationResult,
    ) -> None:
        """
        Resolve a relationship from a parent record and process the
        resulting record(s) through the child step.

        Handles forward FK/O2O (single record), reverse FK/O2O (queryset),
        and M2M (queryset) relationships.
        """
        child_step = self.steps_by_id[child_step_id]
        json_source = get_step_json_source(child_step)
        if json_source is not None:
            self._process_json_source_step(
                step_id=child_step_id,
                json_source=json_source,
                parent_record=parent_record,
                parent_model=parent_model,
                visible_ancestor_id=visible_ancestor_id,
                group_ancestor_id=group_ancestor_id,
                result=result,
            )
            return

        relationship_name = child_step.get("relationship")
        if not relationship_name:
            return

        # Try to get the related object(s) via the relationship name
        try:
            related = getattr(parent_record, relationship_name)
        except AttributeError:
            # Relationship doesn't exist on this model — skip silently
            return

        related_model: type[models.Model] | None
        related_queryset: models.QuerySet | None

        if isinstance(related, models.Manager):
            related_queryset = related.all()
            related_model = related_queryset.model
        elif related is not None:
            related_model = type(related)
            related_queryset = related_model._default_manager.filter(pk=related.pk)
        else:
            return

        if related_model is None or related_queryset is None:
            return

        # Row-level boundary — a relation hop must not hand out records the
        # user cannot see in their own right.
        related_queryset = scope_queryset(related_queryset, self.user)

        # Apply select_related / prefetch_related once per traversal hop so
        # downstream relation-path resolution doesn't trigger N+1 queries.
        related_model_ref = build_model_ref(related_model)
        related_queryset = self._apply_prefetch(related_queryset, related_model_ref)

        q_object = self._get_step_filter_q(child_step, related_model)
        if q_object is not None:
            unfiltered_has_related = related_queryset.exists()
            filtered_queryset = related_queryset.filter(q_object)
            if unfiltered_has_related and not filtered_queryset.exists():
                result.filter_impact.append(
                    self._build_filter_impact(
                        step=child_step,
                        parent_record=parent_record,
                        parent_model=parent_model,
                        related_model=related_model,
                        relationship_name=relationship_name,
                    )
                )
                return
            related_queryset = filtered_queryset

        for record in related_queryset:
            self._process_step(
                step_id=child_step_id,
                record=record,
                model=related_model,
                visible_ancestor_id=visible_ancestor_id,
                group_ancestor_id=group_ancestor_id,
                result=result,
            )

    @staticmethod
    def _build_filter_impact(
        *,
        step: dict,
        parent_record: models.Model,
        parent_model: type[models.Model],
        related_model: type[models.Model],
        relationship_name: str,
    ) -> GenerationFilterImpact:
        target_label = step.get("label")
        if not isinstance(target_label, str) or not target_label.strip():
            target_label = related_model._meta.verbose_name_plural.title()
        target_model = related_model._meta.label
        parent_model_ref = parent_model._meta.label
        parent_display_name = str(parent_record)
        message = (
            f"Filter on {target_label} removed all {target_model} records "
            f"related through {relationship_name} for {parent_display_name}."
        )
        return GenerationFilterImpact(
            step_id=str(step.get("id") or ""),
            parent_step_id=(
                str(step.get("parentId") or step.get("parent_id"))
                if step.get("parentId") or step.get("parent_id")
                else None
            ),
            relationship=relationship_name,
            parent_model=parent_model_ref,
            parent_record_pk=str(parent_record.pk),
            parent_display_name=parent_display_name,
            target_model=target_model,
            target_label=target_label,
            message=message,
        )

    def _get_step_filter_q(self, step: dict, model: type[models.Model]):
        cache_key = (str(step.get("id") or ""), model._meta.label_lower)
        if cache_key in self._step_filter_cache:
            return self._step_filter_cache[cache_key]

        validated = build_step_filter(model, step)
        self._step_filter_cache[cache_key] = validated.q_object
        return validated.q_object

    # ------------------------------------------------------------------
    # Relation-path discovery & prefetch (lexical-driven)
    # ------------------------------------------------------------------

    def _referenced_top_level_fields_for_model(self, model_ref: str) -> set[str]:
        """Top-level field names explicitly referenced on *model_ref* by the template."""
        if self._referenced_paths_by_model is None:
            self._referenced_paths_by_model = self._collect_referenced_paths()
        paths = self._referenced_paths_by_model.get(model_ref, set())
        return {p.split(".", 1)[0] for p in paths if p}

    def _trim_node_fields(self, fields_data: dict, model_ref: str) -> dict:
        """Keep referenced fields intact while stripping unreferenced bloat.

        - In ``preview_only`` mode (home-page sample thumbnails), drops all
          unreferenced fields except compact core identity/status scalars.
        - In live mode, omits unreferenced large JSON/text blobs exceeding
          ``SCHEMA_VIZ["MAX_NODE_FIELD_BYTES"]`` (default 4 KiB).
        """
        referenced = self._referenced_top_level_fields_for_model(model_ref)
        max_bytes = self.max_node_field_bytes

        if not self.preview_only and max_bytes <= 0:
            return fields_data

        trimmed: dict = {}
        for key, value in fields_data.items():
            if key.startswith("$") or key in referenced:
                trimmed[key] = value
                continue
            if self.preview_only:
                if key in self._PREVIEW_KEEP_FIELDS and not isinstance(
                    value, (dict, list)
                ):
                    if isinstance(value, str) and len(value) > 256:
                        continue
                    trimmed[key] = value
                continue
            # Live mode: omit oversized unreferenced blobs (e.g. giant pillar_json)
            if isinstance(value, str):
                if len(value.encode("utf-8", errors="ignore")) > max_bytes:
                    continue
            elif isinstance(value, (dict, list)):
                try:
                    encoded_len = len(
                        json.dumps(value, default=str).encode("utf-8")
                    )
                except Exception:
                    continue
                if encoded_len > max_bytes:
                    continue
            trimmed[key] = value
        return trimmed

    def _relation_paths_for_model(self, model_ref: str) -> set[str]:
        """Paths containing a dot that are referenced for the given model."""
        if self._referenced_paths_by_model is None:
            self._referenced_paths_by_model = self._collect_referenced_paths()
        paths = self._referenced_paths_by_model.get(model_ref, set())
        return {p for p in paths if has_relation_segment(p)}

    def _build_queryset_with_prefetch(
        self, model: type[models.Model], model_ref: str
    ) -> models.QuerySet:
        """Root-record queryset with row-level scope and select/prefetch applied."""
        queryset = scope_queryset(model._default_manager.all(), self.user)
        return self._apply_prefetch(queryset, model_ref)

    def _apply_prefetch(
        self, queryset: models.QuerySet, model_ref: str
    ) -> models.QuerySet:
        paths = self._relation_paths_for_model(model_ref)
        if not paths:
            return queryset
        select_related, prefetch_related = build_prefetch_plan(queryset.model, paths)
        if select_related:
            queryset = queryset.select_related(*select_related)
        if prefetch_related:
            queryset = queryset.prefetch_related(*prefetch_related)
        return queryset

    def _collect_referenced_paths(self) -> dict[str, set[str]]:
        """
        Walk every step's lexical content once and group discovered
        ``data-reference`` paths by the model they're resolved against.

        Three sources are inspected, in priority order:

          1. ``layout_settings.styleDrafts[stepId].textContent`` — in-flight
             draft edits from the builder. These supersede the saved template
             so live preview reflects the current chip state.
          2. ``StyleTemplate.text_content`` — referenced via ``styleTemplateId``.
             Bulk-fetched in one query.
          3. ``GroupTemplate.text_content`` — referenced via ``groupTemplateId``.
             Bulk-fetched in one query.

        Steps with a draft override skip the StyleTemplate fetch entirely.
        """
        # Lazy imports — avoid a circular import via apps registry warm-up.
        from ..models import GroupTemplate, StyleTemplate

        style_drafts_by_step = self._read_style_drafts()

        style_ids: set[str] = set()
        group_ids: set[str] = set()
        steps_by_style: dict[str, list[dict]] = {}
        steps_by_group: dict[str, list[dict]] = {}
        steps_with_draft_states: list[tuple[dict, object]] = []

        for step_id, step in self.steps_by_id.items():
            if not isinstance(step, dict):
                continue

            draft_state = style_drafts_by_step.get(step_id)
            if draft_state is not None:
                steps_with_draft_states.append((step, draft_state))
            else:
                style_id = step.get("style_template_id") or step.get("styleTemplateId")
                if isinstance(style_id, str) and style_id:
                    style_ids.add(style_id)
                    steps_by_style.setdefault(style_id, []).append(step)

            group_id = step.get("group_template_id") or step.get("groupTemplateId")
            if isinstance(group_id, str) and group_id:
                group_ids.add(group_id)
                steps_by_group.setdefault(group_id, []).append(step)

        style_states: dict[str, object] = {}
        if style_ids:
            for row in StyleTemplate.objects.filter(id__in=style_ids).only(
                "id", "text_content"
            ):
                style_states[str(row.id)] = row.text_content
        group_states: dict[str, object] = {}
        if group_ids:
            for row in GroupTemplate.objects.filter(id__in=group_ids).only(
                "id", "text_content"
            ):
                group_states[str(row.id)] = row.text_content

        paths_by_model: dict[str, set[str]] = {}

        def _attach(step: dict, state: object) -> None:
            model_ref = step.get("resolvedModelId") or step.get("resolved_model_id")
            if not isinstance(model_ref, str) or not model_ref:
                return
            paths = collect_data_reference_paths(state)
            if not paths:
                return
            paths_by_model.setdefault(model_ref, set()).update(paths)

        for step, draft_state in steps_with_draft_states:
            _attach(step, draft_state)

        for style_id, steps in steps_by_style.items():
            state = style_states.get(style_id)
            if state is None:
                continue
            for step in steps:
                _attach(step, state)

        for group_id, steps in steps_by_group.items():
            state = group_states.get(group_id)
            if state is None:
                continue
            for step in steps:
                _attach(step, state)

        # Also collect flat & dotted paths referenced by subtitleFields,
        # matchGroup, jsonSource, and childAggregates so prefetch & field
        # trimming never drop a field needed at runtime.
        for step in self.steps_by_id.values():
            if not isinstance(step, dict):
                continue
            model_ref = step.get("resolvedModelId") or step.get("resolved_model_id")
            if isinstance(model_ref, str) and model_ref:
                subtitle_fields = get_step_subtitle_fields(step)
                if subtitle_fields:
                    for spec in subtitle_fields:
                        if isinstance(spec, str) and spec.strip():
                            paths_by_model.setdefault(model_ref, set()).add(spec.strip())
                        elif isinstance(spec, dict):
                            for key in ("field", "ofField"):
                                fpath = spec.get(key)
                                if isinstance(fpath, str) and fpath.strip():
                                    paths_by_model.setdefault(model_ref, set()).add(
                                        fpath.strip()
                                    )
                match_group = get_step_match_group(step)
                if match_group:
                    target_step = self.steps_by_id.get(
                        match_group.get("targetStepId", "")
                    )
                    target_field = match_group.get("targetField")
                    if (
                        isinstance(target_step, dict)
                        and isinstance(target_field, str)
                        and target_field.strip()
                    ):
                        t_ref = target_step.get("resolvedModelId") or target_step.get(
                            "resolved_model_id"
                        )
                        if isinstance(t_ref, str) and t_ref:
                            paths_by_model.setdefault(t_ref, set()).add(
                                target_field.strip()
                            )

            aggs = get_step_child_aggregates(step)
            if aggs:
                for agg in aggs:
                    fpath = agg.get("field")
                    target_step_id = agg.get("stepId")
                    if not isinstance(fpath, str) or not fpath.strip():
                        continue
                    target_steps = (
                        [self.steps_by_id.get(target_step_id)]
                        if isinstance(target_step_id, str)
                        else list(self.steps_by_id.values())
                    )
                    for target_step in target_steps:
                        if not isinstance(target_step, dict):
                            continue
                        t_ref = target_step.get("resolvedModelId") or target_step.get(
                            "resolved_model_id"
                        )
                        if isinstance(t_ref, str) and t_ref:
                            paths_by_model.setdefault(t_ref, set()).add(fpath.strip())

        return paths_by_model

    def _read_style_drafts(self) -> dict[str, object]:
        """
        Extract ``{step_id: text_content}`` from ``layout_settings.styleDrafts``.

        Accepts both camelCase (``styleDrafts``/``textContent``) and snake_case
        (``style_drafts``/``text_content``) since the request may travel
        through CamelCaseJSONParser or arrive raw from a stored template
        version.
        """
        layout = self.layout_settings or {}
        drafts = layout.get("styleDrafts") or layout.get("style_drafts")
        if not isinstance(drafts, dict):
            return {}
        result: dict[str, object] = {}
        for step_id, draft in drafts.items():
            if not isinstance(draft, dict):
                continue
            text_content = draft.get("textContent")
            if text_content is None:
                text_content = draft.get("text_content")
            if text_content is None:
                continue
            result[str(step_id)] = text_content
        return result

    def _process_structure_step(
        self,
        *,
        step_id: str,
        model,
        visible_ancestor_id: str | None,
        group_ancestor_id: str | None,
        result: GenerationResult,
    ) -> None:
        step = self.steps_by_id[step_id]
        model_ref = build_model_ref(model)
        app_label = model._meta.app_label
        model_name = model._meta.model_name or ""
        if not is_model_accessible_for_user(self.user, app_label, model_name):
            return

        is_visible = is_step_visible(step)
        is_group = is_group_step(step)
        break_out_of_group = breaks_out_of_group(step)
        effective_group_ancestor_id = None if break_out_of_group else group_ancestor_id

        current_ancestor = visible_ancestor_id
        current_group_ancestor = effective_group_ancestor_id
        structure_node_id = f"struct:{step_id}"

        if is_reference_step(step):
            # Structure previews have one node per model step; the target may
            # be created by a later step, so linking happens after the walk.
            if visible_ancestor_id is not None:
                self._pending_references.append(
                    (
                        visible_ancestor_id,
                        f"{app_label}.{model_name}",
                        step.get("relationship") or "",
                    )
                )
            return

        if is_visible:
            label = step.get("label") or step.get("relationship") or model.__name__
            result.nodes.append(
                GeneratedNode(
                    id=structure_node_id,
                    app_label=app_label,
                    model_name=model_name,
                    record_pk="",
                    label=label,
                    display_name=model_ref,
                    fields={},
                    style_template_id=step.get("styleTemplateId"),
                    group_template_id=step.get("groupTemplateId"),
                    parent_id=effective_group_ancestor_id,
                    is_group=is_group,
                    step_ui_ids=[step_id],
                )
            )

            if visible_ancestor_id is not None:
                result.edges.append(
                    GeneratedEdge(
                        source=visible_ancestor_id,
                        target=structure_node_id,
                        relationship=step.get("relationship") or "",
                    )
                )

            current_ancestor = structure_node_id
            if is_group:
                current_group_ancestor = structure_node_id

        for child_step_id in step.get("childIds", []):
            child_step = self.steps_by_id[child_step_id]
            if get_step_json_source(child_step) is not None:
                self._process_structure_step(
                    step_id=child_step_id,
                    model=model,
                    visible_ancestor_id=current_ancestor,
                    group_ancestor_id=current_group_ancestor,
                    result=result,
                )
                continue
            relationship_name = child_step.get("relationship")
            if not relationship_name:
                continue
            related_model = child_step.get("resolvedModelId")
            if isinstance(related_model, str) and related_model:
                app_label, object_name = related_model.split(".", 1)
                next_model = apps.get_model(app_label, object_name)
            else:
                next_model = apps.get_model(
                    *build_model_ref(
                        resolve_related_model(
                            model,
                            relationship_name,
                            user=self.user,
                        )
                    ).split(".", 1)
                )
            self._process_structure_step(
                step_id=child_step_id,
                model=next_model,
                visible_ancestor_id=current_ancestor,
                group_ancestor_id=current_group_ancestor,
                result=result,
            )
