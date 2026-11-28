"""Typed errors shared by capability adapters and transport clients."""

from __future__ import annotations


class MCPToolExecutionError(RuntimeError):
    """An MCP server dispatched a tool and returned an application-level error."""

    def __init__(self, tool_name: str):
        self.tool_name = str(tool_name)
        super().__init__(f"MCP tool execution failed: {self.tool_name}")
