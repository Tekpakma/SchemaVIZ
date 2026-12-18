from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from django_schema_viz.models import GenerationTemplate, GenerationTemplateVersion
from django_schema_viz.tests.qlab_registry_helpers import seed_qlab_registry
from django_schema_viz.utils.generation_cache import bump_generation_cache_epoch
from django_schema_viz.utils.generation_definition import normalize_generation_definition
from django_schema_viz.utils.generation_engine import GenerationEngine
from infrastructure.models import BusinessGroup, CloudProvider, Environment, Network, Region, Server, ServerTemplate, Subnet

User = get_user_model()


class GenerationPerformanceAndCacheTests(APITestCase):
    def setUp(self):
        cache.clear()
        seed_qlab_registry()
        self.user_a = User.objects.create_user(username="perf-user-a")
        self.user_b = User.objects.create_user(username="perf-user-b")
        self.provider = CloudProvider.objects.create(name="FCI", slug="fci-perf")
        self.region = Region.objects.create(
            provider=self.provider, name="Munich", code="muce-p", location="Munich"
        )
        self.bg = BusinessGroup.objects.create(
            name="perf-bg-01",
            description="x" * 10000,  # large unreferenced blob (>4 KiB)
            cost_center="CC-42",
        )
        self.env = Environment.objects.create(
            name="prod", env_type="prod", business_group=self.bg
        )
        self.network = Network.objects.create(
            name="vpc-perf",
            cidr_block="10.0.0.0/16",
            region=self.region,
            environment=self.env,
            business_group=self.bg,
        )
        self.subnet = Subnet.objects.create(
            name="sub-perf",
            cidr_block="10.0.1.0/24",
            subnet_type="private",
            network=self.network,
        )
        self.tpl_img = ServerTemplate.objects.create(
            name="SLES15",
            os_family="Linux",
            os_version="15",
            provider=self.provider,
            image_id="img-1",
        )
        self.server = Server.objects.create(
            hostname="perf-srv-01",
            instance_type="m5.large",
            status="running",
            subnet=self.subnet,
            template=self.tpl_img,
            environment=self.env,
            business_group=self.bg,
            tags={"huge_pillar": "y" * 8192},
        )

        definition = normalize_generation_definition(
            {
                "rootStepId": "bg",
                "stepsById": {
                    "bg": {
                        "id": "bg",
                        "parentId": None,
                        "childIds": ["servers"],
                        "relationship": None,
                        "resolvedModelId": "infrastructure.BusinessGroup",
                        "groupMode": "group",
                        "label": "Business Group",
                    },
                    "servers": {
                        "id": "servers",
                        "parentId": "bg",
                        "childIds": [],
                        "relationship": "servers",
                        "resolvedModelId": "infrastructure.Server",
                        "groupMode": "none",
                        "label": "Server",
                        "subtitleFields": ["instance_type"],
                    },
                },
            },
            user=self.user_a,
        )
        self.template = GenerationTemplate.objects.create(
            name="Perf Overview",
            root_model="infrastructure.BusinessGroup",
            export_name="perf-overview",
            steps=definition,
            layout_settings={},
            is_global=True,
            is_featured=True,
            feature_rank=1,
            owner=self.user_a,
        )
        self.version = GenerationTemplateVersion.objects.create(
            template=self.template,
            version_number=1,
            root_model="infrastructure.BusinessGroup",
            definition=definition,
            layout_settings={},
            created_by=self.user_a,
        )
        self.template.draft_version = self.version
        self.template.published_version = self.version
        self.template.save(update_fields=["draft_version", "published_version"])

    def test_large_unreferenced_blobs_are_omitted_in_live_and_preview_modes(self):
        live = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=self.version.definition,
            user=self.user_a,
            preview_only=False,
        ).execute(record_pk=str(self.bg.pk))
        bg_live = next(n for n in live.nodes if n.model_name == "businessgroup")
        srv_live = next(n for n in live.nodes if n.model_name == "server")
        self.assertNotIn("description", bg_live.fields)
        self.assertNotIn("tags", srv_live.fields)
        self.assertEqual(bg_live.fields.get("cost_center"), "CC-42")
        self.assertEqual(srv_live.fields.get("instance_type"), "m5.large")

        preview = GenerationEngine(
            root_model="infrastructure.BusinessGroup",
            definition=self.version.definition,
            user=self.user_a,
            preview_only=True,
        ).execute(record_pk=str(self.bg.pk))
        bg_prev = next(n for n in preview.nodes if n.model_name == "businessgroup")
        srv_prev = next(n for n in preview.nodes if n.model_name == "server")
        self.assertNotIn("cost_center", bg_prev.fields)
        self.assertEqual(bg_prev.fields.get("name"), "perf-bg-01")
        # Referenced by subtitleFields -> always preserved even in preview_only
        self.assertEqual(srv_prev.fields.get("instance_type"), "m5.large")
        self.assertEqual(srv_prev.fields.get("$subtitle"), "m5.large")

    def test_share_and_sample_caches_hit_isolate_per_user_and_support_refresh(self):
        self.client.force_authenticate(self.user_a)
        share_url = f"/schema-viz/generate/{self.template.export_name}/{self.bg.pk}/"

        with patch.object(
            GenerationEngine, "execute", wraps=GenerationEngine.execute, autospec=True
        ) as exec_spy:
            r1 = self.client.get(share_url)
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(exec_spy.call_count, 1)

            # Second request by same user hits cache -> 0 new executions
            r2 = self.client.get(share_url)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(exec_spy.call_count, 1)

            # Explicit refresh bypasses cache
            r3 = self.client.get(f"{share_url}?refresh=true")
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(exec_spy.call_count, 2)

            # Different non-admin user gets an isolated cache bucket
            self.client.force_authenticate(self.user_b)
            r4 = self.client.get(share_url)
            self.assertEqual(r4.status_code, 200)
            self.assertEqual(exec_spy.call_count, 3)

            # Epoch bump invalidates cached runs immediately
            bump_generation_cache_epoch()
            r5 = self.client.get(share_url)
            self.assertEqual(r5.status_code, 200)
            self.assertEqual(exec_spy.call_count, 4)

    def test_list_include_sample_caches_preview_payload(self):
        self.client.force_authenticate(self.user_a)
        url = "/schema-viz/generation-templates/?includeSample=true"

        with patch.object(
            GenerationEngine, "execute", wraps=GenerationEngine.execute, autospec=True
        ) as exec_spy:
            r1 = self.client.get(url)
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(exec_spy.call_count, 1)

            r2 = self.client.get(url)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(exec_spy.call_count, 1)

        with override_settings(SCHEMA_VIZ={"SAMPLE_PREVIEW_CACHE_TTL": 0}):
            with patch.object(
                GenerationEngine, "execute", wraps=GenerationEngine.execute, autospec=True
            ) as exec_spy:
                r3 = self.client.get(url)
                self.assertEqual(r3.status_code, 200)
                self.assertEqual(exec_spy.call_count, 1)
