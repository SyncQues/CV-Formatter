#!/usr/bin/env python3
"""Check that resume HTML turns markdown markers into bold, not literal stars.

Run from the SyncQues-Resume-Renderer repo:

    python scripts/check_resume_markdown.py

The script renders the phrases from the reported resume (summary, experience,
and open-source bullets) plus the related cases: italic, strike, code,
headings, quotes, tables, links, unsafe URLs, HTML injection, list markers,
and literal newlines. It exits 1 if any case comes back with raw markers or
unsafe markup.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sync_cv_formatter import template_ids  # noqa: E402
from sync_cv_formatter.renderers.html_renderer import populate_html_template  # noqa: E402
from sync_cv_formatter.renderers.markdown import (  # noqa: E402
    format_inline_markdown,
    render_description_body,
    render_resume_markdown,
)
from sync_cv_formatter.schemas.resume_document import (  # noqa: E402
    BasicsSection,
    CustomSection,
    CustomSectionEntry,
    ExperienceItem,
    ResumeDocument,
    ResumeDocumentMetadata,
    ResumeSections,
)

SUMMARY = (
    "Designed and developed the **backend architecture** for the application, "
    "ensuring scalable service design. Built an **AI-powered content** filter "
    "to detect inappropriate or low-quality content automatically."
)
REDIS_BULLET = (
    "- Contributed a production fix to the **FastAPI Redis SDK**, an open-source "
    "library maintained by Redis. - Fixed OpenTelemetry initialization by wiring "
    "'REDIS_OTEL_ENABLED' without an explicit `.otel()` call."
)
PROMETHEUS_BULLET = (
    "- Contributed a compatibility fix to **prometheus-fastapi-instrumentator** "
    "when applications used `app.include_router()`, which returned `_IncludedRouter`. "
    "The fix shipped in **version 8.0.1**."
)


def _check(name: str, html: str, required: tuple[str, ...], forbidden: tuple[str, ...]) -> str | None:
    missing = [token for token in required if token not in html]
    present = [token for token in forbidden if token in html]
    if not missing and not present:
        return None
    details: list[str] = []
    if missing:
        details.append("missing " + ", ".join(missing))
    if present:
        details.append("still has " + ", ".join(present))
    return f"{name}: {'; '.join(details)}"


def _cases() -> list[str | None]:
    inline_bold = format_inline_markdown(
        "the **FastAPI Redis SDK** and **version 8.0.1**"
    )
    unsafe = format_inline_markdown(
        '[click](javascript:alert(1)) <script>alert(1)</script> **safe**'
    )
    link = format_inline_markdown("[**docs**](https://example.com/a?b=1&c=2)")
    snake = format_inline_markdown("REDIS_OTEL_ENABLED and `_IncludedRouter`")
    unclosed = format_inline_markdown("leave **this unclosed")
    italic = format_inline_markdown("a *measured* change, not my_skill_name")
    legacy = render_description_body("Built **APIs**\\nKept --feature-flag")
    bullets = render_description_body("- one **bold**\n- \n* two\n1. three")
    summary = render_resume_markdown(SUMMARY, "resume-summary")
    redis = render_description_body(REDIS_BULLET)
    prometheus = render_description_body(PROMETHEUS_BULLET)

    checks = [
        _check(
            "inline bold",
            inline_bold,
            ("<strong>FastAPI Redis SDK</strong>", "<strong>version 8.0.1</strong>"),
            ("**",),
        ),
        _check(
            "unsafe url and html",
            unsafe,
            ("<strong>safe</strong>", "&lt;script&gt;"),
            ("<script>", "javascript:", 'href="'),
        ),
        _check(
            "bold link label",
            link,
            (
                "<strong>docs</strong>",
                'href="https://example.com/a?b=1&amp;c=2"',
                'rel="noopener noreferrer"',
            ),
            ("**",),
        ),
        _check(
            "snake case stays plain and code drops backticks",
            snake,
            ("REDIS_OTEL_ENABLED", "<code>_IncludedRouter</code>"),
            ("<em>", "<strong>", "`"),
        ),
        _check(
            "unclosed marker stays text",
            unclosed,
            ("**this unclosed",),
            ("<strong>",),
        ),
        _check(
            "italic does not eat snake_case",
            italic,
            ("<em>measured</em>", "my_skill_name"),
            ("<em>skill",),
        ),
        _check(
            "literal newlines and dashed flags",
            legacy,
            ("<strong>APIs</strong>", "--feature-flag"),
            ("\\n", "**"),
        ),
        _check(
            "mixed bullets drop empty markers",
            bullets,
            ("<strong>bold</strong>", "<li>one ", "<li>two</li>", "<li>three</li>"),
            ("<li></li>", "**"),
        ),
        _check(
            "summary from the report",
            summary,
            (
                '<p class="resume-summary">',
                "<strong>backend architecture</strong>",
                "<strong>AI-powered content</strong>",
            ),
            ("**",),
        ),
        _check(
            "redis open-source bullet",
            redis,
            (
                "<strong>FastAPI Redis SDK</strong>",
                "REDIS_OTEL_ENABLED",
                ".otel()",
                "<code>.otel()</code>",
            ),
            ("**", "`"),
        ),
        _check(
            "prometheus open-source bullet",
            prometheus,
            (
                "<strong>prometheus-fastapi-instrumentator</strong>",
                "<strong>version 8.0.1</strong>",
                "<code>app.include_router()</code>",
                "<code>_IncludedRouter</code>",
            ),
            ("**", "`"),
        ),
        _check(
            "strike, bold-italic, and code hide markers",
            format_inline_markdown("~~old~~ ***both*** `**stars**`"),
            ("<del>old</del>", "<strong><em>both</em></strong>", "<code>**stars**</code>"),
            ("~~", "***", "<script>"),
        ),
        _check(
            "editor escapes and entities",
            format_inline_markdown("my\\_skill \\*\\*literal\\*\\* a &lt; b &amp; c"),
            ("my_skill", "**literal**", "a &lt; b &amp; c"),
            ("<strong>", "<em>", "\\"),
        ),
        _check(
            "heading quote rule table task image",
            render_description_body(
                "##Shipped\n"
                "> quoted **win**\n"
                "---\n"
                "| Lib | Ver |\n"
                "| --- | --- |\n"
                "| Redis | 8 |\n"
                "- [x] done\n"
                "- [ ] \n"
                "![Docs](https://example.com/a.png)\n"
                "![x](javascript:alert(1))"
            ),
            (
                "<strong>Shipped</strong>",
                "entry-quote",
                "<strong>win</strong>",
                '<hr class="entry-rule"/>',
                "<th>Lib</th>",
                "<li>done</li>",
                'href="https://example.com/a.png"',
            ),
            ("##", "> quoted", "[x]", "[ ]", "<img", "javascript:", "<script>", "```"),
        ),
    ]
    return checks


def _render_templates() -> list[str | None]:
    document = ResumeDocument(
        basics=BasicsSection(
            full_name="Jane Doe",
            email="jane@example.com",
            summary=SUMMARY + " <script>alert(1)</script>",
        ),
        sections=ResumeSections(
            experience=[
                ExperienceItem(
                    title="Development Engineer",
                    company="SyncQues",
                    location="Hyderabad",
                    start_date="2025-04",
                    end_date="Present",
                    description=REDIS_BULLET,
                )
            ],
            custom=[
                CustomSection(
                    id="oss",
                    title="Open Source",
                    items=[
                        CustomSectionEntry(
                            title="Open Source Contributor",
                            subtitle="Redis",
                            description=REDIS_BULLET,
                        ),
                        CustomSectionEntry(
                            title="Open Source Contributor",
                            subtitle="Prometheus FastAPI Instrumentator",
                            description=PROMETHEUS_BULLET,
                        ),
                    ],
                )
            ],
            section_order=["experience", "custom:oss"],
        ),
        metadata=ResumeDocumentMetadata(
            generated_at=datetime.now(timezone.utc).isoformat()
        ),
    )
    failures: list[str | None] = []
    for template_id in sorted(template_ids()):
        html = populate_html_template(document, template_id=template_id)  # type: ignore[arg-type]
        failures.append(
            _check(
                f"template {template_id}",
                html,
                (
                    "<strong>backend architecture</strong>",
                    "<strong>AI-powered content</strong>",
                    "<strong>FastAPI Redis SDK</strong>",
                    "<strong>prometheus-fastapi-instrumentator</strong>",
                    "<strong>version 8.0.1</strong>",
                    "&lt;script&gt;alert(1)&lt;/script&gt;",
                ),
                ("**", "<script>", "javascript:"),
            )
        )
    return failures


def main() -> int:
    failures = [item for item in (*_cases(), *_render_templates()) if item]
    if failures:
        print(f"{len(failures)} markdown render check(s) failed:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print(
        f"Resume markdown checks passed "
        f"({len(template_ids())} templates, bold, code, links, lists, tables, XSS)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
