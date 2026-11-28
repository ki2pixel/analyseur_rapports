"""Minimal, XSS-safe Markdown-to-HTML renderer for internal documentation."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from markupsafe import Markup, escape

_HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
_FENCE_RE = re.compile(r"^```([A-Za-z0-9_-]*)\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
_UL_RE = re.compile(r"^(\s*)[-*]\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)\d+\.\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`)" r"|(\[[^\]]+\]\([^)]+\))" r"|(\*\*[^*]+\*\*)" r"|(\*[^*\s][^*]*\*)"
)


def _slugify(text: str, seen: set[str]) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-") or "section"
    candidate = slug
    idx = 2
    while candidate in seen:
        candidate = f"{slug}-{idx}"
        idx += 1
    seen.add(candidate)
    return candidate


def _is_safe_url(url: str) -> bool:
    stripped = url.strip()
    if stripped.startswith(("#", "/")):
        return True
    lower = stripped.lower()
    return lower.startswith(("http://", "https://"))


def _render_inline(text: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(text):
        if match.start() > pos:
            parts.append(str(escape(text[pos : match.start()])))
        token = match.group(0)
        if token.startswith("`") and token.endswith("`"):
            parts.append(f"<code>{escape(token[1:-1])}</code>")
        elif token.startswith("["):
            close_bracket = token.index("](")
            label = token[1:close_bracket]
            href = token[close_bracket + 2 : -1].strip()
            if _is_safe_url(href):
                parts.append(f'<a href="{escape(href)}">{_render_inline(label)}</a>')
            else:
                parts.append(_render_inline(label))
        elif token.startswith("**") and token.endswith("**"):
            parts.append(f"<strong>{_render_inline(token[2:-2])}</strong>")
        elif token.startswith("*") and token.endswith("*"):
            parts.append(f"<em>{_render_inline(token[1:-1])}</em>")
        pos = match.end()
    if pos < len(text):
        parts.append(str(escape(text[pos:])))
    return "".join(parts)


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _parse_list(lines: list[str], start: int, base_indent: int) -> tuple[str, int]:
    first = lines[start]
    is_ordered = bool(_OL_RE.match(first))
    tag = "ol" if is_ordered else "ul"
    items: list[tuple[list[str], bool]] = []
    all_tasks = True
    i = start

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            # Blank line ends list unless next non-blank line continues same indent list
            lookahead = i + 1
            while lookahead < len(lines) and not lines[lookahead].strip():
                lookahead += 1
            if lookahead >= len(lines):
                break
            next_line = lines[lookahead]
            next_match = _OL_RE.match(next_line) if is_ordered else _UL_RE.match(next_line)
            if next_match and len(next_match.group(1)) == base_indent:
                i = lookahead
                continue
            break

        m_ol = _OL_RE.match(line)
        m_ul = _UL_RE.match(line)
        m_same = m_ol if is_ordered else m_ul
        m_other = m_ul if is_ordered else m_ol

        if m_same and len(m_same.group(1)) == base_indent:
            item_text = m_same.group(2)
            task_match = _TASK_RE.match(item_text) if not is_ordered else None
            if task_match:
                checked = " checked" if task_match.group(1).lower() == "x" else ""
                rendered = (
                    '<label class="form-check d-flex align-items-start gap-2 mb-0">'
                    f'<input type="checkbox" class="form-check-input mt-1 flex-shrink-0"{checked}/>'
                    f"<span>{_render_inline(task_match.group(2))}</span>"
                    "</label>"
                )
                items.append(([rendered], True))
            else:
                all_tasks = False
                items.append(([_render_inline(item_text)], False))
            i += 1
            continue

        # Nested list inside current item
        nested_match = m_ol or m_ul
        if nested_match and len(nested_match.group(1)) > base_indent and items:
            nested_html, next_i = _parse_list(lines, i, len(nested_match.group(1)))
            items[-1][0].append(nested_html)
            i = next_i
            continue

        # Switching list type at same or lower indent terminates this list
        if m_other and len(m_other.group(1)) <= base_indent:
            break
        if m_same and len(m_same.group(1)) < base_indent:
            break

        # Indented continuation line for the current list item
        leading = len(line) - len(line.lstrip(" "))
        if leading > base_indent and items:
            if items[-1][1]:
                # Append into existing task span? Keep clean continuation text.
                items[-1][0].append(f" {_render_inline(line.strip())}")
            else:
                items[-1][0][0] = f"{items[-1][0][0]} {_render_inline(line.strip())}"
            i += 1
            continue

        break

    list_cls = ' class="list-unstyled guide-checklist"' if (not is_ordered and all_tasks) else ""
    body_parts: list[str] = []
    for chunks, is_task in items:
        li_cls = ' class="guide-task-item"' if is_task else ""
        body_parts.append(f"<li{li_cls}>{''.join(chunks)}</li>")
    return f"<{tag}{list_cls}>{''.join(body_parts)}</{tag}>", i


def render_markdown(text: str) -> tuple[Markup, list[dict[str, Any]]]:
    """Convert Markdown text into safe HTML Markup plus a list of h2 TOC entries."""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    toc: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence = _FENCE_RE.match(stripped)
        if fence:
            lang = fence.group(1) or "text"
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            escaped_code = escape("\n".join(code_lines))
            out.append(
                f'<pre class="guide-code"><code data-lang="{escape(lang)}">{escaped_code}</code></pre>'
            )
            continue

        # Heading
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            raw_title = heading.group(2).strip()
            slug = _slugify(raw_title, seen_slugs)
            if level == 2:
                toc.append({"id": slug, "title": raw_title})
            out.append(f'<h{level} id="{escape(slug)}">{_render_inline(raw_title)}</h{level}>')
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            joined = " ".join(part.strip() for part in quote_lines if part.strip())
            out.append(f'<blockquote class="guide-callout">{_render_inline(joined)}</blockquote>')
            continue

        # Pipe table
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            thead = "".join(f'<th scope="col">{_render_inline(cell)}</th>' for cell in headers)
            tbody_rows: list[str] = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                cells = "".join(
                    f"<td>{_render_inline(cell)}</td>" for cell in padded[: len(headers)]
                )
                tbody_rows.append(f"<tr>{cells}</tr>")
            out.append(
                '<div class="table-responsive border rounded my-4">'
                '<table class="table table-sm table-hover align-middle m-0">'
                f"<thead><tr>{thead}</tr></thead>"
                f"<tbody>{''.join(tbody_rows)}</tbody>"
                "</table></div>"
            )
            continue

        # List
        m_list = _OL_RE.match(line) or _UL_RE.match(line)
        if m_list:
            list_html, i = _parse_list(lines, i, len(m_list.group(1)))
            out.append(list_html)
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < len(lines):
            cur = lines[i]
            cur_stripped = cur.strip()
            if (
                not cur_stripped
                or _FENCE_RE.match(cur_stripped)
                or _HEADING_RE.match(cur)
                or cur_stripped.startswith(">")
                or _OL_RE.match(cur)
                or _UL_RE.match(cur)
                or ("|" in cur and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]))
            ):
                break
            para_lines.append(cur_stripped)
            i += 1
        out.append(f"<p>{_render_inline(' '.join(para_lines))}</p>")

    return Markup("\n".join(out)), toc
