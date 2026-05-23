"""
src/shared/search.py
Tavily web search tool with a per-run call-count guardrail.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from tavily import AsyncTavilyClient

from src.shared.config import settings
from src.shared.logger import get_logger

log = get_logger(__name__)

_client = AsyncTavilyClient(api_key=settings.tavily_api_key)


@dataclass
class SearchTool:
    """
    Stateful search tool that enforces a max call limit per run.
    Instantiate one per pipeline run so the counter resets properly.
    """

    max_calls: int = field(default_factory=lambda: settings.max_search_calls)
    _call_count: int = field(default=0, init=False, repr=False)

    async def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        search_depth: str = "basic",
    ) -> list[dict]:
        """
        Execute a Tavily search.
        Returns a list of result dicts: {title, url, content, score}.
        """
        if self._call_count >= self.max_calls:
            log.warning(
                f"Search call limit reached ({self.max_calls}) — skipping query: {query!r}"
            )
            return []

        self._call_count += 1
        log.debug(
            f"[bold]Tool call:[/bold] web_search({query!r}) "
            f"[{self._call_count}/{self.max_calls}]"
        )

        try:
            response = await _client.search(
                query=query,
                max_results=max_results,
                search_depth=search_depth,
            )
            results = response.get("results", [])
            log.debug(
                f"Search returned {len(results)} results, "
                f"top: {results[0]['url'] if results else 'none'}"
            )
            return results
        except Exception as exc:
            log.warning(f"Search failed for {query!r}: {exc}")
            return []  # graceful degradation — caller gets empty list

    def results_to_text(self, results: list[dict], max_chars: int = 3000) -> str:
        """Format search results as a compact string for LLM consumption."""
        lines: list[str] = []
        total = 0
        for r in results:
            snippet = f"[{r.get('title', 'No title')}]({r.get('url', '')})\n{r.get('content', '')}"
            if total + len(snippet) > max_chars:
                break
            lines.append(snippet)
            total += len(snippet)
        return "\n\n---\n\n".join(lines)