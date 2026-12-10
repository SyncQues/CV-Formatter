from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from sync_cv_formatter.catalog import is_experience_first
from sync_cv_formatter.renderers.markdown import (
    description_body,
    inline_markdown,
    resume_markdown,
)
from sync_cv_formatter.schemas.resume_document import (
    BUILTIN_BODY_SECTION_IDS,
    DEFAULT_BODY_SECTION_ORDER,
    EXPERIENCE_FIRST_BODY_SECTION_ORDER,
    ResumeDocument,
    ResumeTemplateId,
)

_BUILTIN_BODY_SECTION_SET: frozenset[str] = frozenset(BUILTIN_BODY_SECTION_IDS)

_PKG_DIR = Path(__file__).resolve().parent.parent
HTML_TEMPLATES_DIR = _PKG_DIR / "templates" / "html"

_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _format_resume_date(value: str | None) -> str:
    if not value:
        return "Present"

    normalized = str(value).strip()
    if normalized.lower() == "present":
        return "Present"

    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        return f"{_MONTHS[parsed.month - 1]} {parsed.year}"
    except ValueError:
        pass

    if len(normalized) >= 7 and normalized[4] == "-":
        try:
            year = int(normalized[:4])
            month = int(normalized[5:7])
            if 1 <= month <= 12:
                return f"{_MONTHS[month - 1]} {year}"
        except ValueError:
            pass

    return normalized


def _format_external_url(url: str | None) -> str:
    if not url:
        return ""
    normalized = str(url).strip()
    return normalized if normalized.startswith("http") else f"https://{normalized}"


def _resume_link_domain(url: str | None) -> str | None:
    href = _format_external_url(url)
    if not href:
        return None
    try:
        hostname = urlparse(href).hostname or ""
        return hostname.removeprefix("www.") or None
    except ValueError:
        return None


def _resume_favicon_url(url: str | None) -> str:
    domain = _resume_link_domain(url)
    if not domain:
        return ""
    return f"https://www.google.com/s2/favicons?domain={domain}&sz=32"


_PLATFORM_LABELS = {
    "linkedin": "LinkedIn",
    "github": "GitHub",
    "gitlab": "GitLab",
    "twitter": "Twitter",
    "x": "X",
    "youtube": "YouTube",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "portfolio": "Portfolio",
    "website": "Website",
    "syncques": "SyncQues",
    "leetcode": "LeetCode",
    "stackoverflow": "Stack Overflow",
    "medium": "Medium",
    "behance": "Behance",
    "dribbble": "Dribbble",
    "credential": "View Credential",
    "live": "Live",
}

_DOMAIN_LABEL_PATTERNS: list[tuple[str, str]] = [
    ("linkedin.com", "LinkedIn"),
    ("github.com", "GitHub"),
    ("gitlab.com", "GitLab"),
    ("twitter.com", "X"),
    ("x.com", "X"),
    ("youtube.com", "YouTube"),
    ("youtu.be", "YouTube"),
    ("instagram.com", "Instagram"),
    ("facebook.com", "Facebook"),
    ("fb.com", "Facebook"),
    ("syncques.com", "SyncQues"),
    ("leetcode.com", "LeetCode"),
    ("stackoverflow.com", "Stack Overflow"),
    ("medium.com", "Medium"),
    ("behance.net", "Behance"),
    ("dribbble.com", "Dribbble"),
    ("credly.com", "Credly"),
]


def _resume_link_label(
    platform_or_kind: str, url: str | None = None, fallback: str | None = None
) -> str:
    # Explicit labels from the editor (custom multi-links, "Repository", …) win.
    if fallback and str(fallback).strip():
        return str(fallback).strip()

    platform_key = platform_or_kind.lower().replace(" ", "_")
    if platform_key in _PLATFORM_LABELS:
        return _PLATFORM_LABELS[platform_key]

    href = _format_external_url(url)
    if href:
        lower_href = href.lower()
        for domain, label in _DOMAIN_LABEL_PATTERNS:
            if domain in lower_href:
                return label

        domain = _resume_link_domain(href)
        if domain:
            base = domain.split(".")[0]
            return base[:1].upper() + base[1:]

    return platform_or_kind.replace("_", " ").title()


