from __future__ import annotations

from django.apps import apps

from .generation_steps import (
    GenerationStepValidationError,
    resolve_related_model,
    validate_generation_root_model,
    validate_step_filter,
)

VISIBLE_STEP = "visible"
HIDDEN_STEP = "hidden"
STEP_VISIBILITY_CHOICES = {VISIBLE_STEP, HIDDEN_STEP}

GROUP_MODE_NONE = "none"
GROUP_MODE_GROUP = "group"
GROUP_MODE_BREAKOUT = "breakout"
# A reference step draws a line to the record wherever it already appears
# instead of adding a node; nothing below it is traversed.
GROUP_MODE_REFERENCE = "reference"
STEP_GROUP_MODE_CHOICES = {
    GROUP_MODE_NONE,
    GROUP_MODE_GROUP,
    GROUP_MODE_BREAKOUT,
    GROUP_MODE_REFERENCE,
}


def build_model_ref(model) -> str:
    return f"{model._meta.app_label}.{model.__name__}"


def get_definition_steps_by_id(definition: dict) -> dict[str, dict]:
    value = definition.get("stepsById")
    return value if isinstance(value, dict) else {}


def get_step_visibility(step: dict) -> str:
    value = step.get("visibility", VISIBLE_STEP)
    return (
        value
        if isinstance(value, str) and value in STEP_VISIBILITY_CHOICES
        else VISIBLE_STEP
    )


def get_step_group_mode(step: dict) -> str:
    value = step.get("groupMode", GROUP_MODE_NONE)
    return (
        value
        if isinstance(value, str) and value in STEP_GROUP_MODE_CHOICES
        else GROUP_MODE_NONE
    )


def is_step_visible(step: dict) -> bool:
    return get_step_visibility(step) == VISIBLE_STEP


def is_group_step(step: dict) -> bool:
    return is_step_visible(step) and get_step_group_mode(step) == GROUP_MODE_GROUP


def breaks_out_of_group(step: dict) -> bool:
    return get_step_group_mode(step) == GROUP_MODE_BREAKOUT


def is_reference_step(step: dict) -> bool:
    return get_step_group_mode(step) == GROUP_MODE_REFERENCE


def resolve_model_ref(model_ref: str, user=None):
    validate_generation_root_model(model_ref, user=user)
    app_label, model_name = model_ref.split(".")
    return apps.get_model(app_label, model_name)


def normalize_model_ref(model_ref, user=None):
    if not isinstance(model_ref, str) or not model_ref:
        return model_ref

    try:
        return build_model_ref(resolve_model_ref(model_ref, user=user))
    except GenerationStepValidationError:
        return model_ref


