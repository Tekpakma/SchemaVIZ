import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        (
            "django_schema_viz",
            "0005_remove_generationtemplate_uniq_generation_template_export_name_owner_and_more",
        ),
    ]

    operations = [
        migrations.CreateModel(
            name="ModelDisplayMetadata",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "model_ref",
                    models.CharField(
                        help_text='Canonical lowercase model reference, e.g. "configdb.stack".',
                        max_length=255,
                        unique=True,
                    ),
                ),
                (
                    "display_name",
                    models.CharField(
                        blank=True,
                        help_text="SchemaVIZ-only display name (leaves Django Admin untouched).",
                        max_length=200,
                    ),
                ),
                ("plural_name", models.CharField(blank=True, max_length=200)),
                (
                    "description",
                    models.TextField(
                        blank=True,
                        help_text="Short domain hint shown in the Builder explorer and AI tools.",
                    ),
                ),
                (
                    "category",
                    models.CharField(
                        blank=True,
                        help_text='Domain category for grouping models (e.g. "Compute", "Network", "SAP").',
                        max_length=120,
                    ),
                ),
                (
                    "tier",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("", "Default"),
                            ("core", "Core"),
                            ("advanced", "Advanced"),
                        ],
                        default="",
                        help_text='Mark as "core" to surface by default or "advanced" to tuck behind Show All.',
                        max_length=20,
                    ),
                ),
                (
                    "relation_labels",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        help_text='Map of relation accessor name -> readable label, e.g. {"nw_ports": "Network Interfaces"}.',
                    ),
                ),
                (
                    "preferred_relations",
                    models.JSONField(
                        blank=True,
                        default=list,
                        help_text='Ordered list of canonical relation names ranked first, e.g. ["servers", "services"].',
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Model Display Metadata",
                "verbose_name_plural": "Model Display Metadata",
                "ordering": ["model_ref"],
            },
        ),
    ]
