"""Demo target application exposing Prometheus metrics and chaos endpoints."""

import logging

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

logger = logging.getLogger("demo_app")

app = FastAPI(title="Demo Target App", version="0.1.0")

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests processed by demo-app",
    ["method", "path", "status"],
)

# Retained in-memory chunks for /trigger-oom testing.
_oom_chunks: list[bytearray] = []


@app.get("/health")
async def health() -> dict[str, str]:
    """Return service health status."""
    HTTP_REQUESTS_TOTAL.labels(method="GET", path="/health", status="200").inc()
    return {"status": "ok"}


@app.get("/metrics")
async def metrics() -> Response:
    """Expose Prometheus metrics in OpenMetrics/text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/trigger-error")
async def trigger_error() -> Response:
    """Emit an error log, increment 5xx counter, and return HTTP 500."""
    logger.error("Simulated 500 Internal Server Error on /trigger-error: upstream database timeout")
    HTTP_REQUESTS_TOTAL.labels(method="GET", path="/trigger-error", status="500").inc()
    return Response(
        content='{"error":"Simulated internal server error"}',
        status_code=500,
        media_type="application/json",
    )


@app.get("/trigger-oom")
async def trigger_oom() -> dict[str, str]:
    """Allocate memory until Kubernetes kills the container (OOMKilled)."""
    logger.warning("Triggering OOM allocation loop")
    while True:
        _oom_chunks.append(bytearray(16 * 1024 * 1024))
