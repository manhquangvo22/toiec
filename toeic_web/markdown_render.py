"""Pure Python 3.12 standard-library Markdown-to-HTML renderer for the TOEIC Web App.

Security & rendering guarantees:
- Raw text is always HTML-escaped before any inline formatting is applied.
- Inline code spans are protected from emphasis/link parsing.
- Markdown links only allow safe URLs (``http://``, ``https://``, ``#`` anchors,
  or relative paths); dangerous schemes such as ``javascript:``, ``vbscript:``,
  ``data:``, or protocol-relative ``//`` URLs are strictly rejected.
- Block renderer supports ATX headings (with unique slug IDs and h2/h3 TOC),
  fenced code blocks, GFM tables (wrapped in ``<div class="table-wrap">``),
  nested blockquotes (``<blockquote class="passage-quote">`` with embedded
  tables, lists, headings, and passage line-break preservation), nested
  unordered/ordered lists (including indented sub-lists and blockquotes),
  horizontal rules, and paragraphs.
"""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

# Inline regexes (applied after html.escape)
_DOUBLE_CODE_RE = re.compile(r"``(.+?)``")
_SINGLE_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_RE = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+(?:\([^()]*\)[^()\s]*)*)\)")
_BOLD_ITALIC_RE = re.compile(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*")
_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")

# Block-level regexes
_FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})([A-Za-z0-9_+-]*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s*(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})\s*$")
_BLOCKQUOTE_RE = re.compile(r"^\s*> ?(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
_TABLE_SINGLE_COL_SEP_RE = re.compile(r"^\s*\|\s*:?-{3,}:?\s*\|\s*$")
_UL_ITEM_RE = re.compile(r"^([ \t]*)[-*+]\s+(.*)$")
_OL_ITEM_RE = re.compile(r"^([ \t]*)(\d+)[.)]\s+(.*)$")

# Control characters to strip during URL scheme validation
_CTRL_WS_RE = re.compile(r"[\x00-\x20\x7f]+")

# Placeholder prefix using Private Use Area characters (never present in normal text)
_PH_CODE_FMT = "\ue000IC{idx}\ue001"
_PH_LINK_FMT = "\ue000LK{idx}\ue001"
_PH_CODE_RE = re.compile(r"\ue000IC(\d+)\ue001")
_PH_LINK_RE = re.compile(r"\ue000LK(\d+)\ue001")


def _is_safe_url(escaped_url: str) -> tuple[bool, bool]:
    """Validate an HTML-escaped URL for safe ``href`` emission.

    Returns:
        ``(is_safe, is_external)`` where ``is_external`` is True for
        ``http://`` and ``https://`` URLs.
    """
    decoded = html.unescape(escaped_url).strip()
    if not decoded:
        return False, False

    # Reject protocol-relative URLs like //evil.example/x
    if decoded.startswith("//"):
        return False, False

    # Strip embedded control characters / whitespace when checking for schemes
    compact = _CTRL_WS_RE.sub("", decoded)
    if not compact:
        return False, False

    # Locate scheme delimiter ':' before any path/query/fragment delimiter
    first_delim = len(compact)
    for ch in ("/", "?", "#"):
        pos = compact.find(ch)
        if pos != -1 and pos < first_delim:
            first_delim = pos

    colon_pos = compact.find(":")
    if colon_pos != -1 and colon_pos < first_delim:
        scheme = compact[:colon_pos].lower()
        if scheme in ("http", "https"):
            return True, True
        return False, False

    # No scheme before '/', '?', '#' -> fragment (#...) or relative/root path
    return True, False


def _apply_emphasis(text: str) -> str:
    """Apply bold+italic, bold, and italic inline tags to already-escaped text."""
    text = _BOLD_ITALIC_RE.sub(r"<strong><em>\1</em></strong>", text)
    text = _BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = _ITALIC_RE.sub(r"<em>\1</em>", text)
    return text


def render_inline(text: str) -> str:
    """Render Markdown inline syntax to safe HTML.

    HTML-escapes raw input first, then converts inline code (`` `...` ``),
    Markdown links ``[label](url)`` (allowing only ``http://``, ``https://``,
    ``#``, or relative paths and rejecting ``javascript:`` / other unsafe
    schemes), bold (``**...**``), and italic (``*...*``).

    Args:
        text: Raw Markdown inline text.

    Returns:
        Safe HTML string.
    """
    if not text:
        return ""

    escaped = html.escape(text, quote=True)

    # 1. Extract and protect inline code spans before links/emphasis
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return _PH_CODE_FMT.format(idx=idx)

    escaped = _DOUBLE_CODE_RE.sub(_stash_code, escaped)
    escaped = _SINGLE_CODE_RE.sub(_stash_code, escaped)

    # 2. Render Markdown links and stash rendered <a> tags so URLs are protected
    link_tokens: list[str] = []

    def _replace_link(match: re.Match[str]) -> str:
        raw_label = match.group(1)
        raw_url = match.group(2)
        rendered_label = _apply_emphasis(raw_label)
        is_safe, is_external = _is_safe_url(raw_url)
        idx = len(link_tokens)
        if not is_safe:
            # Strip unsafe link completely, preserving safe label text only
            link_tokens.append(rendered_label)
        elif is_external:
            link_tokens.append(
                f'<a href="{raw_url}" target="_blank" rel="noopener noreferrer">'
                f"{rendered_label}</a>"
            )
        else:
            link_tokens.append(f'<a href="{raw_url}">{rendered_label}</a>')
        return _PH_LINK_FMT.format(idx=idx)

    escaped = _LINK_RE.sub(_replace_link, escaped)

    # 3. Apply emphasis to remaining text
    escaped = _apply_emphasis(escaped)

    # 4. Restore stashed links, then stashed inline code spans
    if link_tokens:
        escaped = _PH_LINK_RE.sub(lambda m: link_tokens[int(m.group(1))], escaped)
    if code_tokens:
        escaped = _PH_CODE_RE.sub(lambda m: code_tokens[int(m.group(1))], escaped)

    return escaped


def _strip_markdown_inline(text: str) -> str:
    """Strip inline Markdown markers to obtain plain readable heading text."""
    cleaned = _LINK_RE.sub(r"\1", text)
    cleaned = _DOUBLE_CODE_RE.sub(r"\1", cleaned)
    cleaned = _SINGLE_CODE_RE.sub(r"\1", cleaned)
    cleaned = cleaned.replace("***", "").replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _unique_slug(text: str, used_slugs: dict[str, int]) -> str:
    """Generate a URL-friendly unique slug ID for any heading (Unicode/Vietnamese-safe)."""
    normalized = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", normalized)
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    base = re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")
    if not base:
        base = "section"

    count = used_slugs.get(base, 0) + 1
    used_slugs[base] = count
    return base if count == 1 else f"{base}-{count}"


def _indent_width(prefix: str) -> int:
    """Compute column indentation width (tabs expanded to 4 spaces)."""
    return len(prefix.replace("\t", "    "))


def _split_table_row(line: str) -> list[str]:
    """Split a GFM table row into cell strings, respecting ``\\|`` and inline code."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
            i += 1
            continue
        if ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _parse_table_alignments(sep_line: str) -> list[str | None]:
    """Parse GFM separator row alignment markers (left/center/right/None)."""
    raw_cells = _split_table_row(sep_line)
    aligns: list[str | None] = []
    for cell in raw_cells:
        c = cell.strip()
        left = c.startswith(":")
        right = c.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        elif left:
            aligns.append("left")
        else:
            aligns.append(None)
    return aligns


def _is_table_start(lines: list[str], idx: int) -> bool:
    """Return True if ``lines[idx]`` and ``lines[idx + 1]`` begin a GFM table."""
    if idx + 1 >= len(lines):
        return False
    hdr = lines[idx].strip()
    sep = lines[idx + 1].strip()
    if "|" not in hdr:
        return False
    return bool(_TABLE_SEP_RE.match(sep) or _TABLE_SINGLE_COL_SEP_RE.match(sep))


def _render_table(lines: list[str], start_idx: int) -> tuple[str, int]:
    """Parse and render a GFM table starting at ``start_idx``."""
    header_cells = _split_table_row(lines[start_idx])
    aligns = _parse_table_alignments(lines[start_idx + 1])
    col_count = len(header_cells)
    while len(aligns) < col_count:
        aligns.append(None)

    def _align_attr(col_idx: int) -> str:
        al = aligns[col_idx] if col_idx < len(aligns) else None
        return f' style="text-align: {al}"' if al else ""

    thead_cells = "".join(
        f"<th{_align_attr(ci)}>{render_inline(cell)}</th>"
        for ci, cell in enumerate(header_cells)
    )

    body_rows: list[str] = []
    i = start_idx + 2
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if (
            not stripped
            or "|" not in stripped
            or _HEADING_RE.match(raw)
            or _FENCE_OPEN_RE.match(raw)
            or _BLOCKQUOTE_RE.match(raw)
            or _HR_RE.match(raw)
        ):
            break
        row_cells = _split_table_row(raw)
        if len(row_cells) < col_count:
            row_cells.extend([""] * (col_count - len(row_cells)))
        elif len(row_cells) > col_count:
            row_cells = row_cells[:col_count]
        tds = "".join(
            f"<td{_align_attr(ci)}>{render_inline(cell)}</td>"
            for ci, cell in enumerate(row_cells)
        )
        body_rows.append(f"<tr>{tds}</tr>")
        i += 1

    tbody = f"<tbody>{''.join(body_rows)}</tbody>" if body_rows else "<tbody></tbody>"
    table_html = (
        f'<div class="table-wrap"><table><thead><tr>{thead_cells}</tr></thead>'
        f"{tbody}</table></div>"
    )
    return table_html, i


def _is_list_item(line: str) -> tuple[str, int, str, int | None] | None:
    """Inspect a line for an unordered or ordered list marker.

    Returns:
        ``(kind, indent_width, content, ol_start)`` or ``None``.
    """
    m_ul = _UL_ITEM_RE.match(line)
    if m_ul:
        return ("ul", _indent_width(m_ul.group(1)), m_ul.group(2), None)
    m_ol = _OL_ITEM_RE.match(line)
    if m_ol:
        return ("ol", _indent_width(m_ol.group(1)), m_ol.group(3), int(m_ol.group(2)))
    return None


def _render_list(
    lines: list[str],
    start_idx: int,
    base_indent: int,
    kind: str,
    *,
    used_slugs: dict[str, int],
    toc: list[dict[str, Any]],
    collect_toc: bool,
) -> tuple[str, int]:
    """Recursively parse and render a Markdown unordered or ordered list."""
    items_html: list[str] = []
    ol_start_num: int | None = None
    i = start_idx
    n = len(lines)

    while i < n:
        # Allow a single blank line between list items if followed by another item at base_indent
        if not lines[i].strip():
            look = i + 1
            while look < n and not lines[look].strip():
                look += 1
            if look < n:
                nxt = _is_list_item(lines[look])
                if nxt and nxt[0] == kind and nxt[1] == base_indent:
                    i = look
                    continue
            break

        info = _is_list_item(lines[i])
        if info is None or info[0] != kind or info[1] != base_indent:
            break

        _, _, first_text, num = info
        if kind == "ol" and ol_start_num is None:
            ol_start_num = num
        i += 1

        # Collect item body: inline text + nested lists/blockquotes/fences
        inline_parts: list[str] = [first_text.rstrip()]
        nested_blocks: list[str] = []

        while i < n:
            raw = lines[i]
            if not raw.strip():
                # Peek ahead: if next non-blank line is indented deeper, keep it in this item
                look = i + 1
                while look < n and not lines[look].strip():
                    look += 1
                if look < n:
                    lead_spaces = _indent_width(raw[: len(raw) - len(raw.lstrip(" \t"))])
                    nxt_raw = lines[look]
                    nxt_indent = _indent_width(
                        nxt_raw[: len(nxt_raw) - len(nxt_raw.lstrip(" \t"))]
                    )
                    if nxt_indent > base_indent:
                        i = look
                        continue
                    _ = lead_spaces
                break

            cur_indent = _indent_width(raw[: len(raw) - len(raw.lstrip(" \t"))])
            cur_list = _is_list_item(raw)

            # Another list item at same or shallower indent ends this item
            if cur_list is not None and cur_list[1] <= base_indent:
                break

            # Non-indented block-level construct ends this item
            if cur_indent <= base_indent and (
                _HEADING_RE.match(raw)
                or _HR_RE.match(raw)
                or _FENCE_OPEN_RE.match(raw)
                or _BLOCKQUOTE_RE.match(raw)
                or _is_table_start(lines, i)
            ):
                break

            # Deeper nested list
            if cur_list is not None and cur_list[1] > base_indent:
                sub_html, i = _render_list(
                    lines,
                    i,
                    cur_list[1],
                    cur_list[0],
                    used_slugs=used_slugs,
                    toc=toc,
                    collect_toc=collect_toc,
                )
                nested_blocks.append(sub_html)
                continue

            # Indented blockquote inside list item (e.g. transcript quote)
            if cur_indent > base_indent and _BLOCKQUOTE_RE.match(raw):
                bq_lines: list[str] = []
                while i < n:
                    m_bq = _BLOCKQUOTE_RE.match(lines[i])
                    if not m_bq:
                        break
                    bq_lines.append(m_bq.group(1))
                    i += 1
                inner_html = _render_blocks(
                    bq_lines,
                    used_slugs=used_slugs,
                    toc=toc,
                    collect_toc=False,
                    in_blockquote=True,
                )
                nested_blocks.append(
                    f'<blockquote class="passage-quote">{inner_html}</blockquote>'
                )
                continue

            # Indented fenced code block inside list item
            m_fence = _FENCE_OPEN_RE.match(raw)
            if cur_indent > base_indent and m_fence:
                fence_html, i = _render_fenced_code(lines, i, m_fence)
                nested_blocks.append(fence_html)
                continue

            # Indented continuation line of current list item
            if cur_indent > base_indent:
                if not nested_blocks:
                    inline_parts.append(raw.strip())
                else:
                    nested_blocks.append(f"<p>{render_inline(raw.strip())}</p>")
                i += 1
                continue

            # Unindented line: end list
            break

        item_lead = _join_inline_lines(inline_parts, in_blockquote=False)
        if nested_blocks:
            items_html.append(f"<li>{item_lead}{''.join(nested_blocks)}</li>")
        else:
            items_html.append(f"<li>{item_lead}</li>")

    if kind == "ol":
        start_attr = (
            f' start="{ol_start_num}"'
            if ol_start_num is not None and ol_start_num != 1
            else ""
        )
        return f"<ol{start_attr}>{''.join(items_html)}</ol>", i
    return f"<ul>{''.join(items_html)}</ul>", i


def _render_fenced_code(
    lines: list[str],
    start_idx: int,
    open_match: re.Match[str],
) -> tuple[str, int]:
    """Parse and render a fenced code block starting at ``start_idx``."""
    indent_prefix = open_match.group(1)
    fence_seq = open_match.group(2)
    fence_char = fence_seq[0]
    fence_len = len(fence_seq)
    lang = open_match.group(3).strip()
    strip_indent = len(indent_prefix)

    close_re = re.compile(rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}\s*$")
    code_lines: list[str] = []
    i = start_idx + 1
    while i < len(lines):
        if close_re.match(lines[i]):
            i += 1
            break
        raw_ln = lines[i]
        if strip_indent and raw_ln.startswith(indent_prefix):
            raw_ln = raw_ln[strip_indent:]
        code_lines.append(raw_ln)
        i += 1

    escaped_code = html.escape("\n".join(code_lines), quote=False)
    if lang:
        safe_lang = html.escape(lang, quote=True)
        return f'<pre><code class="language-{safe_lang}">{escaped_code}</code></pre>', i
    return f"<pre><code>{escaped_code}</code></pre>", i


_HEADER_FIELD_NAME = r"(?:To|From|Date|Sent|Subject|Re|Cc|Bcc|Attachments?)"
_HEADER_FIELD_LINE_RE = re.compile(
    rf"^(?:\*{{1,2}}|_{{1,2}})?{_HEADER_FIELD_NAME}"
    rf"(?:(?:\*{{1,2}}|_{{1,2}})?\s*:|\s*:(?:\*{{1,2}}|_{{1,2}})?)(?:\s|$)",
    re.IGNORECASE,
)
_HEADER_MID_SPLIT_RE = re.compile(
    r"(?<=\S)\s+(?=(?:\*{1,2}|_{1,2})?"
    r"(?:To|From|Date|Sent|Subject|Cc|Bcc|Attachments?)"
    r"(?:(?:\*{1,2}|_{1,2})?\s*:|\s*:(?:\*{1,2}|_{1,2})?)(?:\s|$))",
    re.IGNORECASE,
)


def _expand_header_lines(raw_lines: list[str]) -> list[str]:
    """Split single-line multi-field email/memo headers (e.g. 'To: ... From: ...') into separate lines."""
    expanded: list[str] = []
    for raw in raw_lines:
        stripped = raw.strip()
        if stripped and _HEADER_FIELD_LINE_RE.match(stripped) and _HEADER_MID_SPLIT_RE.search(stripped):
            parts = [p.strip() for p in _HEADER_MID_SPLIT_RE.split(stripped) if p.strip()]
            if len(parts) > 1:
                expanded.extend(parts)
                continue
        expanded.append(raw)
    return expanded


def _should_break_between(prev_raw: str, next_raw: str, *, in_blockquote: bool) -> bool:
    """Decide whether a single newline between two paragraph lines becomes ``<br>``."""
    # Explicit Markdown hard line breaks (trailing 2+ spaces or trailing backslash)
    if prev_raw.endswith("  ") or prev_raw.endswith("\\"):
        return True

    prev_s = prev_raw.strip()
    next_s = next_raw.strip()
    if not prev_s or not next_s:
        return False

    # Always keep each email/memo header field (To/From/Date/Subject/Attachment...) on its own line
    if _HEADER_FIELD_LINE_RE.match(prev_s) or _HEADER_FIELD_LINE_RE.match(next_s):
        return True

    if not in_blockquote:
        return False

    # Preserve line breaks for headers, chat messages, bold/italic metadata lines, URLs
    if next_s.startswith(("**", "*", "`")):
        return True
    if prev_s.startswith("**") and prev_s.endswith("**"):
        return True
    if prev_s.startswith("*") and prev_s.endswith("*"):
        return True
    # Preserve email salutations/sign-offs/signature blocks (e.g. "Best regards,\nHannah Sato")
    if prev_s.endswith(",") and len(prev_s) <= 45:
        return True
    if len(prev_s) <= 48 and len(next_s) <= 68 and not prev_s.endswith((".", "!", "?")):
        # Short consecutive lines like Name / Title / Department in signatures or notices
        if not next_s[0].islower():
            return True
    return False


def _join_inline_lines(raw_lines: list[str], *, in_blockquote: bool) -> str:
    """Join lines of a paragraph or list item lead with smart ``<br>`` handling."""
    if not raw_lines:
        return ""
    logical_lines = _expand_header_lines(raw_lines)
    segments: list[list[str]] = [[logical_lines[0]]]
    for idx in range(1, len(logical_lines)):
        prev_raw = logical_lines[idx - 1]
        cur_raw = logical_lines[idx]
        if _should_break_between(prev_raw, cur_raw, in_blockquote=in_blockquote):
            segments.append([cur_raw])
        else:
            segments[-1].append(cur_raw)

    rendered_segments: list[str] = []
    for seg in segments:
        cleaned_parts: list[str] = []
        for part in seg:
            p = part.rstrip()
            if p.endswith("\\"):
                p = p[:-1].rstrip()
            cleaned_parts.append(p.strip())
        joined = " ".join(p for p in cleaned_parts if p)
        rendered_segments.append(render_inline(joined))
    return "<br>".join(rendered_segments)


def _is_block_boundary(lines: list[str], idx: int) -> bool:
    """Return True if ``lines[idx]`` starts a non-paragraph block element."""
    raw = lines[idx]
    if not raw.strip():
        return True
    if _HEADING_RE.match(raw):
        return True
    if _HR_RE.match(raw):
        return True
    if _FENCE_OPEN_RE.match(raw):
        return True
    if _BLOCKQUOTE_RE.match(raw):
        return True
    if _is_table_start(lines, idx):
        return True
    if _is_list_item(raw) is not None:
        return True
    return False


def _render_blocks(
    lines: list[str],
    *,
    used_slugs: dict[str, int],
    toc: list[dict[str, Any]],
    collect_toc: bool = True,
    in_blockquote: bool = False,
) -> str:
    """Convert a sequence of Markdown lines into HTML blocks."""
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        raw = lines[i]
        if not raw.strip():
            i += 1
            continue

        # 1. Fenced code block
        m_fence = _FENCE_OPEN_RE.match(raw)
        if m_fence:
            code_html, i = _render_fenced_code(lines, i, m_fence)
            out.append(code_html)
            continue

        # 2. Heading (# .. ######)
        m_hdr = _HEADING_RE.match(raw)
        if m_hdr:
            level = len(m_hdr.group(1))
            raw_heading = m_hdr.group(2).strip()
            plain_text = _strip_markdown_inline(raw_heading)
            slug = _unique_slug(plain_text, used_slugs)
            if collect_toc and level in (2, 3):
                toc.append({"level": level, "id": slug, "text": plain_text})
            out.append(f'<h{level} id="{slug}">{render_inline(raw_heading)}</h{level}>')
            i += 1
            continue

        # 3. Horizontal rule (--- / *** / ___)
        if _HR_RE.match(raw):
            out.append("<hr>")
            i += 1
            continue

        # 4. Blockquote (> ...)
        if _BLOCKQUOTE_RE.match(raw):
            bq_lines: list[str] = []
            while i < n:
                m_bq = _BLOCKQUOTE_RE.match(lines[i])
                if not m_bq:
                    break
                bq_lines.append(m_bq.group(1))
                i += 1
            inner_html = _render_blocks(
                bq_lines,
                used_slugs=used_slugs,
                toc=toc,
                collect_toc=False,
                in_blockquote=True,
            )
            out.append(f'<blockquote class="passage-quote">{inner_html}</blockquote>')
            continue

        # 5. GFM Table
        if _is_table_start(lines, i):
            table_html, i = _render_table(lines, i)
            out.append(table_html)
            continue

        # 6. Lists (unordered & ordered, including nested sub-lists)
        list_info = _is_list_item(raw)
        if list_info is not None:
            kind, indent, _, _ = list_info
            list_html, i = _render_list(
                lines,
                i,
                indent,
                kind,
                used_slugs=used_slugs,
                toc=toc,
                collect_toc=collect_toc,
            )
            out.append(list_html)
            continue

        # 7. Paragraph
        para_lines: list[str] = [raw]
        i += 1
        while i < n and not _is_block_boundary(lines, i):
            para_lines.append(lines[i])
            i += 1
        out.append(f"<p>{_join_inline_lines(para_lines, in_blockquote=in_blockquote)}</p>")

    return "\n".join(out)


def render_markdown(md_text: str) -> tuple[str, list[dict[str, Any]]]:
    """Convert Markdown text into semantic HTML and an ``h2``/``h3`` table of contents.

    Args:
        md_text: Raw Markdown document string.

    Returns:
        Tuple ``(html_str, toc)`` where ``toc`` is a list of
        ``{"level": int, "id": str, "text": str}`` dictionaries for every
        top-level ``h2`` and ``h3`` heading.
    """
    if not md_text:
        return "", []

    normalized = md_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    used_slugs: dict[str, int] = {}
    toc: list[dict[str, Any]] = []
    rendered_html = _render_blocks(
        lines,
        used_slugs=used_slugs,
        toc=toc,
        collect_toc=True,
        in_blockquote=False,
    )
    return rendered_html, toc
