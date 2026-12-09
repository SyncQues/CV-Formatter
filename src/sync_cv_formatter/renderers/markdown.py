"""Inline and block markdown for resume HTML.

The editor stores more than bold. TipTap can also serialize italic, strike,
code, links, lists, headings, quotes, rules, images, and hard breaks. Pasted
text can include tables, task checkboxes, and a few formatting tags. This
module renders that dialect for the HTML the PDF is printed from.

Single-underscore italic is not supported, so ``REDIS_OTEL_ENABLED`` stays
plain text. Raw HTML is escaped. Backslash escapes from the editor
(``\\*``, ``\\_``, ``\\\\``) become the literal character instead of a marker.
"""

from __future__ import annotations

import re

from markupsafe import Markup

_UNORDERED_LIST_LINE_RE = re.compile(r"^[-*+•–](?:\s+(.*))?$")
_ORDERED_LIST_LINE_RE = re.compile(r"^\d+[.)](?:\s+(.*))?$")
_HAS_LIST_MARKERS_RE = re.compile(
    r"^[-*+•–](\s+|$)|^\d+[.)](\s+|$)",
    re.MULTILINE,
)
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_CODE_RE = re.compile(r"`([^`\n]+)`")
_AUTOLINK_RE = re.compile(r"(?<![\w/])https?://[^\s<]+", re.IGNORECASE)
_ANGLE_AUTOLINK_RE = re.compile(
    r"<((?:https?://|mailto:|tel:)[^>\s]+)>",
    re.IGNORECASE,
)
_FENCE_OPEN_RE = re.compile(r"^[ \t]{0,3}(```|~~~)(.*)$")
_HEADING_GLUE_RE = re.compile(r"^(#{2,6})([^\s#])", re.MULTILINE)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*)$")
_HR_RE = re.compile(r"^(?:-{3,}|\*{3,}|_{3,})$")
_TASK_RE = re.compile(r"^\[(?: |x|X)\]\s*")
_BR_RE = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_CLASS_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_TABLE_RULE_CELL_RE = re.compile(r":?-{3,}:?")
_MD_ESCAPE_RE = re.compile(r"\\([\\`*_\[\]~#!])")
_TRAILING_URL_PUNCT = ".,;:!?)]"
_UNSAFE_SCHEME_RE = re.compile(
    r"^(?:javascript|data|vbscript|file|blob):",
    re.IGNORECASE,
)

# Stars and underscores that look like markdown markers when pasted from
# rich text or fullwidth keyboards.
_MARKER_TRANSLATION = str.maketrans(
    {
        "\uff0a": "*",  # fullwidth asterisk
        "\u2217": "*",  # asterisk operator
        "\u204e": "*",  # low asterisk
        "\uff3f": "_",  # fullwidth low line
    }
)


def escape_html(value: str) -> str:
    """Escape text for HTML, matching the editor preview's entities."""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _decode_html_entities(text: str) -> str:
    """Decode entities the editor stores, without turning ``&amp;lt;`` into ``<``."""
    return (
        text.replace("&nbsp;", " ")
        .replace("&#160;", " ")
        .replace("&#xa0;", " ")
        .replace("&#xA0;", " ")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&amp;", "&")
    )


