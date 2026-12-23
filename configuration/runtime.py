"""Logging, and where the app's traces and counts go."""

from dataclasses import dataclass

from cayu.observability import EventSink, OpenTelemetryEventSink


@dataclass(frozen=True, slots=True)
class RuntimeOptions:
    enable_logging: bool
    event_sinks: tuple[EventSink, ...]


def build_runtime_options() -> RuntimeOptions:
    """Traces and counts are exported over OTLP when OTEL_EXPORTER_OTLP_ENDPOINT is set."""

    sink = OpenTelemetryEventSink.from_environment()
    return RuntimeOptions(enable_logging=True, event_sinks=() if sink is None else (sink,))