def _normalize_json_source(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    normalized: dict = {
        "field": raw.get("field"),
    }
    if "path" in raw and raw.get("path") not in (None, ""):
        normalized["path"] = raw.get("path")
    if "keyField" in raw or "key_field" in raw:
        normalized["keyField"] = raw.get("keyField", raw.get("key_field"))
    if "idField" in raw or "id_field" in raw:
        normalized["idField"] = raw.get("idField", raw.get("id_field"))
    if "displayField" in raw or "display_field" in raw:
        normalized["displayField"] = raw.get("displayField", raw.get("display_field"))
    raw_cross_ref = raw.get("crossRef", raw.get("cross_ref"))
    if isinstance(raw_cross_ref, list):
        cross_refs = []
        for entry in raw_cross_ref:
            if isinstance(entry, dict):
                cross_refs.append(
                    {
                        "path": entry.get("path"),
                        "matchField": entry.get("matchField", entry.get("match_field")),
                        "as": entry.get("as"),
                    }
                )
            else:
                cross_refs.append(entry)
        normalized["crossRef"] = cross_refs
    elif raw_cross_ref is not None:
        normalized["crossRef"] = raw_cross_ref
    return normalized


def _normalize_match_group(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    normalized: dict = {
        "targetStepId": raw.get("targetStepId", raw.get("target_step_id")),
        "targetField": raw.get("targetField", raw.get("target_field", "$display")),
        "sourceField": raw.get("sourceField", raw.get("source_field")),
    }
    source_rel = raw.get("sourceRelation", raw.get("source_relation"))
    if source_rel not in (None, ""):
        normalized["sourceRelation"] = source_rel
    source_filter = raw.get("sourceFilter", raw.get("source_filter"))
    if source_filter not in (None, {}):
        normalized["sourceFilter"] = source_filter
    if "caseInsensitive" in raw or "case_insensitive" in raw:
        normalized["caseInsensitive"] = bool(
            raw.get("caseInsensitive", raw.get("case_insensitive", True))
        )
    return normalized


VALID_AGGREGATE_OPS = frozenset({"count", "sum", "distinct"})


def _normalize_child_aggregates(raw) -> list | None:
    if not isinstance(raw, list):
        return None
    normalized: list = []
    for item in raw:
        if not isinstance(item, dict):
            normalized.append(item)
            continue
        entry: dict = {
            "as": item.get("as"),
            "op": item.get("op"),
        }
        step_id = item.get("stepId", item.get("step_id"))
        if step_id not in (None, ""):
            entry["stepId"] = step_id
        if item.get("field") not in (None, ""):
            entry["field"] = item.get("field")
        if "scale" in item and item.get("scale") is not None:
            entry["scale"] = item.get("scale")
        if "round" in item and item.get("round") is not None:
            entry["round"] = item.get("round")
        normalized.append(entry)
    return normalized


def _normalize_subtitle_fields(raw) -> list | None:
    if not isinstance(raw, list):
        return None
    normalized: list = []
    for item in raw:
        if isinstance(item, str):
            normalized.append(item)
        elif isinstance(item, dict):
            entry: dict = {"field": item.get("field")}
            of_field = item.get("ofField", item.get("of_field"))
            if of_field not in (None, ""):
                entry["ofField"] = of_field
            if "prefix" in item and item.get("prefix") is not None:
                entry["prefix"] = item.get("prefix")
            if "suffix" in item and item.get("suffix") is not None:
                entry["suffix"] = item.get("suffix")
            if "whenTrue" in item or "when_true" in item:
                entry["whenTrue"] = item.get("whenTrue", item.get("when_true"))
            if "whenFalse" in item or "when_false" in item:
                entry["whenFalse"] = item.get("whenFalse", item.get("when_false"))
            normalized.append(entry)
        else:
            normalized.append(item)
    return normalized


def get_step_json_source(step: dict) -> dict | None:
    raw = step.get("jsonSource", step.get("json_source"))
    return _normalize_json_source(raw) if isinstance(raw, dict) else None


def get_step_match_group(step: dict) -> dict | None:
    raw = step.get("matchGroup", step.get("match_group"))
    return _normalize_match_group(raw) if isinstance(raw, dict) else None


def get_step_child_aggregates(step: dict) -> list | None:
    raw = step.get("childAggregates", step.get("child_aggregates"))
    return _normalize_child_aggregates(raw) if isinstance(raw, list) else None


def get_step_subtitle_fields(step: dict) -> list | None:
    raw = step.get("subtitleFields", step.get("subtitle_fields"))
    return _normalize_subtitle_fields(raw) if isinstance(raw, list) else None


def normalize_generation_definition(definition: dict, user=None) -> dict:
    if not isinstance(definition, dict):
        return definition

    raw_steps_by_id = definition.get("stepsById", definition.get("steps_by_id", {}))
    steps_by_id = {}
    if isinstance(raw_steps_by_id, dict):
        for step_id, step in raw_steps_by_id.items():
            if not isinstance(step, dict):
                steps_by_id[step_id] = step
                continue

            normalized_step = {
                "id": step.get("id", step_id),
                "parentId": step.get("parentId", step.get("parent_id")),
                "childIds": step.get("childIds", step.get("child_ids", [])),
                "relationship": step.get("relationship"),
                "resolvedModelId": normalize_model_ref(
                    step.get("resolvedModelId", step.get("resolved_model_id")),
                    user=user,
                ),
                "visibility": step.get("visibility", VISIBLE_STEP),
                "groupMode": step.get(
                    "groupMode", step.get("group_mode", GROUP_MODE_NONE)
                ),
                "styleTemplateId": step.get(
                    "styleTemplateId", step.get("style_template_id")
                ),
                "groupTemplateId": step.get(
                    "groupTemplateId", step.get("group_template_id")
                ),
                "label": step.get("label"),
                "filter": step.get("filter"),
            }
            if "keepEmptyGroups" in step or "keep_empty_groups" in step:
                normalized_step["keepEmptyGroups"] = bool(
                    step.get("keepEmptyGroups", step.get("keep_empty_groups", False))
                )
            if "jsonSource" in step or "json_source" in step:
                raw_json_source = step.get("jsonSource", step.get("json_source"))
                normalized_step["jsonSource"] = (
                    _normalize_json_source(raw_json_source)
                    if isinstance(raw_json_source, dict)
                    else raw_json_source
                )
            if "matchGroup" in step or "match_group" in step:
                raw_match_group = step.get("matchGroup", step.get("match_group"))
                normalized_step["matchGroup"] = (
                    _normalize_match_group(raw_match_group)
                    if isinstance(raw_match_group, dict)
                    else raw_match_group
                )
            if "subtitleFields" in step or "subtitle_fields" in step:
                raw_subtitle = step.get("subtitleFields", step.get("subtitle_fields"))
                normalized_step["subtitleFields"] = (
                    _normalize_subtitle_fields(raw_subtitle)
                    if isinstance(raw_subtitle, list)
                    else raw_subtitle
                )
            if "childAggregates" in step or "child_aggregates" in step:
                raw_aggs = step.get("childAggregates", step.get("child_aggregates"))
                normalized_step["childAggregates"] = (
                    _normalize_child_aggregates(raw_aggs)
                    if isinstance(raw_aggs, list)
                    else raw_aggs
                )
            steps_by_id[step_id] = normalized_step

    normalized = {
        "rootStepId": definition.get("rootStepId", definition.get("root_step_id")),
        "stepsById": steps_by_id,
    }
    if "autoLinkReferences" in definition or "auto_link_references" in definition:
        normalized["autoLinkReferences"] = bool(
            definition.get(
                "autoLinkReferences", definition.get("auto_link_references", False)
            )
        )
    if "hideEmptyGroups" in definition or "hide_empty_groups" in definition:
        normalized["hideEmptyGroups"] = bool(
            definition.get("hideEmptyGroups", definition.get("hide_empty_groups", True))
        )
    return normalized


def validate_generation_definition(
    root_model_ref: str, definition: dict, user=None
) -> None:
    definition = normalize_generation_definition(definition, user=user)
    root_model = resolve_model_ref(root_model_ref, user=user)
    canonical_root_model_ref = build_model_ref(root_model)

    if not isinstance(definition, dict):
        raise GenerationStepValidationError("definition must be an object.")

    root_step_id = definition.get("rootStepId")
    if not isinstance(root_step_id, str) or not root_step_id:
        raise GenerationStepValidationError("definition.rootStepId is required.")

    steps_by_id = definition.get("stepsById")
    if not isinstance(steps_by_id, dict) or not steps_by_id:
        raise GenerationStepValidationError("definition.stepsById must be an object.")

    if root_step_id not in steps_by_id:
        raise GenerationStepValidationError(
            "definition.rootStepId must reference an existing step."
        )

    visited: set[str] = set()
    visiting: set[str] = set()
    resolved_models_by_step: dict[str, object] = {}

    def _validate_subtitle_fields(step_id: str, subtitle_fields) -> None:
        if subtitle_fields is None:
            return
        if not isinstance(subtitle_fields, list):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.subtitleFields must be a list."
            )
        for idx, item in enumerate(subtitle_fields):
            if isinstance(item, str):
                if not item.strip():
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.subtitleFields[{idx}] must not be empty."
                    )
            elif isinstance(item, dict):
                field_name = item.get("field")
                if not isinstance(field_name, str) or not field_name.strip():
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.subtitleFields[{idx}].field must be a non-empty string."
                    )
            else:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.subtitleFields[{idx}] must be a string or object."
                )

    def visit(step_id: str, current_model, *, is_root: bool) -> None:
        if step_id in visiting:
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id} participates in a cycle."
            )
        if step_id in visited:
            return

        step = steps_by_id.get(step_id)
        if not isinstance(step, dict):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id} must be an object."
            )

        visiting.add(step_id)

        if step.get("id") not in (None, step_id):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.id must match the step key."
            )

        visibility = step.get("visibility", VISIBLE_STEP)
        if visibility not in STEP_VISIBILITY_CHOICES:
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.visibility must be one of: "
                f"{', '.join(sorted(STEP_VISIBILITY_CHOICES))}."
            )

        group_mode = step.get("groupMode", GROUP_MODE_NONE)
        if group_mode not in STEP_GROUP_MODE_CHOICES:
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.groupMode must be one of: "
                f"{', '.join(sorted(STEP_GROUP_MODE_CHOICES))}."
            )

        child_ids = step.get("childIds", [])
        if not isinstance(child_ids, list):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.childIds must be a list."
            )
        if len(child_ids) != len(
            {child_id for child_id in child_ids if isinstance(child_id, str)}
        ):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.childIds must not contain duplicates."
            )

        resolved_model_id = step.get("resolvedModelId")
        if not isinstance(resolved_model_id, str) or not resolved_model_id:
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.resolvedModelId is required."
            )

        _validate_subtitle_fields(step_id, step.get("subtitleFields"))

        parent_id = step.get("parentId")
        has_json_source = "jsonSource" in step and step.get("jsonSource") is not None

        if is_root:
            if parent_id not in (None, ""):
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.parentId must be null for the root step."
                )
            if step.get("relationship") not in (None, ""):
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.relationship must be empty for the root step."
                )
            if has_json_source:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.jsonSource is not supported on the root step."
                )
            if resolved_model_id != canonical_root_model_ref:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.resolvedModelId must match rootModel."
                )
            if step.get("filter") not in (None, {}):
                raise GenerationStepValidationError(
                    "Root step filters are not supported."
                )
            next_model = current_model
        else:
            if not isinstance(parent_id, str) or parent_id not in steps_by_id:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.parentId must reference an existing step."
                )

            if has_json_source:
                json_source = step.get("jsonSource")
                if not isinstance(json_source, dict):
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.jsonSource must be an object."
                    )
                field_name = json_source.get("field")
                if not isinstance(field_name, str) or not field_name.strip():
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.jsonSource.field is required."
                    )
                try:
                    field_obj = current_model._meta.get_field(field_name)
                except Exception as exc:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.jsonSource.field: "
                        f'"{field_name}" does not exist on "{build_model_ref(current_model)}".'
                    ) from exc
                if getattr(field_obj, "is_relation", False):
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.jsonSource.field: "
                        f'"{field_name}" must be a concrete data field, not a relation.'
                    )
                if "path" in json_source and not isinstance(json_source["path"], str):
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.jsonSource.path must be a string."
                    )
                for key_attr in ("keyField", "idField", "displayField"):
                    if key_attr in json_source and (
                        not isinstance(json_source[key_attr], str)
                        or not json_source[key_attr].strip()
                    ):
                        raise GenerationStepValidationError(
                            f"definition.stepsById.{step_id}.jsonSource.{key_attr} must be a non-empty string."
                        )
                if "crossRef" in json_source:
                    cross_refs = json_source["crossRef"]
                    if not isinstance(cross_refs, list):
                        raise GenerationStepValidationError(
                            f"definition.stepsById.{step_id}.jsonSource.crossRef must be a list."
                        )
                    for idx, cref in enumerate(cross_refs):
                        if not isinstance(cref, dict):
                            raise GenerationStepValidationError(
                                f"definition.stepsById.{step_id}.jsonSource.crossRef[{idx}] must be an object."
                            )
                        for req_key in ("path", "as"):
                            val = cref.get(req_key)
                            if not isinstance(val, str) or not val.strip():
                                raise GenerationStepValidationError(
                                    f"definition.stepsById.{step_id}.jsonSource.crossRef[{idx}].{req_key} is required."
                                )
                        if cref.get("matchField") is not None and (
                            not isinstance(cref.get("matchField"), str)
                            or not cref["matchField"].strip()
                        ):
                            raise GenerationStepValidationError(
                                f"definition.stepsById.{step_id}.jsonSource.crossRef[{idx}].matchField must be a non-empty string."
                            )
                expected_model = current_model
                expected_model_ref = build_model_ref(expected_model)
                if resolved_model_id != expected_model_ref:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.resolvedModelId must be "
                        f'"{expected_model_ref}".'
                    )
            else:
                relationship = step.get("relationship")
                if not isinstance(relationship, str) or not relationship:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.relationship is required."
                    )

                try:
                    expected_model = resolve_related_model(
                        current_model, relationship, user=user
                    )
                except GenerationStepValidationError as exc:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.relationship: {exc}"
                    ) from exc
                expected_model_ref = build_model_ref(expected_model)
                if resolved_model_id != expected_model_ref:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.resolvedModelId must be "
                        f'"{expected_model_ref}".'
                    )

                try:
                    validate_step_filter(expected_model, step.get("filter"))
                except GenerationStepValidationError as exc:
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.filter: {exc}"
                    ) from exc

            parent = steps_by_id[parent_id]
            parent_child_ids = parent.get("childIds", [])
            if step_id not in parent_child_ids:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.parentId must match the parent's childIds."
                )

            next_model = expected_model

        resolved_models_by_step[step_id] = next_model

        for child_id in child_ids:
            if not isinstance(child_id, str) or child_id not in steps_by_id:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.childIds must reference existing steps."
                )

            child = steps_by_id[child_id]
            if child.get("parentId") != step_id:
                raise GenerationStepValidationError(
                    f'definition.stepsById.{child_id}.parentId must equal "{step_id}".'
                )

            visit(child_id, next_model, is_root=False)

        visiting.remove(step_id)
        visited.add(step_id)

    visit(root_step_id, root_model, is_root=True)

    unreachable = sorted(step_id for step_id in steps_by_id if step_id not in visited)
    if unreachable:
        raise GenerationStepValidationError(
            "definition.stepsById contains unreachable steps: "
            + ", ".join(unreachable)
            + "."
        )

    # Validate matchGroup references once every step's model is resolved.
    for step_id, step in steps_by_id.items():
        if "matchGroup" not in step or step.get("matchGroup") is None:
            continue
        match_group = step.get("matchGroup")
        if not isinstance(match_group, dict):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.matchGroup must be an object."
            )
        target_step_id = match_group.get("targetStepId")
        if not isinstance(target_step_id, str) or target_step_id not in steps_by_id:
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.matchGroup.targetStepId must reference an existing step."
            )
        if not is_group_step(steps_by_id[target_step_id]):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.matchGroup.targetStepId must reference a visible group step."
            )
        target_field = match_group.get("targetField", "$display")
        if not isinstance(target_field, str) or not target_field.strip():
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.matchGroup.targetField must be a non-empty string."
            )
        source_field = match_group.get("sourceField")
        if not isinstance(source_field, str) or not source_field.strip():
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.matchGroup.sourceField is required."
            )

        step_model = resolved_models_by_step[step_id]
        source_relation = match_group.get("sourceRelation")
        if source_relation is not None:
            if not isinstance(source_relation, str) or not source_relation.strip():
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceRelation must be a non-empty string."
                )
            try:
                rel_model = resolve_related_model(
                    step_model, source_relation, user=user
                )
            except GenerationStepValidationError as exc:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceRelation: {exc}"
                ) from exc
            try:
                validate_step_filter(rel_model, match_group.get("sourceFilter"))
            except GenerationStepValidationError as exc:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceFilter: {exc}"
                ) from exc
            try:
                rel_model._meta.get_field(source_field)
            except Exception as exc:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceField: "
                    f'"{source_field}" does not exist on "{build_model_ref(rel_model)}".'
                ) from exc
        else:
            if match_group.get("sourceFilter") not in (None, {}):
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceFilter requires sourceRelation."
                )
            try:
                step_model._meta.get_field(source_field)
            except Exception as exc:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.matchGroup.sourceField: "
                    f'"{source_field}" does not exist on "{build_model_ref(step_model)}".'
                ) from exc

    # Validate childAggregates declarations on group steps.
    for step_id, step in steps_by_id.items():
        if "childAggregates" not in step or step.get("childAggregates") is None:
            continue
        aggs = step.get("childAggregates")
        if not isinstance(aggs, list):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.childAggregates must be a list."
            )
        if not is_group_step(step):
            raise GenerationStepValidationError(
                f"definition.stepsById.{step_id}.childAggregates is only supported on visible group steps."
            )
        for idx, agg in enumerate(aggs):
            if not isinstance(agg, dict):
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.childAggregates[{idx}] must be an object."
                )
            as_name = agg.get("as")
            if not isinstance(as_name, str) or not as_name.strip():
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.childAggregates[{idx}].as is required."
                )
            op = agg.get("op")
            if op not in VALID_AGGREGATE_OPS:
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.childAggregates[{idx}].op must be one of: "
                    f"{', '.join(sorted(VALID_AGGREGATE_OPS))}."
                )
            target_child_step = agg.get("stepId")
            if target_child_step is not None and (
                not isinstance(target_child_step, str)
                or target_child_step not in steps_by_id
            ):
                raise GenerationStepValidationError(
                    f"definition.stepsById.{step_id}.childAggregates[{idx}].stepId must reference an existing step."
                )
            if op in ("sum", "distinct"):
                agg_field = agg.get("field")
                if not isinstance(agg_field, str) or not agg_field.strip():
                    raise GenerationStepValidationError(
                        f"definition.stepsById.{step_id}.childAggregates[{idx}].field is required for op={op!r}."
                    )
