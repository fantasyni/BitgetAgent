"""Extract Python strategy code from assistant chat responses.

Used by the Chat-First pipeline: LLM outputs strategy code directly in chat
(inside markdown fenced blocks or <strategy_code_proposal> XML tags), and the
system auto-detects, validates, saves, and backtests it.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# ── Heuristic: does this look like a complete NT strategy? ──

_STRATEGY_SIGNATURE_PATTERNS = [
    # Must have at least: class + Strategy + Config + on_bar/on_start
    re.compile(r"class\s+\w+.*Strategy.*:"),
    re.compile(r"class\s+\w+Config.*:"),
    re.compile(r"(?:from|import)\s+nautilus_trader"),
    re.compile(r"def\s+on_bar\b"),
]


def looks_like_strategy_code(text: str) -> bool:
    """Return True if *text* appears to be a complete NautilusTrader strategy."""
    if not text or len(text) < 200:
        return False
    score = sum(1 for p in _STRATEGY_SIGNATURE_PATTERNS if p.search(text))
    return score >= 3


# ── XML extraction (existing <strategy_code_proposal> tags) ──

def _extract_from_xml(content: str) -> str | None:
    """Extract strategy code from <strategy_code_proposal><code>...</code> tags."""
    # Try regex extraction first (more tolerant of invalid XML)
    m = re.search(
        r"<strategy_code_proposal>.*?<code>\s*(.*?)\s*</code>.*?</strategy_code_proposal>",
        content,
        re.DOTALL | re.IGNORECASE,
    )
    if m:
        code = m.group(1).strip()
        if looks_like_strategy_code(code):
            logger.info("Extracted strategy code from <strategy_code_proposal> XML")
            return code

    # Try with just <code>...</code> inside the proposal
    m = re.search(
        r"<code>\s*(.*?)\s*</code>",
        content,
        re.DOTALL,
    )
    if m:
        code = m.group(1).strip()
        if looks_like_strategy_code(code):
            logger.info("Extracted strategy code from <code> tags")
            return code

    return None


# ── Markdown fenced code block extraction ──

def _extract_fenced_python_blocks(content: str) -> list[str]:
    """Extract all ```python code blocks from markdown content."""
    blocks: list[str] = []
    for m in re.finditer(r"```python\s*\n(.*?)```", content, re.DOTALL | re.IGNORECASE):
        block = m.group(1).strip()
        if block:
            blocks.append(block)
    # Also try ``` (no language tag) if we got nothing
    if not blocks:
        for m in re.finditer(r"```\s*\n(.*?)```", content, re.DOTALL):
            block = m.group(1).strip()
            if block and looks_like_strategy_code(block):
                blocks.append(block)
    return blocks


# ── Heuristic: extract Python code from mixed text ──

def _extract_heuristic_code(content: str) -> str | None:
    """Extract code from a response that mixes explanation with un-fenced Python.

    Looks for lines that start with imports or class definitions and collects
    them until the indentation drops back to zero without a continuation."""
    lines = content.split("\n")
    code_lines: list[str] = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if not in_code:
            # Detect start of code: import, class def, or decorator
            if (stripped.startswith(("from ", "import ", "class ", "def ", "@", "#!"))
                and not stripped.startswith(("#", "//", "<!--"))):
                # Don't start on a comment-only line that isn't code
                if stripped.startswith("#") and "nautilus" not in stripped.lower():
                    continue
                in_code = True
                code_lines.append(line)
        else:
            # Continue collecting code until a blank line that looks like separation
            # or a markdown header / non-code pattern
            if stripped == "":
                code_lines.append(line)
                continue
            if stripped.startswith(("```", "---", "===", "**", "##", "> ", "- ", "* ")):
                if not stripped.startswith("- ") or len(stripped) < 3:
                    continue
            code_lines.append(line)

    if code_lines:
        code = "\n".join(code_lines).strip()
        if looks_like_strategy_code(code):
            logger.info("Extracted strategy code via heuristic from mixed response")
            return code
    return None


# ── Public API ──

def extract_strategy_code_from_response(content: str) -> str | None:
    """Extract full Python strategy code from an assistant response.

    Tries multiple extraction strategies in priority order:
    1. Parse ``<strategy_code_proposal>`` XML tags
    2. Extract `` ```python `` fenced code blocks that look like strategy code
    3. Heuristic extraction from mixed markdown + Python responses

    Returns the code string, or None if nothing found.
    """
    if not content or not isinstance(content, str):
        return None

    # 1. XML proposal tags
    code = _extract_from_xml(content)
    if code:
        return code

    # 2. Fenced Python blocks
    blocks = _extract_fenced_python_blocks(content)
    for block in blocks:
        if looks_like_strategy_code(block):
            logger.info("Extracted strategy code from fenced Python block", length=len(block))
            return block

    # 3. Heuristic extraction
    code = _extract_heuristic_code(content)
    if code:
        return code

    return None


def extract_and_validate(content: str) -> tuple[str | None, str | None]:
    """Extract and validate strategy code from a response.

    Returns ``(code, error)`` — one will be None.
    If *code* is returned, it has passed basic structural validation.
    If *error* is returned, the code could not be extracted or validated.
    """
    code = extract_strategy_code_from_response(content)
    if not code:
        return None, "No strategy code found in response"

    # Validate structure
    try:
        import ast
        ast.parse(code)
    except SyntaxError as e:
        return None, f"Python syntax error: {e}"

    if not looks_like_strategy_code(code):
        return None, (
            "Code does not look like a valid NautilusTrader strategy. "
            "Make sure it includes: StrategyConfig subclass, Strategy subclass, "
            "on_bar method, and nautilus_trader imports."
        )

    return code, None
