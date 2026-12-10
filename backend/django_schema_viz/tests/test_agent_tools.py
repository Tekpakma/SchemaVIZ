"""Tests for django_schema_viz.agent_tools."""

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from django_schema_viz.agent_tools import (
    _card_style_draft,
    _guess_shape,
    _is_informative_sample_value,
    _semantic_color,
    abuild_verified_diagram_link,
    acreate_custom_diagram,
    afind_records,
    ainspect_model_details,
    ainspect_model_relations,
    alist_accessible_models,
    alist_published_templates,
    aupdate_custom_diagram,
    build_verified_diagram_link,
    create_custom_diagram,
    find_records,
    infer_model_visuals,
    inspect_model_details,
    inspect_model_relations,
    list_accessible_models,
    list_published_templates,
    update_custom_diagram,
)
from django_schema_viz.models import GenerationTemplate, GenerationTemplateVersion
from django_schema_viz.pydantic_ai_tools import (
    DiagramStepInput,
    ModelStyleInput,
    SCHEMA_VIZ_AGENT_INSTRUCTIONS,
    register_schema_viz_tools,
)
from django_schema_viz.tests.qlab_registry_helpers import seed_qlab_registry
from django_schema_viz.tests.record_scope_helpers import hide_for, reset_record_scope
from infrastructure.models import (
    BusinessGroup,
    CloudProvider,
    Environment,
    Network,
    Region,
    Server,
    ServerTemplate,
    Subnet,
)

User = get_user_model()
SCOPE_PATH = "django_schema_viz.tests.record_scope_helpers.scope_queryset_for_tests"


