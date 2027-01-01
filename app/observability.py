"""Observabilité : métriques, logs structurés et traces de chaque requête."""
import json
import logging
import os
import sys
import time

from fastapi import FastAPI, Request
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram, make_asgi_app

# Métriques : des compteurs que Prometheus vient lire sur /metrics
REQUESTS = Counter("http_requests_total", "Nombre de requêtes", ["method", "path", "status"])
DURATION = Histogram("http_request_duration_seconds", "Temps de réponse", ["path"])
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
VERDICTS = Counter("verdicts_total", "Nombre d'analyses par verdict", ["verdict"])

# Logs : une ligne JSON par requête
logger = logging.getLogger("arnaque")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler(sys.stdout))

# Traces : envoyées à Jaeger seulement si son adresse est configurée
provider = TracerProvider(resource=Resource.create({"service.name": "arnaque-ou-pas"}))
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
tracer = provider.get_tracer("arnaque")


def setup(app: FastAPI) -> None:
    app.mount("/metrics", make_asgi_app())

    @app.middleware("http")
    async def observe(request: Request, call_next):
        if request.url.path in ("/metrics", "/metrics/"):
            return await call_next(request)  # les lectures de Prometheus ne comptent pas
        start, status, error = time.perf_counter(), 500, None
        with tracer.start_as_current_span(f"{request.method} {request.url.path}") as span:
            try:
                response = await call_next(request)
                status = response.status_code
                response.headers["X-Content-Type-Options"] = "nosniff"
                response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
                return response
            except Exception as exc:
                error = type(exc).__name__
                raise
            finally:
                seconds = time.perf_counter() - start
                # Le modèle de route évite de créer une métrique par adresse inconnue
                path = getattr(request.scope.get("route"), "path", "autre")
                method = request.method if request.method in METHODS else "AUTRE"
                REQUESTS.labels(method, path, status).inc()
                DURATION.labels(path).observe(seconds)
                span.set_attribute("http.response.status_code", status)
                # Jamais le texte du message : il est privé
                log = {"level": "ERROR" if status >= 500 else "INFO", "method": request.method,
                       "path": path, "status": status, "duration_ms": round(seconds * 1000, 2),
                       "trace_id": trace.format_trace_id(span.get_span_context().trace_id)}
                logger.info(json.dumps(log | ({"error": error} if error else {})))
