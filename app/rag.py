from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groq import Groq
from groq import AuthenticationError as GroqAuthenticationError
from pageindex import PageIndexClient

from .config import Settings

logger = logging.getLogger("vectorless_rag")


class RagConfigurationError(RuntimeError):
    """Raised when required service credentials are missing."""


class RagAuthenticationError(RuntimeError):
    """Raised when an upstream AI provider rejects configured credentials."""


@dataclass
class RagResult:
    answer: str
    thinking: str
    node_ids: list[str]
    sections: list[dict[str, Any]]


class VectorlessRagService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._trees: dict[str, list[dict[str, Any]]] = {}
        self._pageindex = None
        self._groq = None

    @property
    def pageindex(self) -> PageIndexClient:
        if not self.settings.pageindex_api_key:
            raise RagConfigurationError("PAGEINDEX_API_KEY is not configured.")
        if self._pageindex is None:
            self._pageindex = PageIndexClient(api_key=self.settings.pageindex_api_key)
        return self._pageindex

    @property
    def groq(self) -> Groq:
        if not self.settings.groq_api_key:
            raise RagConfigurationError("GROQ_API_KEY is not configured.")
        if self._groq is None:
            self._groq = Groq(api_key=self.settings.groq_api_key)
        return self._groq

    def upload_document(self, pdf_path: Path) -> dict[str, Any]:
        result = self.pageindex.submit_document(str(pdf_path))
        doc_id = result["doc_id"]
        return {"doc_id": doc_id, "raw": result}

    def get_tree(self, doc_id: str, refresh: bool = False) -> list[dict[str, Any]]:
        if not refresh and doc_id in self._trees:
            return self._trees[doc_id]

        tree: list[dict[str, Any]] = []
        for attempt in range(1, 7):
            tree_result = self.pageindex.get_tree(doc_id, node_summary=True)
            tree = tree_result.get("result", [])
            if tree:
                break
            logger.info("PageIndex tree empty for doc_id=%s attempt=%s", doc_id, attempt)
            time.sleep(2)

        self._trees[doc_id] = tree
        return tree

    def answer(self, query: str, doc_id: str) -> RagResult:
        tree = self.get_tree(doc_id)
        if not tree:
            return RagResult(
                answer="The document tree is not ready yet. Wait a few seconds and ask again.",
                thinking="PageIndex returned an empty tree for this document.",
                node_ids=[],
                sections=[],
            )

        search_result = self._llm_tree_search(query, tree)
        node_ids = search_result.get("node_list", [])
        nodes = self._find_nodes_by_ids(tree, node_ids)
        thinking = search_result.get("thinking", "")

        if not nodes:
            nodes = self._keyword_fallback(query, tree)
            node_ids = [node.get("node_id") for node in nodes if node.get("node_id")]
            fallback_note = "Fallback keyword retrieval was used because the LLM did not return matching node IDs."
            thinking = f"{thinking}\n\n{fallback_note}".strip()

        logger.info(
            "RAG retrieval doc_id=%s query=%r selected_node_ids=%s matched_sections=%s",
            doc_id,
            query,
            node_ids,
            [node.get("title") for node in nodes],
        )
        answer = self._generate_answer(query, nodes)

        return RagResult(
            answer=answer,
            thinking=thinking,
            node_ids=node_ids,
            sections=[
                {
                    "node_id": node.get("node_id"),
                    "title": node.get("title"),
                    "page_index": node.get("page_index"),
                }
                for node in nodes
            ],
        )

    def check_llm_credentials(self) -> dict[str, str]:
        try:
            self.groq.models.list()
        except GroqAuthenticationError as exc:
            raise RagAuthenticationError(
                "GROQ_API_KEY is invalid. Create a new key in the Groq Console and update .env."
            ) from exc
        return {"status": "ok", "provider": "groq"}

    def _llm_tree_search(self, query: str, tree: list[dict[str, Any]]) -> dict[str, Any]:
        compressed_tree = self._compress_tree(tree)
        prompt = f"""You are a retrieval planner for a PageIndex document tree.

Select the smallest useful set of exact node_id values that can answer the user query.
Only use node_id values present in the document tree. Prefer sections with useful summary or text.

User query:
{query}

Document tree:
{json.dumps(compressed_tree, indent=2)}

Reply only as valid JSON:
{{
  "thinking": "brief reason for the selected sections",
  "node_list": ["node_id1", "node_id2"]
}}"""

        try:
            response = self.groq.chat.completions.create(
                model=self.settings.groq_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
        except GroqAuthenticationError as exc:
            raise RagAuthenticationError(
                "GROQ_API_KEY is invalid. Create a new key in the Groq Console and update .env."
            ) from exc
        content = response.choices[0].message.content or "{}"
        return json.loads(content)

    def _generate_answer(self, query: str, nodes: list[dict[str, Any]]) -> str:
        if not nodes:
            return "No relevant sections were found in the document."

        context = "\n\n".join(
            f"Section: {node.get('title', 'Untitled')} | Page: {node.get('page_index', 'N/A')}\n"
            f"{self._node_text(node)}"
            for node in nodes
        )

        prompt = f"""Answer the user question using only the provided document context.
If the context is insufficient, say what is missing. Cite section titles and page numbers.

Question:
{query}

Context:
{context}

Answer:"""

        try:
            response = self.groq.chat.completions.create(
                model=self.settings.groq_model,
                messages=[{"role": "user", "content": prompt}],
            )
        except GroqAuthenticationError as exc:
            raise RagAuthenticationError(
                "GROQ_API_KEY is invalid. Create a new key in the Groq Console and update .env."
            ) from exc
        return response.choices[0].message.content or ""

    def _keyword_fallback(
        self, query: str, tree: list[dict[str, Any]], limit: int = 5
    ) -> list[dict[str, Any]]:
        query_terms = self._tokenize(query)
        if not query_terms:
            return self._flatten_nodes(tree)[: min(limit, len(tree))]

        scored: list[tuple[int, dict[str, Any]]] = []
        for node in self._flatten_nodes(tree):
            haystack = f"{node.get('title', '')} {self._node_text(node)}".lower()
            score = sum(1 for term in query_terms if term in haystack)
            if score:
                scored.append((score, node))

        scored.sort(key=lambda item: item[0], reverse=True)
        if scored:
            return [node for _, node in scored[:limit]]

        flattened = self._flatten_nodes(tree)
        return flattened[: min(limit, len(flattened))]

    def _flatten_nodes(self, nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        flattened: list[dict[str, Any]] = []
        for node in nodes:
            flattened.append(node)
            children = node.get("nodes") or []
            if children:
                flattened.extend(self._flatten_nodes(children))
        return flattened

    def _node_text(self, node: dict[str, Any]) -> str:
        return node.get("text") or node.get("summary") or node.get("prefix_summary") or ""

    def _tokenize(self, text: str) -> set[str]:
        stop_words = {
            "a",
            "an",
            "and",
            "are",
            "as",
            "in",
            "is",
            "of",
            "on",
            "or",
            "the",
            "to",
            "what",
            "which",
        }
        return {
            token
            for token in re.findall(r"[a-zA-Z0-9]+", text.lower())
            if len(token) > 2 and token not in stop_words
        }

    def _compress_tree(self, nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        compressed = []
        for node in nodes:
            entry: dict[str, Any] = {
                "node_id": node.get("node_id"),
                "title": node.get("title"),
                "page_index": node.get("page_index"),
                "summary": node.get("summary") or node.get("prefix_summary", ""),
            }
            children = node.get("nodes") or []
            if children:
                entry["nodes"] = self._compress_tree(children)
            compressed.append(entry)
        return compressed

    def _find_nodes_by_ids(
        self, tree: list[dict[str, Any]], target_ids: list[str]
    ) -> list[dict[str, Any]]:
        targets = set(target_ids)
        found: list[dict[str, Any]] = []

        for node in tree:
            if node.get("node_id") in targets:
                found.append(node)
            children = node.get("nodes") or []
            if children:
                found.extend(self._find_nodes_by_ids(children, target_ids))

        return found
