import inspect

from django.test import SimpleTestCase
from drf_spectacular.drainage import GENERATOR_STATS
from drf_spectacular.generators import SchemaGenerator
from rest_framework.views import APIView

import django_schema_viz.query_lab.views as query_lab_views
import django_schema_viz.views as schema_viz_views
from django_schema_viz.mixins import SchemaVizViewMixin


class SpectacularSchemaSupportTests(SimpleTestCase):
    def test_all_schema_viz_views_disable_host_default_filter_backends(self):
        checked = 0
        for module in (schema_viz_views, query_lab_views):
            for _name, cls in inspect.getmembers(module, inspect.isclass):
                if issubclass(cls, APIView) and issubclass(cls, SchemaVizViewMixin):
                    checked += 1
                    self.assertEqual(
                        getattr(cls, "filter_backends", []),
                        [],
                        f"{cls.__name__} must not inherit host DEFAULT_FILTER_BACKENDS",
                    )
        self.assertGreaterEqual(checked, 20)

    def test_openapi_schema_generates_without_warnings_and_uses_distinct_qlab_error_component(
        self,
    ):
        GENERATOR_STATS.reset()
        generator = SchemaGenerator()
        schema = generator.get_schema(request=None, public=True)

        self.assertEqual(
            len(GENERATOR_STATS._error_cache), 0, GENERATOR_STATS._error_cache
        )
        self.assertEqual(
            len(GENERATOR_STATS._warn_cache), 0, GENERATOR_STATS._warn_cache
        )

        component_schemas = schema.get("components", {}).get("schemas", {})
        self.assertIn("SchemaVizQLabErrorResponse", component_schemas)
        self.assertNotIn("QLabErrorResponse", component_schemas)
        self.assertIn("TemplateScopeEnum", component_schemas)
        self.assertNotIn("GenerationTemplateWriteScopeEnum", component_schemas)
