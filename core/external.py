"""HTTP helpers for communicating with the LumiCore assessment API."""
from __future__ import annotations

import time
import random
from typing import Any, Dict

import requests
from requests import Response

from django.conf import settings

TEMPORARY_STATUS_CODES = {429, 500, 502, 503, 504}


class ExternalAPIError(RuntimeError):
    """Raised when the upstream API returns an unrecoverable error."""


class ExternalAPITemporaryError(ExternalAPIError):
    def __init__(self, message: str, *, status_code: int | None = None, retry_after_ms: int | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after_ms = retry_after_ms


def _build_headers(extra: Dict[str, str] | None = None) -> Dict[str, str]:
    headers = {
        "Accept": "application/json",
        "X-Candidate-Id": settings.CANDIDATE_ID,
    }
    if extra:
        headers.update(extra)
    return headers


def _retry_delay_seconds(response: Response, attempt: int, backoff_factor: float) -> float:
    """Return how long we should wait before the next retry.

    Prefer server-provided retry hints for 429 responses.
    """
    # Exponential backoff as baseline with jitter to avoid thundering herd.
    backoff = backoff_factor * (2 ** (attempt - 1))
    jitter = random.uniform(0, 0.4)

    if response.status_code != 429:
        return backoff + jitter

    # 1) Standard header (usually seconds).
    retry_after_header = response.headers.get("Retry-After")
    if retry_after_header:
        try:
            return max(float(retry_after_header), backoff) + jitter
        except ValueError:
            # Some servers send an HTTP date; ignore if not numeric.
            pass

    # 2) Upstream JSON hints (used by the assessment API).
    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        retry_after_ms = payload.get("retry_after_ms")
        detail = payload.get("detail")
        if retry_after_ms is None and isinstance(detail, dict):
            retry_after_ms = detail.get("retry_after_ms")

        if isinstance(retry_after_ms, (int, float)):
            return max(float(retry_after_ms) / 1000.0, backoff) + jitter

    return backoff + jitter


def _request_with_retry(
    method: str,
    path: str,
    *,
    params: Dict[str, Any] | None = None,
    json: Any | None = None,
    max_retries: int | None = None,
    backoff_factor: float | None = None,
    timeout: float | None = None,
    max_total_seconds: float | None = None,
) -> Response:
    url = f"{settings.EXTERNAL_API_BASE_URL.rstrip('/')}{path}"
    last_error: Exception | None = None
    start_time = time.monotonic()
    max_attempts = max_retries or settings.MAX_RETRIES
    backoff = backoff_factor or settings.BACKOFF_FACTOR
    timeout_seconds = timeout or settings.TIMEOUT_SECONDS
    total_budget = max_total_seconds or settings.MAX_TOTAL_SECONDS
    for attempt in range(1, max_attempts + 1):
        if time.monotonic() - start_time > total_budget:
            break
        try:
            response = requests.request(
                method,
                url,
                params=params,
                json=json,
                headers=_build_headers({"Content-Type": "application/json"} if json is not None else None),
                timeout=timeout_seconds,
            )
            if response.status_code == 200:
                return response
            if response.status_code in TEMPORARY_STATUS_CODES:
                retry_after_seconds = _retry_delay_seconds(response, attempt, backoff)
                retry_after_ms: int | None = None
                if response.status_code == 429:
                    # Best-effort parse retry_after_ms.
                    try:
                        payload = response.json()
                    except ValueError:
                        payload = None
                    if isinstance(payload, dict):
                        raw = payload.get("retry_after_ms")
                        detail = payload.get("detail")
                        if raw is None and isinstance(detail, dict):
                            raw = detail.get("retry_after_ms")
                        if isinstance(raw, (int, float)):
                            retry_after_ms = int(raw)

                last_error = ExternalAPITemporaryError(
                    f"Temporary error {response.status_code} after attempt {attempt}: {response.text}",
                    status_code=response.status_code,
                    retry_after_ms=retry_after_ms,
                )
                # For 429, do only one retry (attempt 2) to avoid hammering.
                if response.status_code == 429 and attempt >= min(2, max_attempts):
                    raise last_error
            else:
                raise ExternalAPIError(
                    f"Upstream error {response.status_code}: {response.text}"
                )
        except (requests.Timeout, requests.ConnectionError, ExternalAPIError) as exc:
            last_error = exc

        if attempt < max_attempts:
            # Only sleep if we're going to retry again.
            if isinstance(locals().get("response"), Response):
                delay = _retry_delay_seconds(response, attempt, backoff)
            else:
                delay = backoff * (2 ** (attempt - 1))
            remaining = total_budget - (time.monotonic() - start_time)
            if remaining <= 0:
                break
            time.sleep(min(delay, remaining))
    if last_error:
        # Preserve subclass metadata (e.g., retry_after_ms) for callers.
        if isinstance(last_error, ExternalAPIError):
            raise last_error
        raise ExternalAPIError(str(last_error))
    raise ExternalAPIError("Unknown error during upstream request")


def fetch_batch(batch_id: str | int) -> Dict[str, Any]:
    response = _request_with_retry("GET", "/api/data", params={"batch": batch_id})
    return response.json()


def submit_batch(payload: Dict[str, Any]) -> Dict[str, Any]:
    response = _request_with_retry(
        "POST",
        "/api/submit",
        json=payload,
        max_retries=settings.SUBMIT_MAX_RETRIES,
        backoff_factor=settings.SUBMIT_BACKOFF_FACTOR,
        timeout=settings.SUBMIT_TIMEOUT_SECONDS,
        max_total_seconds=settings.SUBMIT_MAX_TOTAL_SECONDS,
    )
    return response.json()
