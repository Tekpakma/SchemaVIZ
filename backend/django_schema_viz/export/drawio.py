"""
draw.io Exporter — transforms a Drawing's react_flow_state + lexical_state
into a valid .drawio XML file (mxGraphModel format).

Usage:
    from django_schema_viz.export.drawio import export_drawing_to_drawio
    xml_string = export_drawing_to_drawio(drawing)

The exported XML can be opened directly in draw.io / diagrams.net.
"""

from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom.minidom import parseString
from typing import Any
from html import escape
import json
import re

from .shape_registry import get_drawio_style
from ._lexical_utils import (
    TEXT_FORMAT_BOLD,
    TEXT_FORMAT_ITALIC,
    TEXT_FORMAT_UNDERLINE,
    has_text_format as _has_text_format,
    parse_inline_style_string as _parse_inline_style_string,
    normalize_label_styles as _normalize_label_styles,
    normalize_style_key_to_css as _normalize_style_key_to_css,
    serialize_inline_label_styles as _serialize_inline_label_styles,
    resolve_known_placeholders as _resolve_known_placeholders,
    resolve_placeholder_value as _resolve_placeholder_value,
    normalize_text_alignment as _normalize_text_alignment,
    parse_lexical_json,
    extract_text_recursive as _extract_text_recursive,
)