TEMPLATE_DIRS: dict[ResumeTemplateId, str] = {
    "professional": "professional",
    "executive": "executive",
    "modern": "modern",
    "classic": "classic",
    "compact": "compact",
    "tech": "tech",
    "finance": "finance",
    "creative": "creative",
    "healthcare": "healthcare",
    "minimal": "minimal",
    "academic": "academic",
    "sidebar": "sidebar",
    "timeline": "timeline",
    "bold": "bold",
    "consulting": "consulting",
    "portfolio": "portfolio",
    "editorial": "editorial",
    "studio": "studio",
    "noir": "noir",
    "aurora": "aurora",
}

# Historical aliases for ids retired or renamed. Empty as of 1.5.0:
# `creative` is a first-class template (no longer maps to modern).
_LEGACY_TEMPLATE_ALIASES: dict[str, ResumeTemplateId] = {}


def _get_template_env(template_id: ResumeTemplateId) -> Environment:
    template_dir = HTML_TEMPLATES_DIR / TEMPLATE_DIRS[template_id]
    env = Environment(
        loader=FileSystemLoader(
            [str(template_dir), str(HTML_TEMPLATES_DIR)],
        ),
        # ``.html.j2`` does not end with ``.html``, so the default extension
        # list left these templates unescaped. User text must be escaped;
        # markdown filters return Markup and stay as real tags.
        autoescape=select_autoescape(
            enabled_extensions=("html", "htm", "xml", "html.j2", "xml.j2"),
            default=True,
        ),
    )
    env.filters["format_resume_date"] = _format_resume_date
    env.filters["format_external_url"] = _format_external_url
    env.filters["resume_favicon_url"] = _resume_favicon_url
    env.filters["inline_markdown"] = inline_markdown
    env.filters["resume_markdown"] = resume_markdown
    env.filters["description_body"] = description_body
    env.globals["resume_link_label"] = _resume_link_label
    return env


def _load_css(template_id: ResumeTemplateId) -> str:
    css_path = HTML_TEMPLATES_DIR / TEMPLATE_DIRS[template_id] / "styles.css"
    return css_path.read_text(encoding="utf-8")


def _resolve_template_id(
    template_id: str | ResumeTemplateId | None,
    *,
    fallback: ResumeTemplateId = "professional",
) -> ResumeTemplateId:
    normalized = str(template_id or fallback).strip().lower()
    if normalized in _LEGACY_TEMPLATE_ALIASES:
        return _LEGACY_TEMPLATE_ALIASES[normalized]
    if normalized in TEMPLATE_DIRS:
        return normalized  # type: ignore[return-value]
    return fallback


def resolve_body_section_order(
    document: ResumeDocument,
    template_id: ResumeTemplateId,
) -> list[str]:
    """Merge stored section_order with builtins and custom sections.

    Matches the frontend editor preview: stored order wins, missing builtins
    and custom sections are appended, deleted custom ids are dropped.
    """
    defaults = (
        EXPERIENCE_FIRST_BODY_SECTION_ORDER
        if is_experience_first(template_id)
        else DEFAULT_BODY_SECTION_ORDER
    )
    custom_ids = {section.id for section in document.sections.custom if section.id}
    result: list[str] = []
    seen: set[str] = set()

    def push(section_id: str) -> None:
        if section_id in seen:
            return
        if section_id in _BUILTIN_BODY_SECTION_SET:
            seen.add(section_id)
            result.append(section_id)
            return
        if section_id.startswith("custom:"):
            custom_id = section_id[len("custom:") :]
            if custom_id and custom_id in custom_ids:
                seen.add(section_id)
                result.append(section_id)

    for raw in document.sections.section_order or []:
        if not isinstance(raw, str):
            continue
        trimmed = raw.strip()
        if trimmed:
            push(trimmed)

    for default_id in defaults:
        push(default_id)

    for section in document.sections.custom:
        if section.id:
            push(f"custom:{section.id}")

    return result


def populate_html_template(
    document: ResumeDocument,
    template_id: ResumeTemplateId | None = None,
    *,
    interactive: bool = False,
) -> str:
    """Render resume HTML. Does not enforce premium tier — any valid id renders."""
    selected_template = _resolve_template_id(template_id or document.template_id)
    env = _get_template_env(selected_template)
    template = env.get_template("template.html.j2")
    return template.render(
        document=document,
        css_content=_load_css(selected_template),
        interactive=interactive,
        body_section_order=resolve_body_section_order(document, selected_template),
    )


def save_html_file(content: str, output_path: str) -> str:
    html_path = output_path.replace(".pdf", ".html")
    Path(html_path).write_text(content, encoding="utf-8")
    return html_path