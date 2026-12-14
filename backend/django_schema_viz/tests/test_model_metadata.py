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
