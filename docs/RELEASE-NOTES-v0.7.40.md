# ORAIflow v0.7.40

## FastAPI / OpenTelemetry startup compatibility

- Disabled FastAPI's native OpenTelemetry log signal in the API, Agent Runtime and MCP applications. ORAIflow's structured Python logs and Policy Monitor decision events remain enabled.
- Raised the supported FastAPI minimum to 0.142, the first release line with the native telemetry configuration used here. The upper bound remains open (`<1`); no OpenTelemetry version pin or committed `uv.lock` was introduced.
- Added regression checks ensuring every production FastAPI application explicitly disables the incompatible native log signal.

This addresses the startup failure observed with FastAPI 0.165.1 and OpenTelemetry API 1.46.0, where FastAPI passed positional arguments to the now keyword-only OpenTelemetry `get_logger()` API.