@override_settings(SCHEMA_VIZ={"RECORD_SCOPE": SCOPE_PATH})
class AgentToolsTest(TestCase):
    def setUp(self):
        reset_record_scope()
        self.addCleanup(reset_record_scope)
        seed_qlab_registry(
            [
                "infrastructure.CloudProvider",
                "infrastructure.Region",
                "infrastructure.BusinessGroup",
                "infrastructure.Environment",
                "infrastructure.Network",
                "infrastructure.Subnet",
                "infrastructure.ServerTemplate",
                "infrastructure.Server",
                "infrastructure.LoadBalancer",
            ]
        )
        self.user = User.objects.create_user(username="agent-user", password="x")
        self.other_user = User.objects.create_user(username="other-user", password="x")
        self.visible = CloudProvider.objects.create(
            name="Visible Cloud", slug="visible-cloud"
        )
        self.region = Region.objects.create(
            name="eu-central-1",
            code="eu-central-1",
            location="Frankfurt",
            provider=self.visible,
        )
        self.hidden = CloudProvider.objects.create(
            name="Hidden Cloud", slug="hidden-cloud"
        )
        hide_for(self.user.username, "infrastructure.CloudProvider", [self.hidden.pk])

        self.bg = BusinessGroup.objects.create(name="SAP Core", cost_center="CC-100")
        self.env_prod = Environment.objects.create(
            name="Prod", env_type="prod", business_group=self.bg
        )
        self.env_dev = Environment.objects.create(
            name="Dev", env_type="dev", business_group=self.bg
        )
        self.network = Network.objects.create(
            name="prod-vpc",
            cidr_block="10.0.0.0/16",
            region=self.region,
            environment=self.env_prod,
            business_group=self.bg,
        )
        self.subnet = Subnet.objects.create(
            name="app-sub",
            cidr_block="10.0.1.0/24",
            subnet_type="private",
            network=self.network,
        )
        self.server_template = ServerTemplate.objects.create(
            name="RHEL 9 Base",
            os_family="Linux",
            os_version="9.4",
            provider=self.visible,
            image_id="ami-1234",
        )
        self.srv1 = Server.objects.create(
            hostname="app-01",
            ip_address="10.0.1.10",
            instance_type="e2-standard-4",
            status="running",
            subnet=self.subnet,
            template=self.server_template,
            environment=self.env_prod,
            business_group=self.bg,
        )
        self.srv2 = Server.objects.create(
            hostname="app-02",
            ip_address="10.0.1.11",
            instance_type="e2-standard-4",
            status="stopped",
            subnet=self.subnet,
            template=self.server_template,
            environment=self.env_dev,
            business_group=self.bg,
        )

        self.tpl = GenerationTemplate.objects.create(
            name="Cloud Overview",
            description="Shows cloud topology",
            root_model="infrastructure.CloudProvider",
            export_name="cloud-overview",
            is_global=True,
            is_featured=True,
            feature_rank=1,
            published_at=timezone.now(),
        )
        version = GenerationTemplateVersion.objects.create(
            template=self.tpl,
            version_number=1,
            root_model="infrastructure.CloudProvider",
            definition={"rootStepId": "root", "stepsById": {}},
        )
        self.tpl.draft_version = version
        self.tpl.published_version = version
        self.tpl.save(update_fields=["draft_version", "published_version"])

        GenerationTemplate.objects.create(
            name="Draft Only",
            root_model="infrastructure.CloudProvider",
            export_name="draft-only",
            is_global=True,
        )

    def test_semantic_color_and_shape_ignore_app_label_substrings(self):
        # "configdb" contains "db", but flavor must resolve to slate (#64748B), not database blue (#3B82F6).
        self.assertEqual(_semantic_color("configdb.flavor"), "#64748B")
        self.assertEqual(_semantic_color("configdb.database_type"), "#3B82F6")
        self.assertEqual(_semantic_color("infrastructure.ServerTemplate"), "#64748B")
        self.assertEqual(_semantic_color("configdb.Server"), "#F59E0B")
        self.assertEqual(_semantic_color("configdb.load_balancer"), "#EC4899")

        self.assertEqual(_guess_shape("configdb.flavor"), "pill")
        self.assertEqual(_guess_shape("configdb.service"), "hexagon")
        self.assertEqual(_guess_shape("configdb.Server"), "server")
        self.assertEqual(_guess_shape("configdb.application"), "folder")
        self.assertEqual(_guess_shape("configdb.Stack"), "stack")
        self.assertEqual(_guess_shape("configdb.database_type"), "cylinder")
        self.assertEqual(_guess_shape("infrastructure.LoadBalancer"), "diamond")
        self.assertEqual(_guess_shape("infrastructure.Network"), "network")
        self.assertEqual(_guess_shape("infrastructure.SecurityGroup"), "shield")
        self.assertEqual(_guess_shape("infrastructure.ServerTemplate"), "document")
        self.assertEqual(_guess_shape("infrastructure.Region"), "cloud")

    def test_infer_model_visuals_supports_field_signatures_breakout_and_settings_hints(
        self,
    ):
        # Field-signature inference works even for an arbitrary model name.
        by_fields = infer_model_visuals("custom.MysteryRange", Network)
        self.assertEqual(by_fields["shape"], "network")
        self.assertIn("fields:", by_fields["reason"])

        # Breakout role upgrades generic lookup models to pill.
        by_role = infer_model_visuals("custom.MysteryItem", is_breakout=True)
        self.assertEqual(by_role["shape"], "pill")

        # Project settings MODEL_STYLE_HINTS override inferred defaults.
        with override_settings(
            SCHEMA_VIZ={
                "RECORD_SCOPE": SCOPE_PATH,
                "MODEL_STYLE_HINTS": {
                    "configdb.Server": {"shape": "chamfer", "color": "#ABCDEF"}
                },
            }
        ):
            hinted = infer_model_visuals("configdb.Server")
            self.assertEqual(hinted["shape"], "chamfer")
            self.assertEqual(hinted["color"], "#ABCDEF")
            self.assertEqual(hinted["reason"], "settings: MODEL_STYLE_HINTS")

    def test_leaf_step_with_group_mode_group_is_downgraded_to_card_and_promotes_parent(
        self,
    ):
        result = create_custom_diagram(
            self.user,
            title="Networks and Subnets",
            root_model="infrastructure.BusinessGroup",
            record_id=str(self.bg.pk),
            steps=[
                {
                    "from_model": "infrastructure.BusinessGroup",
                    "relationship": "networks",
                    "group_mode": "edge",
                },
                {
                    "from_model": "infrastructure.Network",
                    "relationship": "subnets",
                    "group_mode": "group",  # Leaf mis-tagged as group by LLM
                },
            ],
            base_url="https://draw.example.test",
        )
        self.assertNotIn("error", result)
        tpl = GenerationTemplate.objects.get(pk=result["template_id"])
        steps_by_id = tpl.published_version.definition["stepsById"]
        # Subnet is downgraded from empty group to a network-shaped card, and Network is promoted to group!
        self.assertEqual(steps_by_id["infrastructure.Subnet"]["groupMode"], "none")
        self.assertEqual(steps_by_id["infrastructure.Network"]["groupMode"], "group")
        subnet_draft = tpl.layout_settings["styleDrafts"]["infrastructure.Subnet"]
        self.assertIsNotNone(subnet_draft["textContent"])
        self.assertEqual(subnet_draft["typeSpecificData"]["shapeKey"], "network")
        self.assertEqual(subnet_draft["typeSpecificData"]["presentation"], "subnet-bar")
        net_draft = tpl.layout_settings["styleDrafts"]["infrastructure.Network"]
        self.assertEqual(net_draft["typeSpecificData"]["groupVariant"], "network")
        bg_draft = tpl.layout_settings["styleDrafts"]["infrastructure.BusinessGroup"]
        self.assertEqual(bg_draft["typeSpecificData"]["groupVariant"], "tenant")

    def test_trivial_version_skipped_and_unit_hints_formatted(self):
        self.assertFalse(_is_informative_sample_value("version", "1"))
        self.assertFalse(_is_informative_sample_value("version", "0"))
        self.assertTrue(_is_informative_sample_value("version", "15.4"))
        self.assertFalse(_is_informative_sample_value("deprecated", False))

        draft = _card_style_draft(
            label="Flavor",
            color="#64748B",
            title_field="name",
            subtitle_fields=["cpu", "ram"],
        )
        # Icon-first cards omit the noisy eyebrow and keep 2 crisp lines: title + subtitle.
        self.assertEqual(draft["typeSpecificData"]["presentation"], "icon-first")
        sub_para = draft["textContent"]["root"]["children"][1]["children"]
        texts = [node.get("text") for node in sub_para if node["type"] == "text"]
        self.assertIn(" vCPU", texts)
        self.assertIn(" MB RAM", texts)

        # When numeric RAM >= 1024 MB is detected, card references computed $ram (e.g. "16 GB").
        gb_draft = _card_style_draft(
            label="Flavor",
            color="#64748B",
            title_field="name",
            subtitle_fields=["cpu", "ram"],
            use_computed_ram=True,
        )
        gb_sub = gb_draft["textContent"]["root"]["children"][1]["children"]
        paths = [node.get("path") for node in gb_sub if node["type"] == "data-reference"]
        self.assertIn("$ram", paths)

    def test_list_accessible_models_filters_by_query(self):
        all_models = list_accessible_models(self.user)
        self.assertGreaterEqual(all_models["count"], 5)

        filtered = list_accessible_models(self.user, query="server")
        ids = [m["model_id"] for m in filtered["models"]]
        self.assertIn("infrastructure.Server", ids)
        self.assertIn("infrastructure.ServerTemplate", ids)
        self.assertNotIn("infrastructure.Region", ids)

    def test_inspect_model_details_returns_fields_choices_samples_and_relations(self):
        details = inspect_model_details(self.user, "infrastructure.Server")
        self.assertEqual(details["model"], "infrastructure.Server")
        fields_by_name = {f["name"]: f for f in details["fields"]}
        self.assertIn("status", fields_by_name)
        self.assertIn("running", fields_by_name["status"]["choices"])
        self.assertIn("app-01", fields_by_name["hostname"]["sample_values"])

        rels_by_name = {r["relationship"]: r for r in details["relations"]}
        self.assertEqual(rels_by_name["template"]["suggested_group_mode"], "breakout")

    def test_list_published_templates_returns_only_published_entries(self):
        result = list_published_templates(
            self.user, root_model="infrastructure.CloudProvider"
        )
        self.assertEqual([t["share_slug"] for t in result], ["cloud-overview"])

    def test_find_records_respects_record_scope_and_search(self):
        res = find_records(self.user, "infrastructure.CloudProvider", query="Cloud")
        self.assertEqual([r["name"] for r in res["results"]], ["Visible Cloud"])

        hidden_res = find_records(
            self.user, "infrastructure.CloudProvider", query="Hidden"
        )
        self.assertEqual(hidden_res["results"], [])

    def test_inspect_model_relations_lists_accessible_targets(self):
        res = inspect_model_relations(self.user, "infrastructure.CloudProvider")
        targets = {r["target_model"] for r in res["relations"]}
        self.assertIn("infrastructure.Region", targets)

    def test_build_verified_diagram_link_enforces_record_scope(self):
        ok = build_verified_diagram_link(
            self.user,
            template_slug="cloud-overview",
            record_id=str(self.visible.pk),
            base_url="https://draw.example.test/",
        )
        self.assertEqual(
            ok["diagram_url"],
            f"https://draw.example.test/generate/cloud-overview/{self.visible.pk}",
        )

        denied = build_verified_diagram_link(
            self.user,
            template_slug="cloud-overview",
            record_id=str(self.hidden.pk),
            base_url="https://draw.example.test",
        )
        self.assertIn("error", denied)
        self.assertNotIn("diagram_url", denied)

    def test_create_custom_diagram_builds_named_layers_shapes_and_breakout(self):
        result = create_custom_diagram(
            self.user,
            title="SAP Core Compute",
            root_model="infrastructure.BusinessGroup",
            record_id=str(self.bg.pk),
            steps=[
                {
                    "from_model": "infrastructure.BusinessGroup",
                    "relationship": "environments",
                    "layer_label": "Environments",
                },
                {
                    "from_model": "infrastructure.Environment",
                    "relationship": "servers",
                },
                {
                    "from_model": "infrastructure.Server",
                    "relationship": "template",
                    "layer_label": "Templates",
                },
                {
                    "from_model": "infrastructure.Environment",
                    "relationship": "load_balancers",
                },
            ],
            styles={
                "infrastructure.Server": {
                    "shape": "hexagon",
                    "color": "#112233",
                    "subtitle_fields": ["status", "instance_type"],
                }
            },
            layout_direction="TB",
            edge_labels="all",
            layer_labels={"infrastructure.BusinessGroup": "SAP Core Landscape"},
            base_url="https://draw.example.test",
        )

        self.assertNotIn("error", result)
        self.assertEqual(result["layout_direction"], "TB")
        self.assertEqual(result["edge_labels"], "all")
        self.assertIn("/generate/", result["diagram_url"])
        self.assertIn("/builder?templateId=", result["builder_url"])

        tpl = GenerationTemplate.objects.get(pk=result["template_id"])
        self.assertEqual(tpl.owner_id, self.user.pk)
        self.assertFalse(tpl.is_global)
        self.assertIsNotNone(tpl.published_version)

        # Layer labels are persisted in layout_settings["layers"] with real names (never L1).
        layers_by_id = {
            entry["id"]: entry["label"] for entry in tpl.layout_settings["layers"]
        }
        self.assertEqual(
            layers_by_id["layer-infrastructure.BusinessGroup"], "SAP Core Landscape"
        )
        self.assertEqual(
            layers_by_id["layer-infrastructure.Environment"], "Environments"
        )
        self.assertEqual(
            layers_by_id["layer-infrastructure.ServerTemplate"], "Templates"
        )

        # Shared ServerTemplate lookup automatically breaks out (1 unified node instead of 2).
        steps_by_id = tpl.published_version.definition["stepsById"]
        self.assertEqual(
            steps_by_id["infrastructure.ServerTemplate"]["groupMode"], "breakout"
        )
        self.assertEqual(result["counts_by_model"]["infrastructure.servertemplate"], 1)

        # Custom style override applied to Server; auto shape applied to ServerTemplate.
        drafts = tpl.layout_settings["styleDrafts"]
        self.assertEqual(
            drafts["infrastructure.Server"]["typeSpecificData"]["shapeKey"], "hexagon"
        )
        self.assertEqual(
            drafts["infrastructure.Server"]["typeSpecificData"]["borderColor"],
            "#112233",
        )
        self.assertEqual(
            drafts["infrastructure.ServerTemplate"]["typeSpecificData"]["shapeKey"],
            "document",
        )

        # Empty LoadBalancer branch produces a diagnostic warning.
        self.assertTrue(
            any("LoadBalancer" in w and "0 records" in w for w in result["warnings"])
        )

        # Unauthorized record is rejected.
        denied = create_custom_diagram(
            self.user,
            title="Hidden Cloud Regions",
            root_model="infrastructure.CloudProvider",
            record_id=str(self.hidden.pk),
            steps=[],
            base_url="https://draw.example.test",
        )
        self.assertIn("error", denied)

    def test_create_custom_diagram_supports_step_filters_and_explicit_edge_mode(self):
        result = create_custom_diagram(
            self.user,
            title="Running Servers Only",
            root_model="infrastructure.BusinessGroup",
            record_id=str(self.bg.pk),
            steps=[
                {
                    "from_model": "infrastructure.BusinessGroup",
                    "relationship": "environments",
                    "group_mode": "edge",
                },
                {
                    "from_model": "infrastructure.Environment",
                    "relationship": "servers",
                    "filter": {
                        "andOperation": [
                            {"field": "status", "op": "is", "value": "running"}
                        ]
                    },
                },
            ],
            base_url="https://draw.example.test",
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["counts_by_model"].get("infrastructure.server"), 1)
        tpl = GenerationTemplate.objects.get(pk=result["template_id"])
        self.assertEqual(
            tpl.published_version.definition["stepsById"]["infrastructure.Environment"][
                "groupMode"
            ],
            "none",
        )

    def test_update_custom_diagram_publishes_new_version_and_preserves_slug(self):
        created = create_custom_diagram(
            self.user,
            title="Cloud Regions",
            root_model="infrastructure.CloudProvider",
            record_id=str(self.visible.pk),
            steps=[
                {
                    "from_model": "infrastructure.CloudProvider",
                    "relationship": "regions",
                }
            ],
            styles={"infrastructure.Region": {"color": "#123456"}},
            base_url="https://draw.example.test",
        )
        updated = update_custom_diagram(
            self.user,
            template_id=created["template_id"],
            layout_direction="TB",
            layer_labels={"infrastructure.CloudProvider": "Cloud Topology"},
            base_url="https://draw.example.test",
        )
        self.assertNotIn("error", updated)
        self.assertEqual(updated["version_number"], 2)
        self.assertEqual(updated["template_slug"], created["template_slug"])
        self.assertEqual(updated["diagram_url"], created["diagram_url"])
        self.assertEqual(updated["layout_direction"], "TB")

        tpl = GenerationTemplate.objects.get(pk=created["template_id"])
        # Prior custom style for Region was preserved when not overridden.
        self.assertEqual(
            tpl.layout_settings["styleDrafts"]["infrastructure.Region"][
                "typeSpecificData"
            ]["borderColor"],
            "#123456",
        )
        layers_by_id = {
            entry["id"]: entry["label"] for entry in tpl.layout_settings["layers"]
        }
        self.assertEqual(
            layers_by_id["layer-infrastructure.CloudProvider"], "Cloud Topology"
        )

        # Another user cannot update someone else's personal diagram.
        denied = update_custom_diagram(
            self.other_user,
            template_id=created["template_id"],
            layout_direction="LR",
            base_url="https://draw.example.test",
        )
        self.assertIn("error", denied)

    def test_async_wrappers_match_sync_helpers(self):
        models_res = async_to_sync(alist_accessible_models)(self.user, query="Cloud")
        self.assertEqual(models_res["models"][0]["model_id"], "infrastructure.CloudProvider")

        templates = async_to_sync(alist_published_templates)(
            self.user, root_model="infrastructure.CloudProvider"
        )
        self.assertEqual([t["share_slug"] for t in templates], ["cloud-overview"])

        records = async_to_sync(afind_records)(
            self.user, "infrastructure.CloudProvider", query="Visible"
        )
        self.assertEqual([r["name"] for r in records["results"]], ["Visible Cloud"])

        rels = async_to_sync(ainspect_model_relations)(
            self.user, "infrastructure.CloudProvider"
        )
        self.assertTrue(rels["relations"])

        details = async_to_sync(ainspect_model_details)(
            self.user, "infrastructure.CloudProvider"
        )
        self.assertTrue(details["fields"])
        self.assertTrue(details["relations"])

        link = async_to_sync(abuild_verified_diagram_link)(
            self.user,
            template_slug="cloud-overview",
            record_id=str(self.visible.pk),
            base_url="https://draw.example.test",
        )
        self.assertIn("/generate/cloud-overview/", link["diagram_url"])

        created = async_to_sync(acreate_custom_diagram)(
            self.user,
            title="Async Cloud",
            root_model="infrastructure.CloudProvider",
            record_id=str(self.visible.pk),
            steps=[],
            base_url="https://draw.example.test",
        )
        self.assertIn("/generate/", created["diagram_url"])

        updated = async_to_sync(aupdate_custom_diagram)(
            self.user,
            template_id=created["template_id"],
            layout_direction="TB",
            base_url="https://draw.example.test",
        )
        self.assertEqual(updated["version_number"], 2)

    def test_register_schema_viz_tools_wires_full_toolset_and_models(self):
        registered: dict[str, object] = {}

        class FakeAgent:
            def tool(self, fn):
                registered[fn.__name__] = fn
                return fn

        status_messages: list[str] = []

        class FakeDeps:
            def __init__(self, user):
                self.user = user
                self.base_url = "https://draw.example.test"

            async def report(self, msg: str):
                status_messages.append(msg)

        class FakeCtx:
            def __init__(self, deps):
                self.deps = deps

        register_schema_viz_tools(
            FakeAgent(),
            get_user=lambda d: d.user,
            get_base_url=lambda d: d.base_url,
            report_status=lambda d, msg: d.report(msg),
            default_app_label="infrastructure",
        )

        self.assertEqual(
            set(registered.keys()),
            {
                "list_diagram_models",
                "list_diagram_templates",
                "find_diagram_records",
                "inspect_model_details",
                "get_diagram_link",
                "create_custom_diagram",
                "update_custom_diagram",
            },
        )
        self.assertIn("update_custom_diagram", SCHEMA_VIZ_AGENT_INSTRUCTIONS)

        ctx = FakeCtx(FakeDeps(self.user))
        models_out = async_to_sync(registered["list_diagram_models"])(ctx, query="Cloud")
        self.assertEqual(models_out["models"][0]["model_id"], "infrastructure.CloudProvider")

        created = async_to_sync(registered["create_custom_diagram"])(
            ctx,
            title="Toolset Diagram",
            root_model="CloudProvider",
            record_id=str(self.visible.pk),
            steps=[
                DiagramStepInput(
                    from_model="CloudProvider",
                    relationship="regions",
                    layer_label="Regions",
                )
            ],
            styles={"Region": ModelStyleInput(shape="cloud", color="#06B6D4")},
        )
        self.assertNotIn("error", created)
        self.assertIn("/generate/", created["diagram_url"])

        updated = async_to_sync(registered["update_custom_diagram"])(
            ctx,
            template_id=created["template_id"],
            layout_direction="TB",
        )
        self.assertEqual(updated["version_number"], 2)
        self.assertGreaterEqual(len(status_messages), 3)
