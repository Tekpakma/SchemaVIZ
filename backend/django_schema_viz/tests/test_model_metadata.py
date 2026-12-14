from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from django_schema_viz import schema_viz_model
from django_schema_viz.agent_tools import list_accessible_models
from django_schema_viz.models import ModelDisplayMetadata
from django_schema_viz.tests.qlab_registry_helpers import seed_qlab_registry
from django_schema_viz.utils.model_metadata import resolve_model_metadata
from infrastructure.models import BusinessGroup, Network, Server

User = get_user_model()


class ModelDisplayMetadataTests(APITestCase):
    def setUp(self):
        seed_qlab_registry()
        self.admin = User.objects.create_user(
            username="meta-admin",
            email="meta-admin@example.com",
            is_staff=True,
            is_superuser=True,
        )
        self.member = User.objects.create_user(
            username="meta-member",
            email="meta-member@example.com",
        )

    def tearDown(self):
        # Clean up any temporary class annotations attached during tests.
        for cls in (BusinessGroup, Network, Server):
            if hasattr(cls, "SchemaVizMeta"):
                delattr(cls, "SchemaVizMeta")
            if hasattr(cls, "_schema_viz_meta"):
                delattr(cls, "_schema_viz_meta")

    def test_decorator_and_schema_viz_meta_never_mutate_django_meta(self):
        original_verbose = str(Server._meta.verbose_name)
        original_plural = str(Server._meta.verbose_name_plural)

        schema_viz_model(
            display_name="Compute Host",
            plural_name="Compute Hosts",
            category="Compute",
            tier="core",
            description="OS virtual machine running workloads.",
            relation_labels={"subnet": "Primary Subnet"},
            preferred_relations=["subnet"],
        )(Server)

        # Django Admin / _meta remains 100% untouched.
        self.assertEqual(str(Server._meta.verbose_name), original_verbose)
        self.assertEqual(str(Server._meta.verbose_name_plural), original_plural)

        meta = resolve_model_metadata(Server)
        self.assertEqual(meta.display_name, "Compute Host")
        self.assertEqual(meta.plural_name, "Compute Hosts")
        self.assertEqual(meta.category, "Compute")
        self.assertEqual(meta.tier, "core")
        self.assertEqual(meta.description, "OS virtual machine running workloads.")
        self.assertEqual(meta.get_relation_label("subnet"), "Primary Subnet")
        self.assertTrue(meta.is_preferred_relation("subnet"))

    def test_three_layer_precedence_db_over_settings_over_model_class(self):
        class _Meta:
            display_name = "From Class"
            category = "Class Cat"
            tier = "advanced"
            description = "Class desc"
            relation_labels = {"servers": "Class Servers", "networks": "Class Nets"}
            preferred_relations = ["networks"]

        BusinessGroup.SchemaVizMeta = _Meta

        # Layer 3 (model class) alone
        meta_class = resolve_model_metadata(BusinessGroup)
        self.assertEqual(meta_class.display_name, "From Class")
        self.assertEqual(meta_class.category, "Class Cat")
        self.assertEqual(meta_class.tier, "advanced")
        self.assertEqual(meta_class.get_relation_label("servers"), "Class Servers")

        # Layer 2 (settings) overrides Layer 3 field-by-field and merges relation_labels
        with override_settings(
            SCHEMA_VIZ={
                "MODEL_METADATA": {
                    "infrastructure.BusinessGroup": {
                        "display_name": "From Settings",
                        "tier": "core",
                        "relation_labels": {"servers": "Settings Servers"},
                    }
                }
            }
        ):
            meta_settings = resolve_model_metadata(BusinessGroup)
            self.assertEqual(meta_settings.display_name, "From Settings")
            self.assertEqual(meta_settings.category, "Class Cat")
            self.assertEqual(meta_settings.tier, "core")
            self.assertEqual(
                meta_settings.get_relation_label("servers"), "Settings Servers"
            )
            self.assertEqual(
                meta_settings.get_relation_label("networks"), "Class Nets"
            )

            # Layer 1 (Admin DB override) overrides both settings and class
            ModelDisplayMetadata.objects.create(
                model_ref="infrastructure.BusinessGroup",
                display_name="From Admin DB",
                category="Organization",
                relation_labels={"networks": "Admin Networks"},
                preferred_relations=["servers"],
            )
            meta_db = resolve_model_metadata(BusinessGroup)
            self.assertEqual(meta_db.display_name, "From Admin DB")
            self.assertEqual(meta_db.category, "Organization")
            self.assertEqual(meta_db.tier, "core")
            self.assertEqual(
                meta_db.get_relation_label("servers"), "Settings Servers"
            )
            self.assertEqual(
                meta_db.get_relation_label("networks"), "Admin Networks"
            )
            self.assertEqual(meta_db.preferred_relations, ("servers",))

    def test_models_and_model_details_endpoints_expose_metadata_without_altering_verbose_name(
        self,
    ):
        ModelDisplayMetadata.objects.create(
            model_ref="infrastructure.businessgroup",
            display_name="Tenant Landscape",
            description="Top-level customer business group.",
            category="Organization",
            tier="core",
            relation_labels={"networks": "Managed Networks"},
            preferred_relations=["networks"],
        )
        self.client.force_authenticate(self.member)

        models_resp = self.client.get("/schema-viz/models/")
        self.assertEqual(models_resp.status_code, 200)
        bg_entry = next(
            m
            for m in models_resp.json()
            if m["appLabel"] == "infrastructure" and m["modelName"] == "businessgroup"
        )
        self.assertEqual(bg_entry["verboseName"], str(BusinessGroup._meta.verbose_name))
        self.assertEqual(bg_entry["displayName"], "Tenant Landscape")
        self.assertEqual(bg_entry["category"], "Organization")
        self.assertEqual(bg_entry["tier"], "core")
        self.assertEqual(
            bg_entry["description"], "Top-level customer business group."
        )

        detail_resp = self.client.get(
            "/schema-viz/model-details/",
            {"appLabel": "infrastructure", "modelName": "businessgroup"},
        )
        self.assertEqual(detail_resp.status_code, 200)
        detail = detail_resp.json()
        self.assertEqual(detail["displayName"], "Tenant Landscape")
        net_rel = next(r for r in detail["relations"] if r["name"] == "networks")
        self.assertEqual(net_rel["displayLabel"], "Managed Networks")
        self.assertTrue(net_rel["preferred"])

        # AI agent tool also surfaces & searches display_name/category
        ai_res = list_accessible_models(self.member, query="Tenant Landscape")
        self.assertEqual(ai_res["count"], 1)
        self.assertEqual(ai_res["models"][0]["display_name"], "Tenant Landscape")
        self.assertEqual(ai_res["models"][0]["category"], "Organization")

    def test_admin_model_metadata_api_enforces_admin_permissions_and_crud(self):
        self.client.force_authenticate(self.member)
        forbidden = self.client.get("/schema-viz/model-metadata/")
        self.assertEqual(forbidden.status_code, 403)

        self.client.force_authenticate(self.admin)
        created = self.client.post(
            "/schema-viz/model-metadata/",
            {
                "modelRef": "infrastructure.Network",
                "displayName": "VPC Network",
                "category": "Network",
                "tier": "core",
                "description": "Isolated network segment.",
                "relationLabels": {"subnets": "Network Subnets"},
                "preferredRelations": ["subnets"],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertEqual(body["modelRef"], "infrastructure.network")
        self.assertEqual(body["displayName"], "VPC Network")

        listed = self.client.get("/schema-viz/model-metadata/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)

        patched = self.client.patch(
            f"/schema-viz/model-metadata/{body['id']}/",
            {"displayName": "Cloud Network"},
            format="json",
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["displayName"], "Cloud Network")

        deleted = self.client.delete(f"/schema-viz/model-metadata/{body['id']}/")
        self.assertEqual(deleted.status_code, 204)

    def test_forward_and_reverse_relation_labels_infer_from_target_display_name(self):
        """Unique relations inherit target display_name / plural_name automatically."""
        ModelDisplayMetadata.objects.create(
            model_ref="infrastructure.businessgroup",
            display_name="Tenant Landscape",
            plural_name="Tenant Landscapes",
        )
        ModelDisplayMetadata.objects.create(
            model_ref="infrastructure.server",
            display_name="Compute Host",
            plural_name="Compute Hosts",
        )
        self.client.force_authenticate(self.member)

        # Forward FK Server.business_group -> inherits BusinessGroup.display_name
        srv_detail = self.client.get(
            "/schema-viz/model-details/",
            {"appLabel": "infrastructure", "modelName": "server"},
        )
        self.assertEqual(srv_detail.status_code, 200)
        bg_rel = next(
            r for r in srv_detail.json()["relations"] if r["name"] == "business_group"
        )
        self.assertEqual(bg_rel["displayLabel"], "Tenant Landscape")

        # Reverse relation BusinessGroup.servers -> inherits Server.plural_name
        bg_detail = self.client.get(
            "/schema-viz/model-details/",
            {"appLabel": "infrastructure", "modelName": "businessgroup"},
        )
        self.assertEqual(bg_detail.status_code, 200)
        srv_rel = next(
            r for r in bg_detail.json()["relations"] if r["name"] == "servers"
        )
        self.assertEqual(srv_rel["displayLabel"], "Compute Hosts")

    def test_plural_name_auto_derived_from_display_name_unless_overridden(self):
        schema_viz_model(display_name="Company")(BusinessGroup)
        self.assertEqual(resolve_model_metadata(BusinessGroup).plural_name, "Companies")

        schema_viz_model(display_name="Deployment Stack")(Server)
        self.assertEqual(resolve_model_metadata(Server).plural_name, "Deployment Stacks")

        schema_viz_model(display_name="Person", plural_name="People")(Network)
        self.assertEqual(resolve_model_metadata(Network).plural_name, "People")

        # Higher-priority display_name override without plural_name re-derives plural
        ModelDisplayMetadata.objects.create(
            model_ref="infrastructure.network",
            display_name="Virtual Switch",
        )
        self.assertEqual(resolve_model_metadata(Network).plural_name, "Virtual Switches")

    def test_duplicate_target_relations_disambiguate_and_explicit_override_wins(self):
        from django_schema_viz.utils.model_metadata import ResolvedModelMetadata
        from django_schema_viz.utils.schema_discovery import SchemaDiscoveryService

        owner_plain = ResolvedModelMetadata(
            display_name="Load Balancer", plural_name="Load Balancers"
        )
        owner_explicit = ResolvedModelMetadata(
            display_name="Company",
            plural_name="Companies",
            relation_labels={"contracts_2": "Consumed Contracts"},
        )
        target_nw_port = ResolvedModelMetadata(
            display_name="Network Interface", plural_name="Network Interfaces"
        )
        target_contract = ResolvedModelMetadata(
            display_name="Contract", plural_name="Contracts"
        )

        # Unique forward relation -> target display_name
        self.assertEqual(
            SchemaDiscoveryService._resolve_relation_display_label(
                owner_meta=owner_plain,
                related_meta=target_nw_port,
                relation_name="nw_port",
                field_verbose_name="nw port",
                is_many=False,
                is_reverse=False,
                duplicate_target=False,
            ),
            "Network Interface",
        )
        # Multiple forward relations to same target -> humanized field verbose_name
        self.assertEqual(
            SchemaDiscoveryService._resolve_relation_display_label(
                owner_meta=owner_plain,
                related_meta=target_nw_port,
                relation_name="backend_interface",
                field_verbose_name="backend interface",
                is_many=True,
                is_reverse=False,
                duplicate_target=True,
            ),
            "Backend Interface",
        )
        # Explicit relation_labels override still wins over both
        self.assertEqual(
            SchemaDiscoveryService._resolve_relation_display_label(
                owner_meta=owner_explicit,
                related_meta=target_contract,
                relation_name="contracts_2",
                field_verbose_name=None,
                is_many=True,
                is_reverse=True,
                duplicate_target=True,
            ),
            "Consumed Contracts",
        )

    def test_system_check_passes_for_valid_schema_viz_meta_and_categories(self):
        from django_schema_viz.checks import check_model_display_metadata

        class _ValidMeta:
            display_name = "Compute Host"
            category = "Compute"
            tier = "core"
            description = "Host VM running workloads."
            preferred_relations = ["business_group"]
            relation_labels = {"business_group": "Tenant Landscape"}

        Server.SchemaVizMeta = _ValidMeta
        with override_settings(SCHEMA_VIZ={"MODEL_CATEGORIES": ["Compute", "Network"]}):
            issues = check_model_display_metadata(app_configs=None)
        self.assertEqual(issues, [])

    def test_system_check_catches_typos_invalid_values_and_bad_relations(self):
        from django_schema_viz.checks import check_model_display_metadata

        class _BrokenMeta:
            prefered_relations = ["business_group"]  # typo -> E001
            tier = "primary"  # invalid -> E002
            description = "   "  # blank -> E003
            category = "UnknownCat"  # not in MODEL_CATEGORIES -> E006
            preferred_relations = ["business_group", "business_group", "does_not_exist"]  # E004
            relation_labels = {"ghost_rel": ""}  # E005

        Server.SchemaVizMeta = _BrokenMeta
        with override_settings(SCHEMA_VIZ={"MODEL_CATEGORIES": ["Compute", "Network"]}):
            issues = check_model_display_metadata(app_configs=None)

        ids = {issue.id for issue in issues}
        self.assertTrue(
            {
                "django_schema_viz.E001",
                "django_schema_viz.E002",
                "django_schema_viz.E003",
                "django_schema_viz.E004",
                "django_schema_viz.E005",
                "django_schema_viz.E006",
            }.issubset(ids),
            f"Expected E001-E006 in {ids}",
        )

    def test_system_check_validates_settings_model_metadata_and_duplicate_display_names(self):
        from django_schema_viz.checks import check_model_display_metadata

        with override_settings(
            SCHEMA_VIZ={
                "MODEL_CATEGORIES": "not-a-list",
                "MODEL_METADATA": {
                    "nonexistent.Ghost": {"display_name": "Ghost"},
                    "infrastructure.Server": {"display_name": "Shared Name"},
                    "infrastructure.Network": {"display_name": "Shared Name"},
                },
            }
        ):
            issues = check_model_display_metadata(app_configs=None)

        ids = {issue.id for issue in issues}
        self.assertIn("django_schema_viz.E007", ids)
        self.assertIn("django_schema_viz.E008", ids)
        self.assertIn("django_schema_viz.W003", ids)

    def test_system_check_validates_schema_viz_model_decorator(self):
        from django_schema_viz.checks import check_model_display_metadata

        schema_viz_model(
            category="Compute",
            tier="core",
            preferred_relations=["nonexistent_rel"],
        )(Server)
        issues = check_model_display_metadata(app_configs=None)
        self.assertEqual([i.id for i in issues], ["django_schema_viz.E004"])
        self.assertIn("@schema_viz_model", issues[0].msg)
        self.assertIs(issues[0].obj, Server)
