from __future__ import annotations

from dataclasses import dataclass

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import models
from qlab.helpers import get_model_metadata
try:
    from qlab.helpers import is_excluded_field as _qlab_is_excluded_field
except ImportError:  # django-qlab < 0.5
    def _qlab_is_excluded_field(_model, _field_name: str) -> bool:
        return False
from qlab.mixins import NeighborhoodMixin, QLabMetadataMixin, QLabMixin
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from django_schema_viz.drf import (
    SchemaVizCamelCaseJSONParser as CamelCaseJSONParser,
    SchemaVizCamelCaseJSONRenderer as CamelCaseJSONRenderer,
)
from django_schema_viz.mixins import SchemaVizViewMixin
from django_schema_viz.record_scope import scope_model_queryset
from django_schema_viz.schema_compat import extend_schema
from django_schema_viz.serializers import (
    DynamicModelSerializer,
    ErrorResponseSerializer,
)
from django_schema_viz.utils.qlab_access import is_model_accessible_for_user

from .serializers import (
    QLabErrorResponseSerializer,
    QueryMetadataRequestSerializer,
    QueryMetadataResponseSerializer,
    QueryNeighborhoodRequestSerializer,
    QueryNeighborhoodResponseSerializer,
    QueryRecordRequestSerializer,
    QueryRecordsRequestSerializer,
    QueryRecordsResponseSerializer,
    QueryResultSerializer,
)


@dataclass
class _ResolvedModel:
    app_label: str
    model_name: str
    model: type[models.Model]


class _ProxyRequest:
    def __init__(self, request, data):
        self._request = request
        self.data = data

    def __getattr__(self, name):
        return getattr(self._request, name)


class SchemaVizQLabBaseView(SchemaVizViewMixin, GenericAPIView):
    schema_viz_permission_category = "introspection"
    renderer_classes = [CamelCaseJSONRenderer]
    parser_classes = [CamelCaseJSONParser]

    @staticmethod
    def _schema_viz_error_response(message: str, status_code: int) -> Response:
        return Response({"error": message}, status=status_code)

    def _resolve_model(
        self, app_label: str, model_name: str
    ) -> _ResolvedModel | Response:
        if not is_model_accessible_for_user(self.request.user, app_label, model_name):
            return self._schema_viz_error_response(
                f"Model {app_label}.{model_name} is not accessible",
                status.HTTP_403_FORBIDDEN,
            )

        try:
            model = apps.get_model(app_label, model_name)
        except LookupError:
            return self._schema_viz_error_response(
                f"Model {app_label}.{model_name} not found",
                status.HTTP_404_NOT_FOUND,
            )

        return _ResolvedModel(app_label=app_label, model_name=model_name, model=model)

    def scoped_queryset(self, model):
        """Row-level boundary for *model*, without any per-request filtering."""
        return scope_model_queryset(model, self.request.user)

    def get_queryset(self, model):
        # QLab's record and neighborhood mixins both route their lookups
        # through this hook, so scoping here covers both endpoints.
        return self.scoped_queryset(model)

    def _default_select_fields(self, model: type[models.Model]) -> list[str]:
        user = getattr(self.request, "user", None)
        fields: list[str] = []
        for field in model._meta.concrete_fields:
            if _qlab_is_excluded_field(model, field.name):
                continue
            if field.is_relation:
                related = getattr(field, "related_model", None)
                if related is None or not is_model_accessible_for_user(
                    user, related._meta.app_label, related._meta.model_name
                ):
                    continue
            fields.append(field.name)
        return fields

    @staticmethod
    def _normalize_record_row(
        row: dict[str, object],
        pk_field: str,
        display_name: str,
    ) -> dict[str, object]:
        normalized = dict(row)
        if "id" not in normalized:
            normalized["id"] = normalized.get(pk_field)
        return {"fields": normalized, "display_name": display_name}

    def _normalize_results_page(
        self,
        *,
        model: type[models.Model],
        payload: dict[str, object],
        raw_results: list[dict[str, object]],
    ) -> dict[str, object]:
        pk_field = model._meta.pk.name
        pk_values = [
            row.get("id", row.get(pk_field))
            for row in raw_results
            if row.get("id", row.get(pk_field)) is not None
        ]
        instance_map = self.scoped_queryset(model).in_bulk(pk_values)
        results = [
            self._normalize_record_row(
                row,
                pk_field=pk_field,
                display_name=str(instance_map.get(row.get("id", row.get(pk_field))))
                if instance_map.get(row.get("id", row.get(pk_field))) is not None
                else str(row.get("id", row.get(pk_field), "")),
            )
            for row in raw_results
        ]

        normalized = dict(payload)
        normalized["results"] = results
        return normalized

    @staticmethod
    def _normalize_neighborhood_payload(
        payload: dict[str, object],
    ) -> dict[str, object]:
        raw_records = payload.get("records", [])
        records: list[dict[str, object]] = []

        if isinstance(raw_records, list):
            for raw_record in raw_records:
                if not isinstance(raw_record, dict):
                    continue

                raw_relations = raw_record.get("relations", {})
                relations: dict[str, dict[str, object]] = {}
                if isinstance(raw_relations, dict):
                    for relation_name, relation_payload in raw_relations.items():
                        if not isinstance(relation_name, str) or not isinstance(
                            relation_payload, dict
                        ):
                            continue

                        raw_pks = relation_payload.get("pks", [])
                        pks = (
                            [str(pk) for pk in raw_pks if pk is not None]
                            if isinstance(raw_pks, list)
                            else []
                        )
                        raw_count = relation_payload.get("count")
                        count = (
                            int(raw_count) if isinstance(raw_count, int) else len(pks)
                        )
                        filter_name = relation_payload.get("filter_name", relation_name)
                        relations[relation_name] = {
                            "pks": pks,
                            "count": max(0, count),
                            "filter_name": str(filter_name),
                        }

                node_id = raw_record.get("nodeId", raw_record.get("node_id"))
                if node_id is None:
                    continue

                records.append(
                    {
                        "node_id": str(node_id),
                        "relations": relations,
                    }
                )

        return {
            "model": str(payload.get("model", "")),
            "records": records,
        }