def export_drawing_to_drawio(
    react_flow_state: dict[str, Any],
    lexical_state: dict[str, Any] | None = None,
    background: str = "#ffffff",
) -> str:
    """
    Convert a Drawing's state into draw.io XML.

    Args:
        react_flow_state: The serialized ReactFlow state containing nodes, edges, viewport.
        lexical_state: Optional map of node_id -> Lexical editor state for text labels.
        background: Page background hex color, or "transparent" to leave unset.

    Returns:
        A string of valid draw.io XML (mxGraphModel).
    """
    lexical_state = lexical_state or {}

    nodes: list[dict] = react_flow_state.get("nodes", [])
    edges: list[dict] = react_flow_state.get("edges", [])
    viewport: dict = react_flow_state.get("viewport", {})
    is_dark = _is_dark_color(background)

    page_width, page_height = _compute_page_size(nodes)

    # Build mxGraphModel
    model = Element("mxGraphModel")
    model.set("dx", str(int(viewport.get("x", 0))))
    model.set("dy", str(int(viewport.get("y", 0))))
    model.set("grid", "1")
    model.set("gridSize", "10")
    model.set("guides", "1")
    model.set("tooltips", "1")
    model.set("connect", "1")
    model.set("arrows", "1")
    model.set("fold", "1")
    model.set("page", "1")
    model.set("pageScale", "1")
    model.set("pageWidth", str(page_width))
    model.set("pageHeight", str(page_height))
    if background != "transparent":
        model.set("background", background)

    root = SubElement(model, "root")

    # Required root cells (draw.io convention)
    cell_0 = SubElement(root, "mxCell")
    cell_0.set("id", "0")

    cell_1 = SubElement(root, "mxCell")
    cell_1.set("id", "1")
    cell_1.set("parent", "0")

    # Track cell IDs for edge references
    node_id_map: dict[str, str] = {}
    node_by_id: dict[str, dict] = {
        str(node.get("id")): node for node in nodes if node.get("id") is not None
    }

    # Process nodes — topologically sorted so outer groups precede nested groups and leaves
    sorted_nodes = _sort_nodes_parents_first(nodes)

    for idx, node in enumerate(sorted_nodes):
        node_id = node.get("id", f"node_{idx}")
        cell_id = f"cell_{idx + 2}"  # offset by 2 for root cells
        node_id_map[node_id] = cell_id

        node_type = node.get("type", "")
        data = node.get("data", {})
        style_obj = node.get("style", {})
        presentation = data.get("presentation")

        # Determine parent (for grouped nodes)
        parent_id = node.get("parentId") or node.get("parentNode")
        parent_cell = node_id_map.get(parent_id, "1") if parent_id else "1"
        parent_node = node_by_id.get(str(parent_id)) if parent_id else None

        # Extract label
        if node_type == "group":
            label = _extract_group_label(node_id, data, lexical_state, is_dark=is_dark)
        elif presentation in {"icon-first", "subnet-bar"}:
            label = _extract_structured_leaf_label(
                node_id, data, lexical_state, presentation=presentation, is_dark=is_dark
            )
        else:
            label = _extract_label(node_id, data, lexical_state)

        # Build style string
        if node_type == "group":
            style = _build_group_style(data, style_obj, is_dark=is_dark)
        else:
            style = _build_node_style(data, style_obj, is_dark=is_dark)

        # Dimensions & position (for icon-first, center the 44x44 native emblem cell so
        # draw.io edges snap directly to the emblem while the caption sits below!)
        width, height = _get_dimensions(node)
        position = _get_drawio_node_position(node, parent_node)
        geo_x = position.get("x", 0.0)
        geo_y = position.get("y", 0.0)
        geo_w = float(width)
        geo_h = float(height)
        if node_type != "group" and presentation == "icon-first":
            emblem_size = min(44.0, max(28.0, geo_w - 12.0))
            geo_x = geo_x + (geo_w - emblem_size) / 2.0
            geo_y = geo_y + 4.0
            geo_w = emblem_size
            geo_h = emblem_size

        # Create mxCell
        cell = SubElement(root, "mxCell")
        cell.set("id", cell_id)
        cell.set("value", label)
        cell.set("style", style)
        cell.set("vertex", "1")
        cell.set("parent", parent_cell)

        if node_type == "group":
            cell.set("connectable", "0")

        geo = SubElement(cell, "mxGeometry")
        geo.set("x", str(round(geo_x)))
        geo.set("y", str(round(geo_y)))
        geo.set("width", str(round(geo_w)))
        geo.set("height", str(round(geo_h)))
        geo.set("as", "geometry")

    # Process edges
    for idx, edge in enumerate(edges):
        edge_id = f"edge_{idx}"
        source_id = edge.get("source", "")
        target_id = edge.get("target", "")

        source_cell = node_id_map.get(source_id)
        target_cell = node_id_map.get(target_id)

        if not source_cell or not target_cell:
            continue

        style = _build_edge_style(edge)
        label = edge.get("label", "")

        cell = SubElement(root, "mxCell")
        cell.set("id", edge_id)
        cell.set("value", label)
        cell.set("style", style)
        cell.set("edge", "1")
        cell.set("parent", "1")
        cell.set("source", source_cell)
        cell.set("target", target_cell)

        geo = SubElement(cell, "mxGeometry")
        geo.set("relative", "1")
        geo.set("as", "geometry")
        _append_edge_geometry_points(geo, edge)

    # Serialize to XML string
    raw_xml = tostring(model, encoding="unicode")
    return parseString(raw_xml).toprettyxml(indent="  ", encoding=None)


# ============================================================================
# INTERNAL HELPERS
# ============================================================================


_DRAWIO_EMBLEM_COLORS: dict[str, str] = {
    "server": "#c85a08",
    "hexagon": "#0f766e",
    "cylinder": "#1d4ed8",
    "database": "#1d4ed8",
    "pill": "#475569",
    "chamfer": "#475569",
    "diamond": "#6d28d9",
    "gateway": "#6d28d9",
    "shield": "#b91c1c",
    "cloud": "#0369a1",
    "stack": "#047857",
    "queue": "#be185d",
    "document": "#52525b",
    "folder": "#3b5bdb",
    "person": "#374151",
    "network": "#0f766e",
    "globe": "#0f766e",
    "default": "#334155",
    "box": "#334155",
}