def _basic_normalize(value: str) -> str:
    text = value.translate(_MARKER_TRANSLATION)
    text = text.replace("\x00", "")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _convert_literal_newlines(text: str) -> str:
    """Turn stored ``\\n`` into newlines. A doubled backslash stays a backslash.

    The editor escapes a real backslash as ``\\\\``. That has to be held aside
    before the legacy ``\\n`` replacement, or ``C:\\\\new`` becomes a line break.
    """
    held: list[str] = []

    def _hold(match: re.Match[str]) -> str:
        held.append("\\")
        return f"\x00B{len(held) - 1}\x00"

    protected = re.sub(r"\\\\", _hold, text)
    protected = protected.replace("\\n", "\n")

    def _restore(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index >= len(held):
            return ""
        return held[index]

    return re.sub(r"\x00B(\d+)\x00", _restore, protected)


def normalize_resume_text(value: str) -> str:
    """Turn literal ``\\n`` sequences and CRLF into real line breaks."""
    text = _convert_literal_newlines(_basic_normalize(value))
    return _HEADING_GLUE_RE.sub(r"\1 \2", text)


def _formatting_tags_to_markdown(text: str) -> str:
    """Turn a few formatting tags into markdown. Leave every other tag to be escaped."""
    text = _BR_RE.sub("\n", text)
    replacements = (
        (r"<\s*/?\s*(?:strong|b)\s*>", "**"),
        (r"<\s*/?\s*(?:em|i)\s*>", "*"),
        (r"<\s*/?\s*(?:del|s|strike)\s*>", "~~"),
        (r"<\s*u\s*>", "\x00u\x00"),
        (r"<\s*/\s*u\s*>", "\x00U\x00"),
        (r"<\s*code\s*>", "`"),
        (r"<\s*/\s*code\s*>", "`"),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text


def format_external_url(url: str | None) -> str | None:
    """Return a safe http(s), mailto, or tel URL."""
    if url is None:
        return None
    normalized = _decode_html_entities(str(url).strip())
    if not normalized or any(char in normalized for char in ("\n", "\r", "\t", " ")):
        return None
    if normalized.startswith("//") or _UNSAFE_SCHEME_RE.match(normalized):
        return None
    lowered = normalized.lower()
    if lowered.startswith("mailto:"):
        address = normalized[7:]
        if address and "@" in address and not any(char in address for char in "<>\"'"):
            return normalized
        return None
    if lowered.startswith("tel:"):
        number = normalized[4:]
        if number and re.fullmatch(r"[+\d().-]{3,}", number):
            return normalized
        return None
    if not lowered.startswith(("http://", "https://")):
        normalized = f"https://{normalized}"
    if not normalized.lower().startswith(("http://", "https://")):
        return None
    return normalized


def _apply_emphasis(escaped: str) -> str:
    """Render nested emphasis. Empty pairs such as ``****`` stay as text."""

    def _strong_em(match: re.Match[str]) -> str:
        return f"<strong><em>{match.group(1)}</em></strong>"

    def _del(match: re.Match[str]) -> str:
        return f"<del>{match.group(1)}</del>"

    def _strong(match: re.Match[str]) -> str:
        return f"<strong>{match.group(1)}</strong>"

    def _em(match: re.Match[str]) -> str:
        return f"<em>{match.group(1)}</em>"

    rendered = escaped
    for _ in range(12):
        updated = re.sub(r"\*\*\*([^*]+)\*\*\*", _strong_em, rendered)
        updated = re.sub(r"~~([^~]+)~~", _del, updated)
        updated = re.sub(r"\*\*([^*]+)\*\*", _strong, updated)
        updated = re.sub(r"__([^_]+)__", _strong, updated)
        updated = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", _em, updated)
        if updated == rendered:
            return rendered
        rendered = updated
    return rendered


def _anchor(href: str, label_html: str) -> str:
    return (
        "<a "
        f'href="{escape_html(href)}" '
        'target="_blank" rel="noopener noreferrer">'
        f"{label_html}</a>"
    )


def _trim_url(url: str) -> tuple[str, str]:
    """Split trailing punctuation off a bare URL so it stays outside the link."""
    trimmed = url
    suffix = ""
    while trimmed and trimmed[-1] in _TRAILING_URL_PUNCT:
        suffix = trimmed[-1] + suffix
        trimmed = trimmed[:-1]
    return trimmed, suffix


def _stash_html(bucket: list[str], html: str) -> str:
    token = f"\x00L{len(bucket)}\x00"
    bucket.append(html)
    return token


def _restore_numbered(text: str, kind: str, values: list[str]) -> str:
    def _repl(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index >= len(values):
            return ""
        return values[index]

    return re.sub(rf"\x00{kind}(\d+)\x00", _repl, text)


def _restore_underline(text: str) -> str:
    return text.replace("\x00u\x00", "<u>").replace("\x00U\x00", "</u>")


def _stash_markdown_escapes(text: str, bucket: list[str]) -> str:
    def _repl(match: re.Match[str]) -> str:
        token = f"\x00E{len(bucket)}\x00"
        bucket.append(match.group(1))
        return token

    return _MD_ESCAPE_RE.sub(_repl, text)


def _quote_body(line: str) -> str | None:
    """Return quote text, or None when the line is not a quote.

    ``>= 3`` is not a quote. Nested ``> > text`` markers are stripped.
    """
    text = line.strip()
    if text == ">":
        return ""
    if not text.startswith("> "):
        return None
    text = text[2:]
    while text == ">" or text.startswith("> "):
        if text == ">":
            return ""
        text = text[2:]
    return text.strip()


def format_inline_markdown(value: str | None, *, prepared: bool = False) -> str:
    """Escape HTML, then render inline markdown.

    Supports bold, italic, bold-italic, strike, underline tags, code,
    links, images (as links), and bare http(s) URLs. Unbalanced markers
    stay as text. Inline code keeps its characters, including ``**``.
    ``prepared`` is for text that already went through newline normalization.
    """
    if not value:
        return ""

    if prepared:
        work = str(value)
    else:
        work = normalize_resume_text(str(value))
    work = _formatting_tags_to_markdown(work)

    heading_line = False
    if "\n" not in work:
        # `##Title` inside a bullet is not at the start of the source line.
        work = _HEADING_GLUE_RE.sub(r"\1 \2", work.strip())
        heading = _HEADING_RE.match(work)
        if heading:
            work = heading.group(2).strip()
            heading_line = True
        else:
            quote = _quote_body(work)
            if quote is not None:
                work = quote
            work = _TASK_RE.sub("", work, count=1)

    pieces: list[str] = []
    escapes: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        return _stash_html(pieces, f"<code>{escape_html(match.group(1))}</code>")

    def _stash_image(match: re.Match[str]) -> str:
        alt = match.group(1).strip() or "Link"
        href = format_external_url(match.group(2))
        label = _apply_emphasis(escape_html(alt))
        if href is None:
            return alt
        return _stash_html(pieces, _anchor(href, label))

    def _stash_link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = format_external_url(match.group(2))
        if href is None:
            return label
        rendered_label = _apply_emphasis(escape_html(label))
        return _stash_html(pieces, _anchor(href, rendered_label))

    def _stash_bare(match: re.Match[str]) -> str:
        href, suffix = _trim_url(match.group(0))
        safe = format_external_url(href)
        if safe is None:
            return match.group(0)
        return _stash_html(pieces, _anchor(safe, escape_html(href))) + suffix

    def _stash_angle(match: re.Match[str]) -> str:
        href = format_external_url(match.group(1))
        if href is None:
            return match.group(0)
        return _stash_html(pieces, _anchor(href, escape_html(match.group(1))))

    # Code is taken first so stars and backslashes inside it stay literal.
    work = _CODE_RE.sub(_stash_code, work)
    work = _stash_markdown_escapes(work, escapes)
    work = _decode_html_entities(work)
    work = _IMAGE_RE.sub(_stash_image, work)
    work = _LINK_RE.sub(_stash_link, work)
    work = _ANGLE_AUTOLINK_RE.sub(_stash_angle, work)
    work = _AUTOLINK_RE.sub(_stash_bare, work)
    work = _apply_emphasis(escape_html(work))
    work = work.replace("\n", "<br/>")
    pieces = [_restore_underline(_restore_numbered(piece, "E", escapes)) for piece in pieces]
    work = _restore_underline(_restore_numbered(work, "E", escapes))
    for _ in range(len(pieces) + 1):
        updated = _restore_numbered(work, "L", pieces)
        if updated == work:
            break
        work = updated
    if heading_line and work:
        work = f"<strong>{work}</strong>"
    return work


def _is_unordered_list_line(line: str) -> bool:
    return _UNORDERED_LIST_LINE_RE.match(line.strip()) is not None


def _is_ordered_list_line(line: str) -> bool:
    return _ORDERED_LIST_LINE_RE.match(line.strip()) is not None


def has_markdown_list_markers(text: str | None) -> bool:
    """True when any line opens with a bullet or numbered marker."""
    if not text:
        return False
    return _HAS_LIST_MARKERS_RE.search(normalize_resume_text(str(text)).strip()) is not None


def _line_is_blank(line: str) -> bool:
    return not _decode_html_entities(line).strip()


def is_empty_list_marker_line(line: str) -> bool:
    """True for marker-only lines such as ``-``, ``*``, or ``1.``."""
    trimmed = line.strip()
    if not trimmed:
        return False
    unordered = _UNORDERED_LIST_LINE_RE.match(trimmed)
    if unordered is not None:
        return not (unordered.group(1) or "").strip()
    ordered = _ORDERED_LIST_LINE_RE.match(trimmed)
    if ordered is not None:
        return not (ordered.group(1) or "").strip()
    return False


def strip_list_marker(line: str) -> str:
    """Remove one leading list marker and a task checkbox."""
    trimmed = line.strip()
    body = trimmed
    unordered = _UNORDERED_LIST_LINE_RE.match(trimmed)
    if unordered is not None:
        body = (unordered.group(1) or "").strip()
    else:
        ordered = _ORDERED_LIST_LINE_RE.match(trimmed)
        if ordered is not None:
            body = (ordered.group(1) or "").strip()
    return _TASK_RE.sub("", body, count=1).strip()


def _paragraph_class(value: str | None) -> str:
    if value and _CLASS_RE.match(value):
        return value
    return "entry-detail"


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = [part.strip() for part in stripped.strip("|").split("|")]
    return bool(cells) and all(_TABLE_RULE_CELL_RE.fullmatch(cell) for cell in cells)


def _split_table_row(line: str) -> list[str]:
    return [part.strip() for part in line.strip().strip("|").split("|")]


def _is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines) or "|" not in lines[index]:
        return False
    return _is_table_separator(lines[index + 1])


def _pull_fences(text: str) -> tuple[str, list[str]]:
    """Replace fenced code with tokens. The code is escaped and not parsed."""
    lines = text.split("\n")
    blocks: list[str] = []
    output: list[str] = []
    index = 0
    while index < len(lines):
        opener = _FENCE_OPEN_RE.match(lines[index])
        if opener is None:
            output.append(lines[index])
            index += 1
            continue
        marker = opener.group(1)
        closer = re.compile(rf"^[ \t]{{0,3}}{re.escape(marker)}[ \t]*$")
        body: list[str] = []
        index += 1
        while index < len(lines) and closer.match(lines[index]) is None:
            body.append(lines[index])
            index += 1
        if index < len(lines):
            index += 1
        html = (
            '<pre class="entry-code"><code>'
            f"{escape_html(chr(10).join(body))}"
            "</code></pre>"
        )
        token = f"\x00F{len(blocks)}\x00"
        blocks.append(html)
        output.append(token)
    return "\n".join(output), blocks


def _has_block_syntax(text: str) -> bool:
    lines = text.split("\n")
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if (
            stripped.startswith("```")
            or stripped.startswith("~~~")
            or stripped.startswith("\x00F")
            or _HR_RE.match(stripped)
            or _HEADING_RE.match(stripped)
            or _quote_body(stripped) is not None
        ):
            return True
        if _is_table_start(lines, index):
            return True
    return False


def _prepare_block(markdown: str) -> tuple[str, list[str]]:
    text, fences = _pull_fences(_basic_normalize(markdown))
    text = _convert_literal_newlines(text)
    text = _HEADING_GLUE_RE.sub(r"\1 \2", text)
    return _formatting_tags_to_markdown(text), fences


def render_resume_markdown(
    markdown: str | None,
    paragraph_class: str | None = None,
) -> str:
    """Render paragraphs, lists, headings, quotes, code fences, rules, and tables."""
    if markdown is None or not str(markdown).strip():
        return ""

    css_class = _paragraph_class(paragraph_class)
    prepared, fences = _prepare_block(str(markdown))
    lines = prepared.split("\n")
    parts: list[str] = []
    index = 0

    def _is_structural(line_index: int) -> bool:
        current = lines[line_index].strip()
        if not current:
            return False
        return (
            current.startswith("\x00F")
            or bool(_HR_RE.match(current))
            or bool(_HEADING_RE.match(current))
            or _quote_body(current) is not None
            or _is_unordered_list_line(current)
            or _is_ordered_list_line(current)
            or _is_table_start(lines, line_index)
        )

    while index < len(lines):
        if _line_is_blank(lines[index]):
            index += 1
            continue
        trimmed = lines[index].strip()

        fence_match = re.fullmatch(r"\x00F(\d+)\x00", trimmed)
        if fence_match and int(fence_match.group(1)) < len(fences):
            parts.append(fences[int(fence_match.group(1))])
            index += 1
            continue

        if _HR_RE.match(trimmed):
            parts.append('<hr class="entry-rule"/>')
            index += 1
            continue

        heading = _HEADING_RE.match(trimmed)
        if heading:
            parts.append(
                f'<p class="{css_class}"><strong>'
                f"{format_inline_markdown(heading.group(2), prepared=True)}"
                "</strong></p>"
            )
            index += 1
            continue

        if _quote_body(trimmed) is not None:
            quoted: list[str] = []
            while index < len(lines):
                body = _quote_body(lines[index].strip())
                if body is None:
                    break
                quoted.append(body)
                index += 1
            visible = [line for line in quoted if line.strip()]
            if visible:
                inner = "<br/>".join(
                    format_inline_markdown(line, prepared=True) for line in quoted
                )
                parts.append(f'<p class="{css_class} entry-quote">{inner}</p>')
            continue

        if _is_table_start(lines, index):
            header = _split_table_row(lines[index])
            index += 2
            rows: list[list[str]] = []
            while index < len(lines) and "|" in lines[index] and lines[index].strip():
                if _is_table_separator(lines[index]):
                    index += 1
                    continue
                rows.append(_split_table_row(lines[index]))
                index += 1
            head_html = "".join(
                f"<th>{format_inline_markdown(cell, prepared=True)}</th>" for cell in header
            )
            body_html = "".join(
                "<tr>"
                + "".join(
                    f"<td>{format_inline_markdown(cell, prepared=True)}</td>" for cell in row
                )
                + "</tr>"
                for row in rows
            )
            parts.append(
                '<table class="entry-table"><thead><tr>'
                f"{head_html}</tr></thead><tbody>{body_html}</tbody></table>"
            )
            continue

        if _is_unordered_list_line(trimmed) or _is_ordered_list_line(trimmed):
            ordered = _is_ordered_list_line(trimmed)
            items: list[str] = []
            while index < len(lines):
                current = lines[index].strip()
                if _line_is_blank(lines[index]):
                    lookahead = index + 1
                    while lookahead < len(lines) and _line_is_blank(lines[lookahead]):
                        lookahead += 1
                    upcoming = lines[lookahead].strip() if lookahead < len(lines) else ""
                    continues = (
                        _is_ordered_list_line(upcoming)
                        if ordered
                        else _is_unordered_list_line(upcoming)
                    )
                    if upcoming and continues:
                        index = lookahead
                        continue
                    break
                same_kind = (
                    _is_ordered_list_line(current)
                    if ordered
                    else _is_unordered_list_line(current)
                )
                if not same_kind:
                    break
                body = strip_list_marker(current)
                if _decode_html_entities(body).strip():
                    items.append(body)
                index += 1

            if not items:
                continue

            tag = "ol" if ordered else "ul"
            list_class = "entry-bullets entry-ordered" if ordered else "entry-bullets"
            body = "".join(
                f"<li>{format_inline_markdown(item, prepared=True)}</li>" for item in items
            )
            parts.append(f'<{tag} class="{list_class}">{body}</{tag}>')
            continue

        paragraph_lines: list[str] = []
        while index < len(lines):
            if _line_is_blank(lines[index]):
                break
            if _is_structural(index):
                break
            paragraph_lines.append(lines[index].strip())
            index += 1
        inner = "<br/>".join(
            format_inline_markdown(line, prepared=True) for line in paragraph_lines
        )
        parts.append(f'<p class="{css_class}">{inner}</p>')

    return "".join(parts)


def parse_bullet_lines(description: str | None) -> list[str]:
    """Split a legacy bullet field into content lines, dropping empty markers."""
    if not description:
        return []
    normalized = normalize_resume_text(str(description))
    lines: list[str] = []
    for line in normalized.split("\n"):
        trimmed = line.strip()
        if not trimmed or is_empty_list_marker_line(trimmed):
            continue
        body = strip_list_marker(trimmed)
        if _decode_html_entities(body).strip():
            lines.append(body)
    return lines


def render_description_body(description: str | None) -> str:
    """Render an experience, project, or custom-section description.

    Markdown lists stay lists. Headings, quotes, tables, rules, and code fences
    use the block renderer. Older plain multi-line fields become one bullet per line.
    """
    if description is None or not str(description).strip():
        return ""
    text = str(description)
    prepared = _formatting_tags_to_markdown(normalize_resume_text(text))
    if _HAS_LIST_MARKERS_RE.search(prepared.strip()) or _has_block_syntax(prepared):
        return render_resume_markdown(text)
    bullets = parse_bullet_lines(text)
    if not bullets:
        return ""
    items = "".join(
        f"<li>{format_inline_markdown(line, prepared=True)}</li>" for line in bullets
    )
    return f'<ul class="entry-bullets">{items}</ul>'


def inline_markdown(value: str | None) -> Markup:
    """Jinja filter: safe inline markdown."""
    return Markup(format_inline_markdown(value))


def resume_markdown(value: str | None, paragraph_class: str | None = None) -> Markup:
    """Jinja filter: safe paragraphs and lists."""
    return Markup(render_resume_markdown(value, paragraph_class))


def description_body(value: str | None) -> Markup:
    """Jinja filter: safe experience/project/custom description HTML."""
    return Markup(render_description_body(value))