class QueryRecordsView(SchemaVizQLabBaseView, QLabMixin):
    _AUTO_SEARCH_FIELD_LIMIT = 8
    _TEXT_SEARCH_FIELD_TYPES = {
        "string",
        "text",
        "email",
        "url",
        "slug",
    }
    _PREFERRED_SEARCH_FIELDS = (
        "name",
        "title",
        "label",
        "username",
        "email",
        "slug",
        "hostname",
        "code",
    )

    @classmethod
    def _is_safe_search_path(
        cls,
        model: type[models.Model],
        field_path: str,
    ) -> bool:
        """Only traverse single-valued forward relations during picker search."""
        current_model = model
        segments = field_path.split("__")
        for segment in segments[:-1]:
            try:
                field = current_model._meta.get_field(segment)
            except FieldDoesNotExist:
                return False
            if not isinstance(field, (models.ForeignKey, models.OneToOneField)):
                return False
            current_model = field.related_model
        return True

    @classmethod
    def _build_search_query(
        cls,
        model: type[models.Model],
        search: str,
    ) -> models.Q:
        metadata = get_model_metadata(
            model.__name__,
            app_label=model._meta.app_label,
            max_depth=2,
        )
        fields = [
            field
            for field in metadata["fields"]
            if "icontains" in field.get("allowed_operations", [])
            and field.get("type") in cls._TEXT_SEARCH_FIELD_TYPES
            and cls._is_safe_search_path(model, field["name"])
        ]

        preferred_indexes = {
            name: index for index, name in enumerate(cls._PREFERRED_SEARCH_FIELDS)
        }
        fields.sort(
            key=lambda field: (
                field["name"].count("__"),
                preferred_indexes.get(
                    field["name"].rsplit("__", 1)[-1],
                    len(preferred_indexes),
                ),
                field["name"],
            )
        )

        query = models.Q()
        condition_count = 0
        for field in fields[: cls._AUTO_SEARCH_FIELD_LIMIT]:
            query |= models.Q(**{f"{field['name']}__icontains": search})
            condition_count += 1

        primary_key_field = metadata["primary_key_field"]
        try:
            model._meta.pk.to_python(search)
            primary_key_is_compatible = True
        except (TypeError, ValueError, ValidationError):
            primary_key_is_compatible = False
        if primary_key_is_compatible:
            query |= models.Q(**{primary_key_field: search})
            condition_count += 1

        if condition_count == 0:
            return models.Q(pk__in=[])
        return query

    def get_queryset(self, model):
        queryset = super().get_queryset(model)
        search_query = getattr(self, "_record_search_query", None)
        if search_query is None:
            return queryset
        return queryset.filter(search_query).distinct()

    @extend_schema(
        summary="Query Model Records",
        description=(
            "Run a QLab-backed record query against an accessible model. "
            "Supports nested AND/OR/NOT filters, server-side text search, "
            "and pagination. Search is applied before pagination."
        ),
        request=QueryRecordsRequestSerializer,
        responses={
            200: QueryRecordsResponseSerializer,
            400: QLabErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
        },
        tags=["Query"],
    )
    def post(self, request):
        serializer = QueryRecordsRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        app_label = validated["app_label"]
        model_name = validated["model_name"]
        resolved = self._resolve_model(app_label, model_name)
        if isinstance(resolved, Response):
            return resolved

        search = validated.get("search", "").strip()
        self._record_search_query = (
            self._build_search_query(resolved.model, search) if search else None
        )

        payload = {
            "model": model_name,
            "app_label": app_label,
            "select_fields": validated.get("select_fields")
            or self._default_select_fields(resolved.model),
            "filter_fields": validated.get("filter_fields"),
            "page": validated.get("page", 1),
        }
        if validated.get("page_size") is not None:
            payload["page_size"] = validated["page_size"]

        proxy_request = _ProxyRequest(request, payload)
        response = QLabMixin.post(self, proxy_request)
        if response.status_code != status.HTTP_200_OK:
            return response

        normalized = self._normalize_results_page(
            model=resolved.model,
            payload=response.data,
            raw_results=list(response.data.get("results", [])),
        )
        return Response(QueryRecordsResponseSerializer(normalized).data)


