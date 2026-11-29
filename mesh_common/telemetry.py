"""OpenTelemetry for the mesh: one call per service, spans go to Phoenix (or any OTLP/HTTP collector).

Set MESH_TRACE_ENDPOINT (for example http://phoenix:6006). Without it nothing is exported (the small profile).
We do not use OTEL_EXPORTER_OTLP_ENDPOINT: with that set, adk web also exports metrics and logs, and Phoenix
answers 405 to metrics.

traceparent travels on every hop:
- httpx clients (A2A calls) are instrumented, so they send the caller's traceparent;
- ASGI servers (the A2A server, the MCP server) are wrapped, so they continue it;
- the MCP client uses its own HTTP stack, so fx_agent adds traceparent in its header provider (trace_headers()).
"""
import logging
import os

from opentelemetry import propagate, trace
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

log = logging.getLogger("mesh.telemetry")
_done = False
# about 65 a2a.server.events spans per request are bookkeeping, not work; drop them (MESH_TRACE_DROP= keeps them)
DROP = tuple(p for p in os.getenv("MESH_TRACE_DROP", "a2a.server.events").split(",") if p)


class _DropNoise(SpanExporter):
    def __init__(self, inner: SpanExporter):
        self.inner = inner

    def export(self, spans):
        keep = [s for s in spans if not (DROP and s.name.startswith(DROP))]
        return self.inner.export(keep) if keep else SpanExportResult.SUCCESS

    def shutdown(self):
        self.inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self.inner.force_flush(timeout_millis)


def setup(service_name: str) -> None:
    """Send this process's spans to the OTLP endpoint and instrument httpx clients."""
    global _done
    if _done:
        return
    _done = True
    endpoint = os.getenv("MESH_TRACE_ENDPOINT")
    if os.getenv("MESH_PLATFORM", "local").lower() == "cloud":
        # Agent Runtime exports the spans to Cloud Trace itself; we only make sure traceparent travels on A2A
        _instrument_httpx()
        return
    if not endpoint:
        log.info("tracing off (MESH_TRACE_ENDPOINT is empty)")
        return
    # imported here: the managed path has no OTLP collector and does not need the exporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    processor = BatchSpanProcessor(_DropNoise(OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces")))
    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):
        # adk web installs its own provider (for its Traces tab); add our exporter to it
        current.add_span_processor(processor)
        log.info("tracing: exporter added to the existing provider -> %s", endpoint)
    else:
        provider = TracerProvider(resource=Resource.create({
            "service.name": service_name,
            "openinference.project.name": os.getenv("PHOENIX_PROJECT", "agent-mesh"),
        }))
        provider.add_span_processor(processor)
        trace.set_tracer_provider(provider)
        log.info("tracing: %s -> %s", service_name, endpoint)
    _instrument_httpx()


def _instrument_httpx() -> None:
    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()  # injects traceparent on every httpx request
    except Exception as exc:  # pragma: no cover
        log.warning("httpx instrumentation not active: %s", exc)


def trace_headers() -> dict[str, str]:
    """The W3C traceparent (and tracestate) of the current span, for clients we cannot instrument."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


def asgi(app):
    """Wrap an ASGI app so an incoming traceparent continues the caller's trace."""
    if not os.getenv("MESH_TRACE_ENDPOINT"):
        return app
    from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware

    return OpenTelemetryMiddleware(app, exclude_spans=["receive", "send"])