_DRAWIO_AWS4_RES_ICONS: dict[str, str] = {
    "server": "mxgraph.aws4.ec2",
    "hexagon": "mxgraph.aws4.ecs",
    "cylinder": "mxgraph.aws4.rds",
    "database": "mxgraph.aws4.rds",
    "pill": "mxgraph.aws4.compute_optimizer",
    "chamfer": "mxgraph.aws4.compute_optimizer",
    "diamond": "mxgraph.aws4.elastic_load_balancing",
    "gateway": "mxgraph.aws4.api_gateway",
    "shield": "mxgraph.aws4.shield",
    "cloud": "mxgraph.aws4.vpc",
    "stack": "mxgraph.aws4.s3",
    "queue": "mxgraph.aws4.sqs",
    "document": "mxgraph.aws4.cloudformation",
    "folder": "mxgraph.aws4.resource_groups",
    "person": "mxgraph.aws4.iam",
    "network": "mxgraph.aws4.vpc",
    "globe": "mxgraph.aws4.vpc",
    "default": "mxgraph.aws4.opsworks",
    "box": "mxgraph.aws4.opsworks",
}

_PORT_ANCHORS: dict[str, tuple[str, str]] = {
    "RIGHT": ("1", "0.5"),
    "LEFT": ("0", "0.5"),
    "TOP": ("0.5", "0"),
    "BOTTOM": ("0.5", "1"),
}


