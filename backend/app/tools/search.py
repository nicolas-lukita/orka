from __future__ import annotations

import logging
import json
import httpx
from duckduckgo_search import DDGS

from app.tools.base import BaseTool, ToolResult
from app.config import settings

logger = logging.getLogger(__name__)


class SearchTool(BaseTool):
    name = "web_search"
    description = "Search the web for current information. Returns titles, URLs, and snippets."
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (default 5)",
            },
        },
        "required": ["query"],
    }

    async def execute(self, query: str, max_results: int = 5, **kwargs) -> ToolResult:
        try:
            results = await self._search_ddg(query, max_results)
            if results:
                return ToolResult(content=self._format_results(results))
        except Exception as e:
            logger.warning("DuckDuckGo search failed: %s", e)

        if settings.BRAVE_API_KEY:
            try:
                results = await self._search_brave(query, max_results)
                if results:
                    return ToolResult(content=self._format_results(results))
            except Exception as e:
                logger.warning("Brave search also failed: %s", e)

        return ToolResult(
            content="Search failed: could not retrieve results from any provider.",
            success=False,
        )

    async def _search_ddg(self, query: str, max_results: int) -> list[dict]:
        ddgs = DDGS()
        results = ddgs.text(query, max_results=max_results)
        return [
            {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            for r in results
        ]

    async def _search_brave(self, query: str, max_results: int) -> list[dict]:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "count": max_results},
                headers={
                    "X-Subscription-Token": settings.BRAVE_API_KEY,
                    "Accept": "application/json",
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            data = resp.json()

        results = []
        for r in data.get("web", {}).get("results", []):
            results.append({
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("description", ""),
            })
        return results

    def _format_results(self, results: list[dict]) -> str:
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(f"[{i}] {r['title']}")
            lines.append(f"    URL: {r['url']}")
            lines.append(f"    {r['snippet']}")
            lines.append("")
        return "\n".join(lines)
