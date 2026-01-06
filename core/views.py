"""REST views for the LumiCore data cleaning backend."""
from __future__ import annotations

from typing import Any, Dict, List

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView

from . import external, normalizer
from .external import ExternalAPIError, ExternalAPITemporaryError


@api_view(["GET"])
def health_check(_request) -> Response:
    """Simple health endpoint used by deployment platforms."""
    return Response(
        {
            "status": "ok",
            "service": "lumicore-backend",
            "candidate_id": settings.CANDIDATE_ID,
        }
    )


class BatchDataView(APIView):
    """Return raw and normalized batch data from the external API."""

    def get(self, request, *args, **kwargs) -> Response:  # noqa: D401
        batch_id = request.query_params.get("batch", "1")
        cache_hit = False
        cache_stale = False
        try:
            upstream_payload = external.fetch_batch(batch_id)
        except ExternalAPIError as exc:
            retry_after_ms = None
            upstream_status = None
            if isinstance(exc, ExternalAPITemporaryError):
                retry_after_ms = exc.retry_after_ms
                upstream_status = exc.status_code

            http_status = status.HTTP_502_BAD_GATEWAY
            headers = {}
            if upstream_status == 429:
                http_status = status.HTTP_429_TOO_MANY_REQUESTS
                if isinstance(retry_after_ms, int) and retry_after_ms > 0:
                    headers["Retry-After"] = str(max(1, int(retry_after_ms / 1000)))

            return Response(
                {
                    "message": "Failed to fetch batch data",
                    "detail": str(exc),
                    "upstream_status": upstream_status,
                    "retry_after_ms": retry_after_ms,
                },
                status=http_status,
                headers=headers,
            )

        raw_items = self._extract_items(upstream_payload)

        normalized_results = [
            normalizer.normalize_record(item, index=index)
            for index, item in enumerate(raw_items)
        ]
        unique_results, duplicates = normalizer.deduplicate(normalized_results)

        normalized_items = [
            {
                **result.cleaned,
                "errors": result.errors,
                "warnings": result.warnings,
                "source_index": result.source_index,
                "is_valid": not result.errors,
            }
            for result in unique_results
        ]

        summary = {
            "total_raw_items": len(raw_items),
            "normalized_items": len(normalized_items),
            "duplicates_removed": duplicates,
            "items_with_errors": sum(1 for item in normalized_items if item["errors"]),
        }

        return Response(
            {
                "batch_id": upstream_payload.get("batch_id") or str(batch_id),
                "candidate_id": settings.CANDIDATE_ID,
                "raw_items": raw_items,
                "normalized_items": normalized_items,
                "upstream_payload": upstream_payload,
                "summary": summary,
                "cache": {
                    "hit": cache_hit,
                    "stale": cache_stale,
                    "key": None,
                },
                "warning": "Served stale cache because upstream rate-limited (429)" if cache_stale else None,
                "upstream_metadata": {
                    key: value
                    for key, value in upstream_payload.items()
                    if key not in {"items", "data", "documents"}
                },
            }
        )

    @staticmethod
    def _extract_items(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Normalize upstream payload structure variations."""
        candidate_keys = ("items", "data", "documents", "records")
        for key in candidate_keys:
            if isinstance(payload.get(key), list):
                return payload[key]
        if isinstance(payload, list):
            return payload
        return []


class ValidatePayloadView(APIView):
    """Validate items that were edited client-side before submission."""

    def post(self, request, *args, **kwargs) -> Response:  # noqa: D401
        items = request.data.get("items", [])
        cleaned_items, errors = normalizer.validate_clean_items(items)
        status_code = status.HTTP_400_BAD_REQUEST if errors else status.HTTP_200_OK
        return Response(
            {
                "cleaned_items": cleaned_items,
                "errors": errors,
            },
            status=status_code,
        )


class SubmitBatchView(APIView):
    """Submit cleaned data to the external scoring API."""

    def post(self, request, *args, **kwargs) -> Response:  # noqa: D401
        candidate_name = request.data.get("candidate_name")
        batch_id = request.data.get("batch_id")
        items = request.data.get("cleaned_items", [])

        if not candidate_name:
            return Response(
                {"message": "candidate_name is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not batch_id:
            return Response(
                {"message": "batch_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cleaned_items, errors = normalizer.validate_clean_items(items)
        if errors:
            return Response(
                {
                    "message": "Validation failed",
                    "errors": errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = {
            "candidate_name": candidate_name,
            "batch_id": batch_id,
            "cleaned_items": cleaned_items,
        }

        try:
            upstream_response = external.submit_batch(payload)
        except ExternalAPIError as exc:
            retry_after_ms = None
            upstream_status = None
            if isinstance(exc, ExternalAPITemporaryError):
                retry_after_ms = exc.retry_after_ms
                upstream_status = exc.status_code

            http_status = status.HTTP_502_BAD_GATEWAY
            headers = {}
            if upstream_status == 429:
                http_status = status.HTTP_429_TOO_MANY_REQUESTS
                if isinstance(retry_after_ms, int) and retry_after_ms > 0:
                    headers["Retry-After"] = str(max(1, int(retry_after_ms / 1000)))

            return Response(
                {
                    "message": "Failed to submit batch",
                    "detail": str(exc),
                    "upstream_status": upstream_status,
                    "retry_after_ms": retry_after_ms,
                },
                status=http_status,
                headers=headers,
            )

        return Response(
            {
                "payload": payload,
                "score_response": upstream_response,
            }
        )