def _is_dark_color(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    cleaned = value.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        return False
    try:
        r = int(cleaned[0:2], 16) / 255.0
        g = int(cleaned[2:4], 16) / 255.0
        b = int(cleaned[4:6], 16) / 255.0
    except ValueError:
        return False
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return luminance < 0.35


def _compute_page_size(nodes: list[dict]) -> tuple[int, int]:
    max_x = 0.0
    max_y = 0.0
    for node in nodes:
        pos = (
            _get_position_dict(node, "positionAbsolute")
            or _get_position_dict(node, "position_absolute")
            or _get_position_dict(node, "position")
        )
        w, h = _get_dimensions(node)
        max_x = max(max_x, _to_float_coord(pos.get("x")) + float(w))
        max_y = max(max_y, _to_float_coord(pos.get("y")) + float(h))
    return (
        max(1169, int(round(max_x + 80))),
        max(827, int(round(max_y + 80))),
    )


def _sort_nodes_parents_first(nodes: list[dict]) -> list[dict]:
    """Topologically sort nodes so every ancestor container precedes its children."""
    by_id = {
        str(node.get("id")): node for node in nodes if node.get("id") is not None
    }
    depth_cache: dict[str, int] = {}

    def _depth(node: dict) -> int:
        nid = str(node.get("id", ""))
        if nid in depth_cache:
            return depth_cache[nid]
        visited: set[str] = {nid}
        d = 0
        parent_id = node.get("parentId") or node.get("parentNode")
        while parent_id is not None and str(parent_id) not in visited:
            visited.add(str(parent_id))
            d += 1
            parent_node = by_id.get(str(parent_id))
            if not parent_node:
                break
            parent_id = parent_node.get("parentId") or parent_node.get("parentNode")
        depth_cache[nid] = d
        return d

    indexed = list(enumerate(nodes))
    indexed.sort(
        key=lambda item: (
            0 if item[1].get("type") == "group" else 1,
            _depth(item[1]),
            item[0],
        )
    )
    return [node for _, node in indexed]


def _get_position_dict(node: dict, key: str) -> dict[str, Any]:
    value = node.get(key)
    return value if isinstance(value, dict) else {}


def _to_float_coord(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _get_drawio_node_position(
    node: dict,
    parent_node: dict | None = None,
) -> dict[str, float]:
    """
    Draw.io child cell geometry is relative to the parent cell.

    React Flow state may include both relative `position` and absolute
    `positionAbsolute`; SchemaVIZ's canvas keeps absolute coordinates
    internally, so exported grouped nodes must be normalized here.
    """
    position = _get_position_dict(node, "position")
    if not parent_node:
        return {
            "x": _to_float_coord(position.get("x")),
            "y": _to_float_coord(position.get("y")),
        }

    absolute = _get_position_dict(node, "positionAbsolute") or _get_position_dict(
        node,
        "position_absolute",
    )
    if absolute:
        parent_absolute = (
            _get_position_dict(parent_node, "positionAbsolute")
            or _get_position_dict(
                parent_node,
                "position_absolute",
            )
            or _get_position_dict(parent_node, "position")
        )
        return {
            "x": _to_float_coord(absolute.get("x"))
            - _to_float_coord(parent_absolute.get("x")),
            "y": _to_float_coord(absolute.get("y"))
            - _to_float_coord(parent_absolute.get("y")),
        }

    return {
        "x": _to_float_coord(position.get("x")),
        "y": _to_float_coord(position.get("y")),
    }


def _extract_label(
    node_id: str,
    data: dict,
    lexical_state: dict[str, Any],
) -> str:
    """
    Extract display text for a node.

    Priority:
    1. Lexical editor state (formatted HTML extraction)
    2. data.label or data.modelName
    3. Empty string
    """
    # Try Lexical state first — look for both 'nodeId-main' and 'nodeId' keys
    for key in (f"{node_id}-main", node_id):
        editor_state = lexical_state.get(key)
        if editor_state:
            rich_label = _lexical_to_drawio_html(editor_state, data)
            if rich_label:
                return rich_label
            text = _lexical_to_plain_text(editor_state)
            if text:
                return _to_drawio_label(_resolve_known_placeholders(text, data))

    # Fallback to persisted initial text content in node data.
    initial_text_content = data.get("initialTextContent") or data.get("initial_text_content")
    if initial_text_content:
        rich_label = _lexical_to_drawio_html(initial_text_content, data)
        if rich_label:
            return rich_label
        text = _lexical_to_plain_text(initial_text_content)
        if text:
            return _to_drawio_label(_resolve_known_placeholders(text, data))

    # Fallback to data fields
    if data.get("label"):
        return _to_drawio_label(str(data["label"]))
    if data.get("displayName"):
        return _to_drawio_label(str(data["displayName"]))
    if data.get("modelId"):
        return _to_drawio_label(str(data["modelId"]))
    if data.get("model_id"):
        return _to_drawio_label(str(data["model_id"]))
    if data.get("modelName"):
        return _to_drawio_label(str(data["modelName"]))
    if data.get("model_name"):
        return _to_drawio_label(str(data["model_name"]))
    if data.get("appLabel") and data.get("modelName"):
        return _to_drawio_label(f"{data['appLabel']}.{data['modelName']}")
    if data.get("app_label") and data.get("model_name"):
        return _to_drawio_label(f"{data['app_label']}.{data['model_name']}")

    return ""


def _lexical_to_drawio_html(editor_state: Any, data: dict[str, Any]) -> str:
    """
    Render serialized Lexical content into draw.io HTML labels.
    draw.io expects the HTML to be XML-escaped in the mxCell value attribute.
    """
    parsed = parse_lexical_json(editor_state)
    if parsed is None:
        return ""

    root = parsed.get("root", parsed)
    return _strip_trailing_html_breaks(_render_lexical_html_node(root, data).strip())


def _lexical_to_plain_text(editor_state: Any) -> str:
    """
    Extract plain text from a serialized Lexical editor state.
    Handles the common JSON structure with root -> children -> text nodes.
    """
    parsed = parse_lexical_json(editor_state)
    if parsed is None:
        return ""

    root = parsed.get("root", parsed)
    return _extract_text_recursive(root).strip()


def _render_lexical_html_node(node: Any, data: dict[str, Any]) -> str:
    if not isinstance(node, dict):
        return ""

    node_type = node.get("type")
    if node_type == "text":
        text = _resolve_known_placeholders(str(node.get("text", "")), data)
        if not text:
            return ""
        styles = _normalize_label_styles(_parse_inline_style_string(node.get("style", "")))
        if _has_text_format(node.get("format"), TEXT_FORMAT_BOLD):
            styles["font-weight"] = "bold"
        if _has_text_format(node.get("format"), TEXT_FORMAT_ITALIC):
            styles["font-style"] = "italic"
        if _has_text_format(node.get("format"), TEXT_FORMAT_UNDERLINE):
            styles["text-decoration"] = "underline"
        return _wrap_html_with_styles(escape(text, quote=False), styles)

    if node_type == "linebreak":
        return "<br>"

    if node_type == "data-reference":
        field = (
            node.get("fieldName")
            or node.get("field_name")
            or node.get("path")
            or node.get("text")
            or ""
        )
        if not field:
            return ""
        text = _resolve_placeholder_value(str(field), data)
        styles = _normalize_label_styles(node.get("styles", {}))
        return _wrap_html_with_styles(escape(text, quote=False), styles)

    child_html = "".join(
        _render_lexical_html_node(child, data) for child in node.get("children", [])
    )
    if node_type in {"paragraph", "heading"}:
        if not child_html:
            return ""
        alignment = _normalize_text_alignment(node.get("format"))
        if alignment:
            return f'<div style="text-align:{alignment};">{child_html}</div>'
        return f"{child_html}<br>"

    return child_html


def _to_drawio_label(text: str) -> str:
    """
    draw.io labels are rendered with html=1 in styles; convert line breaks
    to <br> while keeping the rest as plain text.
    """
    return escape(text, quote=False).replace("\n", "<br>")




def _strip_trailing_html_breaks(value: str) -> str:
    return re.sub(r"(?:<br\s*/?>)+$", "", value)




def _wrap_html_with_styles(text: str, styles: dict[str, str]) -> str:
    if not text:
        return ""
    if not styles:
        return text
    return f'<span style="{_serialize_inline_label_styles(styles)}">{text}</span>'


def _css_color_to_hex(value: Any) -> str | None:
    """
    Best-effort conversion of CSS color values to hex.
    Returns None if it can't be converted.
    """
    if not isinstance(value, str):
        return None
    value = value.strip()

    # Already hex
    if value.startswith("#") and len(value) in (4, 7, 9):
        return value

    # Named colors (subset for common ones)
    named = {
        "red": "#FF0000",
        "blue": "#0000FF",
        "green": "#008000",
        "white": "#FFFFFF",
        "black": "#000000",
        "yellow": "#FFFF00",
        "orange": "#FFA500",
        "purple": "#800080",
        "gray": "#808080",
        "grey": "#808080",
        "transparent": "none",
    }
    if value.lower() in named:
        return named[value.lower()]

    return None


def _extract_group_label(
    node_id: str,
    data: dict,
    lexical_state: dict[str, Any],
    *,
    is_dark: bool,
) -> str:
    """Format native architectural group headers cleanly for draw.io."""
    group_title = data.get("groupTitle") or data.get("group_title")
    group_category = data.get("groupCategory") or data.get("group_category")
    if isinstance(group_title, str) and group_title.strip():
        clean_title = escape(group_title.strip(), quote=False)
        if (
            isinstance(group_category, str)
            and group_category.strip()
            and group_category.strip().lower() != group_title.strip().lower()
        ):
            muted = "#9a9a9a" if is_dark else "#575757"
            clean_cat = escape(group_category.strip(), quote=False)
            return (
                f'<b>{clean_title}</b> '
                f'<font color="{muted}" style="font-weight:normal;font-size:10px;">'
                f"{clean_cat}</font>"
            )
        return f"<b>{clean_title}</b>"
    return _extract_label(node_id, data, lexical_state)


def _extract_structured_leaf_label(
    node_id: str,
    data: dict,
    lexical_state: dict[str, Any],
    *,
    presentation: str,
    is_dark: bool,
) -> str:
    """Format multi-line emblem / subnet labels with bold title + muted metadata."""
    raw_label = data.get("label")
    if isinstance(raw_label, str) and raw_label.strip():
        lines = [line.strip() for line in raw_label.splitlines() if line.strip()]
        if lines:
            muted = "#9a9a9a" if is_dark else "#575757"
            sub_size = "9px" if presentation == "subnet-bar" else "10px"
            title_html = f"<b>{escape(lines[0], quote=False)}</b>"
            if len(lines) == 1:
                return title_html
            rest = "<br>".join(escape(line, quote=False) for line in lines[1:])
            return (
                f"{title_html}<br>"
                f'<font color="{muted}" style="font-size:{sub_size};">{rest}</font>'
            )
    return _extract_label(node_id, data, lexical_state)


def _build_node_style(data: dict, style_obj: dict, *, is_dark: bool = False) -> str:
    """Build draw.io style string for a regular node."""
    shape_key = str(data.get("shape", "default") or "default").lower()
    presentation = data.get("presentation")
    default_font = "#f0f0f0" if is_dark else "#171717"

    # Official SAP BTP / AWS Reference Architecture 44x44 emblem + bottom caption
    if presentation == "icon-first":
        emblem_fill = _DRAWIO_EMBLEM_COLORS.get(
            shape_key, _DRAWIO_EMBLEM_COLORS["default"]
        )
        res_icon = _DRAWIO_AWS4_RES_ICONS.get(
            shape_key, _DRAWIO_AWS4_RES_ICONS["default"]
        )
        return (
            "sketch=0;outlineConnect=0;gradientColor=none;dashed=0;"
            f"fillColor={emblem_fill};strokeColor=#ffffff;"
            "verticalLabelPosition=bottom;verticalAlign=top;align=center;"
            "labelBackgroundColor=none;spacingTop=4;whiteSpace=wrap;html=1;"
            f"fontSize=11;fontColor={default_font};aspect=fixed;pointerEvents=1;"
            f"shape=mxgraph.aws4.resourceIcon;resIcon={res_icon};"
        )

    # AWS / SAP BTP-style Subnet strip
    if presentation == "subnet-bar":
        subnet_fill = "#1a1e1e" if is_dark else "#ffffff"
        subnet_border = "#2f5c57" if is_dark else "#0f766e"
        return (
            "rounded=0;whiteSpace=wrap;html=1;align=left;verticalAlign=middle;"
            "spacingLeft=10;spacingRight=8;fontSize=10;strokeWidth=1;"
            f"fillColor={subnet_fill};strokeColor={subnet_border};fontColor={default_font};"
        )

    # Extract colors from React style object
    fill_color = _css_color_to_hex(style_obj.get("backgroundColor"))
    stroke_color = _css_color_to_hex(style_obj.get("borderColor"))
    font_color = _css_color_to_hex(style_obj.get("color")) or (
        default_font if is_dark else None
    )

    # Also check data-level colors (from shape system)
    if not fill_color and data.get("color"):
        fill_color = _css_color_to_hex(data["color"])
    if not stroke_color and data.get("borderColor"):
        stroke_color = _css_color_to_hex(data["borderColor"])

    # Opacity from style
    opacity = None
    if "opacity" in style_obj:
        try:
            opacity = int(float(style_obj["opacity"]) * 100)
        except (ValueError, TypeError):
            pass

    return get_drawio_style(
        shape_key,
        fill_color=fill_color,
        stroke_color=stroke_color,
        font_color=font_color,
        opacity=opacity,
    )


def _build_group_style(data: dict, style_obj: dict, *, is_dark: bool = False) -> str:
    """Build draw.io style for a group/container node."""
    group_variant = data.get("groupVariant") or data.get("group_variant")
    default_font = "#f0f0f0" if is_dark else "#171717"

    # Native draw.io AWS4 group containers with solid colored corner badges
    if group_variant in {"tenant", "network", "package", "zone"}:
        common = (
            "points=[[0,0],[0.25,0],[0.5,0],[0.75,0],[1,0],[1,0.25],[1,0.5],"
            "[1,0.75],[1,1],[0.75,1],[0.5,1],[0.25,1],[0,1],[0,0.75],[0,0.5],[0,0.25]];"
            "outlineConnect=0;gradientColor=none;html=1;whiteSpace=wrap;"
            "container=1;pointerEvents=0;collapsible=0;recursiveResize=0;"
            "verticalAlign=top;align=left;spacingLeft=32;spacingTop=4;"
            "shape=mxgraph.aws4.group;"
        )
        if group_variant == "tenant":
            fill = "#161616" if is_dark else "#fafafa"
            return (
                common
                + f"grIcon=mxgraph.aws4.group_aws_cloud_alt;fontSize=12;fontStyle=1;"
                f"strokeColor=#e20074;fillColor={fill};fontColor={default_font};"
            )
        if group_variant == "network":
            fill = "#132120" if is_dark else "#f2fbfa"
            stroke = "#2a8f85" if is_dark else "#0f766e"
            text_col = "#5eead4" if is_dark else "#0f766e"
            return (
                common
                + f"grIcon=mxgraph.aws4.group_vpc2;fontSize=11;fontStyle=1;"
                f"strokeColor={stroke};fillColor={fill};fontColor={text_col};"
                "dashed=1;dashPattern=5 3;"
            )
        if group_variant == "package":
            fill = "#18191d" if is_dark else "#ffffff"
            stroke = "#4c5c96" if is_dark else "#3b5bdb"
            return (
                common
                + f"grIcon=mxgraph.aws4.group_ec2_instance_contents;fontSize=11;fontStyle=1;"
                f"strokeColor={stroke};fillColor={fill};fontColor={default_font};"
            )
        fill = "#19191c" if is_dark else "#ffffff"
        return (
            common
            + f"grIcon=mxgraph.aws4.group_generic;fontSize=11;fontStyle=1;"
            f"strokeColor=#475569;fillColor={fill};fontColor={default_font};"
        )

    # Legacy / generic container: visible crisp rectangle with top-left title
    base = (
        "rounded=0;whiteSpace=wrap;html=1;container=1;collapsible=0;"
        "recursiveResize=0;verticalAlign=top;align=left;spacingLeft=10;spacingTop=6;"
        f"fontStyle=1;fontColor={default_font};"
    )

    fill_color = _css_color_to_hex(style_obj.get("backgroundColor"))
    stroke_color = _css_color_to_hex(style_obj.get("borderColor"))

    if fill_color:
        base += f"fillColor={fill_color};"
    else:
        base += "fillColor=none;"

    if stroke_color:
        base += f"strokeColor={stroke_color};"
    else:
        base += "strokeColor=#666666;dashed=1;"

    return base


def _parse_handle_side(handle: Any) -> str | None:
    if not isinstance(handle, str) or ":port:" not in handle:
        return None
    side = handle.rsplit(":port:", 1)[-1].strip().upper()
    return side if side in _PORT_ANCHORS else None


def _build_edge_style(edge: dict) -> str:
    """Build draw.io style for an edge/connector."""
    edge_type = edge.get("type", "")
    style_obj = edge.get("style", {})
    animated = edge.get("animated", False)

    # Base edge style — crisp orthogonal routing with classic solid arrowhead
    parts = [
        "edgeStyle=orthogonalEdgeStyle",
        "rounded=1",
        "arcSize=4",
        "orthogonalLoop=1",
        "jettySize=auto",
        "html=1",
        "endArrow=block",
        "endFill=1",
        "endSize=6",
    ]

    # Explicit port anchors from sourceHandle / targetHandle so draw.io keeps
    # orthogonal connectors locked to the intended side even after edits.
    source_side = _parse_handle_side(
        edge.get("sourceHandle") or edge.get("source_handle")
    )
    if source_side:
        ex, ey = _PORT_ANCHORS[source_side]
        parts.extend([f"exitX={ex}", f"exitY={ey}", "exitDx=0", "exitDy=0"])

    target_side = _parse_handle_side(
        edge.get("targetHandle") or edge.get("target_handle")
    )
    if target_side:
        tx, ty = _PORT_ANCHORS[target_side]
        parts.extend([f"entryX={tx}", f"entryY={ty}", "entryDx=0", "entryDy=0"])

    # Stroke color
    stroke = _css_color_to_hex(style_obj.get("stroke"))
    if stroke:
        parts.append(f"strokeColor={stroke}")

    # Stroke width
    stroke_width = style_obj.get("strokeWidth")
    if stroke_width:
        parts.append(f"strokeWidth={stroke_width}")

    # Animated → dashed in draw.io
    if animated:
        parts.append("dashed=1")
        parts.append("dashPattern=8 8")

    # Smooth step edges → curved in draw.io
    if edge_type == "smoothstep":
        parts.append("curved=1")

    return ";".join(parts) + ";"


def _get_elk_sections(edge: dict) -> list[dict[str, Any]]:
    data = edge.get("data", {}) or {}
    sections = data.get("elkSections") or data.get("elk_sections") or []
    return sections if isinstance(sections, list) else []


def _format_drawio_coord(value: Any) -> str:
    try:
        number = round(float(value), 2)
    except (TypeError, ValueError):
        number = 0
    if float(number).is_integer():
        return str(int(number))
    return str(number)


def _append_edge_geometry_points(geo: Element, edge: dict) -> None:
    """Preserve React Flow/ELK edge routing in draw.io geometry when available."""
    sections = _get_elk_sections(edge)
    if not sections:
        return

    section = sections[0]
    if not isinstance(section, dict):
        return

    start = section.get("startPoint") or section.get("start_point")
    end = section.get("endPoint") or section.get("end_point")
    bend_points = section.get("bendPoints") or section.get("bend_points") or []

    if isinstance(start, dict):
        source_point = SubElement(geo, "mxPoint")
        source_point.set("x", _format_drawio_coord(start.get("x")))
        source_point.set("y", _format_drawio_coord(start.get("y")))
        source_point.set("as", "sourcePoint")

    if isinstance(end, dict):
        target_point = SubElement(geo, "mxPoint")
        target_point.set("x", _format_drawio_coord(end.get("x")))
        target_point.set("y", _format_drawio_coord(end.get("y")))
        target_point.set("as", "targetPoint")

    if not isinstance(bend_points, list) or not bend_points:
        return

    points = SubElement(geo, "Array")
    points.set("as", "points")
    for point in bend_points:
        if not isinstance(point, dict):
            continue
        mx_point = SubElement(points, "mxPoint")
        mx_point.set("x", _format_drawio_coord(point.get("x")))
        mx_point.set("y", _format_drawio_coord(point.get("y")))


def _get_dimensions(node: dict) -> tuple[float, float]:
    """
    Extract node dimensions from various possible sources.
    Priority: explicit width/height > measured > style > defaults.
    """
    # Direct properties
    width = node.get("width")
    height = node.get("height")
    if width and height:
        return (width, height)

    # Measured dimensions
    measured = node.get("measured", {})
    if measured:
        w = measured.get("width")
        h = measured.get("height")
        if w and h:
            return (w, h)

    # Style dimensions
    style = node.get("style", {})
    w = style.get("width")
    h = style.get("height")
    if w and h:
        if isinstance(w, str):
            w = int(w.replace("px", ""))
        if isinstance(h, str):
            h = int(h.replace("px", ""))
        return (w, h)

    # Shape defaults
    from .shape_registry import get_shape

    shape_key = node.get("data", {}).get("shape", "default")
    shape = get_shape(shape_key)
    return (shape.default_width, shape.default_height)