class QueryRecordView(SchemaVizQLabBaseView, QLabMixin):
    @extend_schema(
        summary="Query Single Record",
        description=(
            "Fetch a single accessible record by primary key. "
            "When `selectFields` is omitted the full record payload is returned."
        ),
        request=QueryRecordRequestSerializer,
        responses={
            200: QueryResultSerializer,
            400: QLabErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
        },
        tags=["Query"],
    )
    def post(self, request):
        serializer = QueryRecordRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        app_label = validated["app_label"]
        model_name = validated["model_name"]
        record_id = validated["id"]
        resolved = self._resolve_model(app_label, model_name)
        if isinstance(resolved, Response):
            return resolved

        if not validated.get("select_fields"):
            try:
                instance = self.scoped_queryset(resolved.model).get(pk=record_id)
            except resolved.model.DoesNotExist:
                return self._schema_viz_error_response(
                    f"Record with pk={record_id} not found",
                    status.HTTP_404_NOT_FOUND,
                )

            serializer_class = DynamicModelSerializer.for_model(resolved.model)
            payload = QueryResultSerializer(
                {
                    "fields": serializer_class(instance).data,
                    "display_name": str(instance),
                }
            )
            return Response(payload.data)

        proxy_request = _ProxyRequest(
            request,
            {
                "model": model_name,
                "app_label": app_label,
                "select_fields": validated["select_fields"],
                "filter_fields": {
                    "and_operation": [
                        {
                            "field": resolved.model._meta.pk.name,
                            "op": "is",
                            "value": str(record_id),
                        }
                    ]
                },
                "page": 1,
                "page_size": 1,
            },
        )
        response = QLabMixin.post(self, proxy_request)
        if response.status_code != status.HTTP_200_OK:
            return response

        raw_results = list(response.data.get("results", []))
        if not raw_results:
            return self._schema_viz_error_response(
                f"Record with pk={record_id} not found",
                status.HTTP_404_NOT_FOUND,
            )

        normalized = self._normalize_results_page(
            model=resolved.model,
            payload=response.data,
            raw_results=raw_results,
        )
        return Response(QueryResultSerializer(normalized["results"][0]).data)


class QueryMetadataView(SchemaVizQLabBaseView, QLabMetadataMixin):
    @extend_schema(
        summary="Get Query Metadata",
        description=(
            "Return QLab metadata for an accessible model, including allowed lookups "
            "and operations for advanced record search UIs."
        ),
        request=QueryMetadataRequestSerializer,
        responses={
            200: QueryMetadataResponseSerializer,
            400: QLabErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
        },
        tags=["Query"],
    )
    def post(self, request):
        serializer = QueryMetadataRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        app_label = validated["app_label"]
        model_name = validated["model_name"]
        resolved = self._resolve_model(app_label, model_name)
        if isinstance(resolved, Response):
            return resolved

        proxy_request = _ProxyRequest(
            request,
            {
                "model": model_name,
                "app_label": app_label,
            },
        )
        response = QLabMetadataMixin.metadata(self, proxy_request)
        if response.status_code != status.HTTP_200_OK:
            return response
        return Response(QueryMetadataResponseSerializer(response.data).data)


class QueryNeighborhoodView(SchemaVizQLabBaseView, NeighborhoodMixin):
    @extend_schema(
        summary="Resolve Record Neighborhood",
        description=(
            "Return all relation primary keys for a set of accessible records. "
            "Used to power relation-follow UIs without issuing repeated reverse-record queries."
        ),
        request=QueryNeighborhoodRequestSerializer,
        responses={
            200: QueryNeighborhoodResponseSerializer,
            400: QLabErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
        },
        tags=["Query"],
    )
    def post(self, request):
        serializer = QueryNeighborhoodRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        app_label = validated["app_label"]
        model_name = validated["model_name"]
        resolved = self._resolve_model(app_label, model_name)
        if isinstance(resolved, Response):
            return resolved

        proxy_request = _ProxyRequest(
            request,
            {
                "model": model_name,
                "app_label": app_label,
                "node_pks": validated["node_pks"],
            },
        )
        response = NeighborhoodMixin.neighborhood(self, proxy_request)
        if response.status_code != status.HTTP_200_OK:
            return response

        normalized = self._normalize_neighborhood_payload(response.data)
        return Response(QueryNeighborhoodResponseSerializer(normalized).data)
