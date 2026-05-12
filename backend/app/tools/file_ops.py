from __future__ import annotations

import os
import logging

from app.tools.base import BaseTool, ToolResult
from app.config import settings

logger = logging.getLogger(__name__)


def _safe_path(requested: str) -> str | None:
    workspace = os.path.abspath(settings.WORKSPACE_DIR)
    os.makedirs(workspace, exist_ok=True)
    full = os.path.abspath(os.path.join(workspace, requested))
    if not full.startswith(workspace):
        return None
    return full


class ReadFileTool(BaseTool):
    name = "read_file"
    description = "Read the contents of a file in the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative path to the file within the workspace",
            },
        },
        "required": ["path"],
    }

    async def execute(self, path: str, **kwargs) -> ToolResult:
        safe = _safe_path(path)
        if safe is None:
            return ToolResult(content="Error: path escapes workspace directory", success=False)
        if not os.path.isfile(safe):
            return ToolResult(content=f"Error: file not found: {path}", success=False)
        try:
            with open(safe, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            if len(content) > 50000:
                content = content[:50000] + "\n\n[... truncated at 50000 characters ...]"
            return ToolResult(content=content)
        except Exception as e:
            return ToolResult(content=f"Error reading file: {e}", success=False)


class WriteFileTool(BaseTool):
    name = "write_file"
    description = "Write content to a file in the workspace. Creates directories as needed."
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative path to the file within the workspace",
            },
            "content": {
                "type": "string",
                "description": "The content to write to the file",
            },
        },
        "required": ["path", "content"],
    }

    async def execute(self, path: str, content: str, **kwargs) -> ToolResult:
        safe = _safe_path(path)
        if safe is None:
            return ToolResult(content="Error: path escapes workspace directory", success=False)
        try:
            os.makedirs(os.path.dirname(safe), exist_ok=True)
            with open(safe, "w", encoding="utf-8") as f:
                f.write(content)
            return ToolResult(content=f"Successfully wrote {len(content)} characters to {path}")
        except Exception as e:
            return ToolResult(content=f"Error writing file: {e}", success=False)


class ListDirectoryTool(BaseTool):
    name = "list_directory"
    description = "List files and directories in the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative path to the directory within the workspace (default: root)",
            },
        },
        "required": [],
    }

    async def execute(self, path: str = ".", **kwargs) -> ToolResult:
        safe = _safe_path(path)
        if safe is None:
            return ToolResult(content="Error: path escapes workspace directory", success=False)
        if not os.path.isdir(safe):
            return ToolResult(content=f"Error: directory not found: {path}", success=False)
        try:
            entries = []
            for entry in sorted(os.listdir(safe)):
                full = os.path.join(safe, entry)
                kind = "dir" if os.path.isdir(full) else "file"
                size = os.path.getsize(full) if os.path.isfile(full) else 0
                entries.append(f"  [{kind}] {entry}" + (f" ({size} bytes)" if kind == "file" else ""))
            if not entries:
                return ToolResult(content=f"Directory '{path}' is empty.")
            return ToolResult(content=f"Contents of '{path}':\n" + "\n".join(entries))
        except Exception as e:
            return ToolResult(content=f"Error listing directory: {e}", success=False)
