from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from oauth2_provider.models import Application
from qlab.models import ModelRegistry

DEFAULT_REDIRECT_URIS = (
    "http://localhost:3000/_schema-viz/auth/callback",
    "http://127.0.0.1:3000/_schema-viz/auth/callback",
)


class Command(BaseCommand):
    help = (
        "Prepare this backend as a local stand-in for a COSMOS backend: admin user, "
        "OAuth client for the SchemaViz frontend, enabled QLab models and fake data. "
        "Safe to run repeatedly."
    )

    def add_arguments(self, parser):
        parser.add_argument("--username", default="dev")
        parser.add_argument("--password", default="dev")
        parser.add_argument("--client-id", default="draw")
        parser.add_argument(
            "--redirect-uri",
            action="append",
            dest="redirect_uris",
            help="Allowed OAuth redirect URI. Repeat for several. Defaults to localhost:3000.",
        )
        parser.add_argument(
            "--profile",
            default="smoke",
            help="Dataset size passed to generate_fake_infra.",
        )
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument(
            "--skip-data",
            action="store_true",
            help="Do not generate fake infrastructure data.",
        )

    def handle(self, *args, **options):
        self._ensure_user(options["username"], options["password"])
        self._ensure_oauth_client(
            options["client_id"],
            options["redirect_uris"] or list(DEFAULT_REDIRECT_URIS),
        )
        self._enable_models()
        if options["skip_data"]:
            return
        self._ensure_data(options["profile"], options["seed"])

    def _ensure_user(self, username: str, password: str) -> None:
        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=username,
            defaults={
                "email": f"{username}@localhost",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        self.stdout.write(
            f"{'Created' if created else 'Found'} admin user '{username}'."
        )

    def _ensure_oauth_client(self, client_id: str, redirect_uris: list[str]) -> None:
        application, created = Application.objects.update_or_create(
            client_id=client_id,
            defaults={
                "name": "SchemaViz frontend",
                "client_type": Application.CLIENT_PUBLIC,
                "authorization_grant_type": Application.GRANT_AUTHORIZATION_CODE,
                "redirect_uris": " ".join(redirect_uris),
                "algorithm": Application.RS256_ALGORITHM,
                "skip_authorization": True,
            },
        )
        self.stdout.write(
            f"{'Created' if created else 'Updated'} OAuth client '{application.client_id}' "
            f"({len(redirect_uris)} redirect URIs)."
        )

    def _enable_models(self) -> None:
        updated = ModelRegistry.objects.exclude(status="enabled").update(
            status="enabled"
        )
        total = ModelRegistry.objects.count()
        self.stdout.write(f"Enabled {updated} QLab models ({total} registered).")

    def _ensure_data(self, profile: str, seed: int) -> None:
        from infrastructure.models import Server

        if Server.objects.exists():
            self.stdout.write("Fake data already present, skipping.")
            return
        call_command(
            "generate_fake_infra",
            label="local",
            profile=profile,
            seed=seed,
            stdout=self.stdout,
        )
