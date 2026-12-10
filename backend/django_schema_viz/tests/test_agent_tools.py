"""Tests for django_schema_viz.agent_tools."""

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from django_schema_viz.agent_tools import (
    abuild_verified_diagram_link,
    afind_records,
    alist_published_templates,
    build_verified_diagram_link,
    find_records,
    list_published_templates,
)
from django_schema_viz.models import GenerationTemplate, GenerationTemplateVersion
from django_schema_viz.tests.qlab_registry_helpers import seed_qlab_registry
from django_schema_viz.tests.record_scope_helpers import hide_for, reset_record_scope
from infrastructure.models import CloudProvider

User = get_user_model()
SCOPE_PATH = "django_schema_viz.tests.record_scope_helpers.scope_queryset_for_tests"


@override_settings(SCHEMA_VIZ={"RECORD_SCOPE": SCOPE_PATH})
class AgentToolsTest(TestCase):
    def setUp(self):
        reset_record_scope()
        self.addCleanup(reset_record_scope)
        seed_qlab_registry(["infrastructure.CloudProvider"])
        self.user = User.objects.create_user(username="agent-user", password="x")
        self.visible = CloudProvider.objects.create(
            name="Visible Cloud", slug="visible-cloud"
        )
        self.hidden = CloudProvider.objects.create(
            name="Hidden Cloud", slug="hidden-cloud"
        )
        hide_for(self.user.username, "infrastructure.CloudProvider", [self.hidden.pk])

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

    def test_async_wrappers_match_sync_helpers(self):
        templates = async_to_sync(alist_published_templates)(
            self.user, root_model="infrastructure.CloudProvider"
        )
        self.assertEqual([t["share_slug"] for t in templates], ["cloud-overview"])

        records = async_to_sync(afind_records)(
            self.user, "infrastructure.CloudProvider", query="Visible"
        )
        self.assertEqual([r["name"] for r in records["results"]], ["Visible Cloud"])

        link = async_to_sync(abuild_verified_diagram_link)(
            self.user,
            template_slug="cloud-overview",
            record_id=str(self.visible.pk),
            base_url="https://draw.example.test",
        )
        self.assertEqual(
            link["diagram_url"],
            f"https://draw.example.test/generate/cloud-overview/{self.visible.pk}",
        )
