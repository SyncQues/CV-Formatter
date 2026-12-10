"""Edge cases for resume markdown that used to print literal **."""

from datetime import datetime, timezone

import pytest

from sync_cv_formatter.renderers.html_renderer import populate_html_template
from sync_cv_formatter.renderers.markdown import (
    escape_html,
    format_external_url,
    format_inline_markdown,
    has_markdown_list_markers,
    is_empty_list_marker_line,
    parse_bullet_lines,
    render_description_body,
    render_resume_markdown,
    strip_list_marker,
)
from sync_cv_formatter.schemas.resume_document import (
    AchievementItem,
    BasicsSection,
    CustomSection,
    CustomSectionEntry,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResumeDocument,
    ResumeDocumentMetadata,
    ResumeSections,
    SkillsSection,
)

# html_renderer does not export template ids; tests import the catalog set.
from sync_cv_formatter import template_ids


def test_escape_html_matches_preview_entities():
    assert escape_html("a&b") == "a&amp;b"
    assert escape_html("<div>") == "&lt;div&gt;"
    assert escape_html("\"it's\"") == "&quot;it&#39;s&quot;"
    assert escape_html("") == ""


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("plain", "plain"),
        ("**hello**", "<strong>hello</strong>"),
        ("__hello__", "<strong>hello</strong>"),
        ("*world*", "<em>world</em>"),
        (
            "the **FastAPI Redis SDK**, an open-source library",
            "the <strong>FastAPI Redis SDK</strong>, an open-source library",
        ),
        (
            "library **prometheus-fastapi-instrumentator** released in **version 8.0.1**",
            "library <strong>prometheus-fastapi-instrumentator</strong> released in <strong>version 8.0.1</strong>",
        ),
        (
            "Designed the **backend architecture** and an **AI-powered content** filter",
            "Designed the <strong>backend architecture</strong> and an <strong>AI-powered content</strong> filter",
        ),
        ("**a****b**", "<strong>a</strong><strong>b</strong>"),
        ("** spaced **", "<strong> spaced </strong>"),
        ("\uff0a\uff0aFastAPI\uff0a\uff0a", "<strong>FastAPI</strong>"),
        ("no close **backend", "no close **backend"),
        ("****", "****"),
        ("**bold** and *italic*", "<strong>bold</strong> and <em>italic</em>"),
        ("REDIS_OTEL_ENABLED", "REDIS_OTEL_ENABLED"),
        ("_IncludedRouter", "_IncludedRouter"),
        ("app.include_router()", "app.include_router()"),
        ("`app.include_router()`", "<code>app.include_router()</code>"),
        ("my_skill_name", "my_skill_name"),
        ("a < b & c", "a &lt; b &amp; c"),
        ("**a < b & c**", "<strong>a &lt; b &amp; c</strong>"),
        ("<script>alert(1)</script>", "&lt;script&gt;alert(1)&lt;/script&gt;"),
        ("**<script>**", "<strong>&lt;script&gt;</strong>"),
    ],
)
def test_inline_emphasis_and_safety(raw: str, expected: str):
    assert format_inline_markdown(raw) == expected


def test_links_are_http_only_and_labels_can_be_bold():
    linked = format_inline_markdown("[Google](https://google.com)")
    assert 'href="https://google.com"' in linked
    assert 'target="_blank"' in linked
    assert 'rel="noopener noreferrer"' in linked
    assert ">Google</a>" in linked

    assert 'href="https://example.com"' in format_inline_markdown("[Site](example.com)")
    assert 'href="http://example.com"' in format_inline_markdown("[Site](http://example.com)")

    bold_link = format_inline_markdown("[**FastAPI Redis SDK**](https://github.com/redis/redis-py)")
    assert "<strong>FastAPI Redis SDK</strong>" in bold_link
    assert "**" not in bold_link

    for unsafe in (
        "[click](javascript:alert(1))",
        "[click](JAVASCRIPT:alert(1))",
        "[click](data:text/html,hi)",
        "[click](vbscript:msg)",
        "[click](file:///etc/passwd)",
        "[click](blob:https://example.com/id)",
        "[click](//evil.example)",
        '[click](https://example.com/" onmouseover="alert(1))',
    ):
        rendered = format_inline_markdown(unsafe)
        assert "onmouseover" not in rendered.split("</a>", 1)[0]
        assert "javascript:" not in rendered.lower()
        assert "data:" not in rendered.lower()
        assert "vbscript:" not in rendered.lower()
        assert "file:" not in rendered.lower()

    quoted = format_inline_markdown('[say "hi"](https://example.com/a?b=1&c=2)')
    assert 'href="https://example.com/a?b=1&amp;c=2"' in quoted
    assert "&quot;hi&quot;" in quoted


def test_format_external_url_rejects_unsafe_values():
    assert format_external_url(None) is None
    assert format_external_url("") is None
    assert format_external_url("   ") is None
    assert format_external_url("javascript:alert(1)") is None
    assert format_external_url("https://example.com") == "https://example.com"
    assert format_external_url("example.com/path") == "https://example.com/path"
    assert format_external_url("https://example.com/a b") is None


def test_list_markers_do_not_eat_bold_or_dashes():
    assert has_markdown_list_markers("- item")
    assert has_markdown_list_markers("* item")
    assert has_markdown_list_markers("• item")
    assert has_markdown_list_markers("1. item")
    assert has_markdown_list_markers("1) item")
    assert has_markdown_list_markers("intro\n- item")
    assert not has_markdown_list_markers("just text")
    assert not has_markdown_list_markers("**not a bullet**")
    assert not has_markdown_list_markers("*italic*")

    assert is_empty_list_marker_line("-")
    assert is_empty_list_marker_line("*")
    assert is_empty_list_marker_line("- ")
    assert is_empty_list_marker_line("1.")
    assert not is_empty_list_marker_line("- item")
    assert not is_empty_list_marker_line("**bold**")

    assert strip_list_marker("- item text") == "item text"
    assert strip_list_marker("* **bold item**") == "**bold item**"
    assert strip_list_marker("10. tenth") == "tenth"
    assert strip_list_marker("2) second") == "second"
    assert strip_list_marker("- --feature-flag stays") == "--feature-flag stays"
    assert strip_list_marker("  - item  ") == "item"


def test_description_body_renders_reported_bullets_as_strong():
    summary = (
        "Designed and developed the **backend architecture** for the application. "
        "Built an **AI-powered content** filter."
    )
    rendered_summary = render_resume_markdown(summary, "resume-summary")
    assert rendered_summary.startswith('<p class="resume-summary">')
    assert "<strong>backend architecture</strong>" in rendered_summary
    assert "<strong>AI-powered content</strong>" in rendered_summary
    assert "**" not in rendered_summary

    bullet = (
        "- Contributed a production fix to the **FastAPI Redis SDK**, an open-source library. "
        "- Fixed telemetry by wiring 'REDIS_OTEL_ENABLED' and calling `.otel()`."
    )
    rendered = render_description_body(bullet)
    assert rendered.startswith('<ul class="entry-bullets">')
    assert "<strong>FastAPI Redis SDK</strong>" in rendered
    assert "REDIS_OTEL_ENABLED" in rendered
    assert ".otel()" in rendered
    assert "**" not in rendered

    instrumentator = (
        "- Fixed **prometheus-fastapi-instrumentator** when apps used `app.include_router()`. "
        "Released in **version 8.0.1**."
    )
    rendered_oss = render_description_body(instrumentator)
    assert "<strong>prometheus-fastapi-instrumentator</strong>" in rendered_oss
    assert "<strong>version 8.0.1</strong>" in rendered_oss
    assert "<code>app.include_router()</code>" in rendered_oss
    assert "**" not in rendered_oss


def test_description_lists_cover_marker_shapes():
    legacy = render_description_body("Built APIs\nImproved performance by 30%")
    assert legacy == (
        '<ul class="entry-bullets">'
        "<li>Built APIs</li>"
        "<li>Improved performance by 30%</li>"
        "</ul>"
    )

    literal_newlines = render_description_body("Built **APIs**\\nImproved *latency*")
    assert "<strong>APIs</strong>" in literal_newlines
    assert "<em>latency</em>" in literal_newlines
    assert "\\n" not in literal_newlines

    crlf = render_description_body("- one\r\n- two")
    assert "<li>one</li><li>two</li>" in crlf

    markers = render_description_body("- dash\n* star\n+ plus\n• dot\n– en")
    for word in ("dash", "star", "plus", "dot", "en"):
        assert f"<li>{word}</li>" in markers
    assert "<ul class=\"entry-bullets\">" in markers

    ordered = render_description_body("1. first\n2. second")
    assert '<ol class="entry-bullets entry-ordered">' in ordered
    assert "<li>first</li><li>second</li>" in ordered

    loose = render_description_body("- one\n\n- two")
    assert "<li>one</li><li>two</li>" in loose
    assert loose.count("<ul") == 1

    empty_markers = render_description_body("-\n- \n* \n1.\n- kept")
    assert empty_markers.count("<li>") == 1
    assert "<li>kept</li>" in empty_markers

    mixed = render_resume_markdown("Intro with **bold**\n- item")
    assert "<strong>bold</strong>" in mixed
    assert "<li>item</li>" in mixed
    assert mixed.index("<p ") < mixed.index("<ul")

    star_bullet = render_description_body("* **bold item**")
    assert "<li><strong>bold item</strong></li>" in star_bullet
    assert "**" not in star_bullet

    flag = render_description_body("- --feature-flag stays")
    assert "<li>--feature-flag stays</li>" in flag

    assert render_description_body("   ") == ""
    assert render_description_body(None) == ""
    assert render_resume_markdown("   ") == ""
    assert parse_bullet_lines("-\n\n") == []


def test_paragraph_class_cannot_break_out_of_the_attribute():
    rendered = render_resume_markdown("Hello", 'entry-detail"><script>alert(1)</script>')
    assert 'class="entry-detail"' in rendered
    assert "<script>" not in rendered


def test_other_editor_shapes_do_not_leak_markers():
    """Strike, code, headings, quotes, tables, tasks, images, and escapes."""
    both = format_inline_markdown("***both***")
    assert both == "<strong><em>both</em></strong>"
    assert format_inline_markdown("**a *inner* b**") == "<strong>a <em>inner</em> b</strong>"
    assert format_inline_markdown("*a **inner** b*") == "<em>a <strong>inner</strong> b</em>"
    assert format_inline_markdown("~~removed~~") == "<del>removed</del>"
    assert format_inline_markdown("C++ and Node.js") == "C++ and Node.js"
    assert format_inline_markdown("#1 reason and #python") == "#1 reason and #python"
    assert format_inline_markdown(">= 3 and a | b") == "&gt;= 3 and a | b"

    code = format_inline_markdown("use `**not bold**` here")
    assert code == "use <code>**not bold**</code> here"
    assert "<strong>" not in code

    assert format_inline_markdown("my\\_skill\\_name") == "my_skill_name"
    assert format_inline_markdown("\\*\\*not bold\\*\\*") == "**not bold**"
    assert format_inline_markdown("\\# not a heading") == "# not a heading"
    escaped_image = format_inline_markdown("\\![x](https://example.com)")
    assert escaped_image.startswith("!")
    assert "<img" not in escaped_image
    assert "<strong>" not in format_inline_markdown("\\*\\*not bold\\*\\*")
    assert format_inline_markdown("C:\\\\new") == "C:\\new"
    assert format_inline_markdown("a &lt; b &amp; c") == "a &lt; b &amp; c"
    assert format_inline_markdown("&amp;lt;script&amp;gt;") == "&amp;lt;script&amp;gt;"
    assert format_inline_markdown("<b>bold</b> and <em>em</em>") == (
        "<strong>bold</strong> and <em>em</em>"
    )
    assert format_inline_markdown("<u>under</u>") == "<u>under</u>"
    assert format_inline_markdown("one<br>two") == "one<br/>two"
    script = format_inline_markdown("<b>ok</b> <script>alert(1)</script>")
    assert "<strong>ok</strong>" in script
    assert "<script>" not in script
    assert "&lt;script&gt;" in script

    mailed = format_inline_markdown("[Email](mailto:jane@example.com)")
    assert 'href="mailto:jane@example.com"' in mailed
    called = format_inline_markdown("[Call](tel:+1-555-0100)")
    assert 'href="tel:+1-555-0100"' in called
    auto = format_inline_markdown("See https://example.com/docs.")
    assert 'href="https://example.com/docs"' in auto
    assert auto.endswith(".")
    angle = format_inline_markdown("See <https://example.com/docs>")
    assert 'href="https://example.com/docs"' in angle
    assert "&lt;https://" not in angle
    mailed_angle = format_inline_markdown("<mailto:jane@example.com>")
    assert 'href="mailto:jane@example.com"' in mailed_angle
    assert "&lt;mailto:" not in mailed_angle

    image = format_inline_markdown("![Docs](https://example.com/a.png)")
    assert 'href="https://example.com/a.png"' in image
    assert ">Docs</a>" in image
    assert "<img" not in image
    unsafe_image = format_inline_markdown("![x](javascript:alert(1))")
    assert "href=" not in unsafe_image
    assert "javascript:" not in unsafe_image.lower()
    assert "x" in unsafe_image

    heading = render_resume_markdown("##Title\n\n# 1 reason it ships")
    assert "<strong>Title</strong>" in heading
    assert "<strong>1 reason it ships</strong>" in heading
    assert "#" not in heading

    quote = render_resume_markdown("> shipped\n>\n> > quietly\n>= 3 stays")
    assert 'class="entry-detail entry-quote"' in quote
    assert "shipped" in quote
    assert "quietly" in quote
    assert "> shipped" not in quote
    assert "> quietly" not in quote
    assert "&gt;= 3 stays" in quote

    fence = render_description_body("```js\nconst x = 1;\n<script>\n```")
    assert '<pre class="entry-code">' in fence
    assert "&lt;script&gt;" in fence
    assert "<script>" not in fence
    assert "```" not in fence
    unclosed = render_resume_markdown("```\nalert(1)\n<script>")
    assert "&lt;script&gt;" in unclosed
    assert "<script>" not in unclosed
    assert "```" not in unclosed

    rule = render_resume_markdown("before\n\n---\n\nafter")
    assert '<hr class="entry-rule"/>' in rule
    assert "<p" in rule

    table = render_description_body("| Lib | Version |\n| --- | --- |\n| Redis | **8** |")
    assert '<table class="entry-table">' in table
    assert "<th>Lib</th>" in table
    assert "<strong>8</strong>" in table
    assert "|" not in table
    assert "**" not in table
    plain_pipe = render_description_body("a | b\nkept")
    assert "<table" not in plain_pipe
    assert "a | b" in plain_pipe

    tasks = render_description_body("- [ ] open item\n- [x] done item\n- [ ]")
    assert "<li>open item</li>" in tasks
    assert "<li>done item</li>" in tasks
    assert "[ ]" not in tasks
    assert "[x]" not in tasks
    assert tasks.count("<li>") == 2

    blank = render_resume_markdown("hello\n\n&nbsp;\n\nworld")
    assert "nbsp" not in blank
    assert "hello" in blank
    assert "world" in blank

    path = render_resume_markdown("C:\\\\new folder")
    assert "C:\\new folder" in path
    assert "<br" not in path


def _markdown_document() -> ResumeDocument:
    return ResumeDocument(
        basics=BasicsSection(
            full_name="Jane <Doe>",
            email="jane@example.com",
            summary=(
                "Designed the **backend architecture** for the service. "
                "Built an **AI-powered content** filter. "
                "<script>alert(1)</script>"
            ),
        ),
        sections=ResumeSections(
            experience=[
                ExperienceItem(
                    title="Engineer **II**",
                    company="SyncQues & Co",
                    location="<Hyderabad>",
                    start_date="2024-01",
                    description=(
                        "- Contributed a fix to the **FastAPI Redis SDK**.\n"
                        "- Shipped **version 8.0.1** of **prometheus-fastapi-instrumentator**.\n"
                        "- \n"
                        "- kept the third bullet"
                    ),
                )
            ],
            education=[
                EducationItem(
                    institution="**State** University",
                    degree="B.Tech",
                    gpa="3.8",
                    description="Coursework in **distributed systems**.",
                )
            ],
            projects=[
                ProjectItem(
                    title="Export <service>",
                    description="Built **pipelines**\nCut latency",
                    technologies=["FastAPI", "C++"],
                )
            ],
            achievements=[
                AchievementItem(
                    title="**Award**",
                    organization="ACM",
                    description="Recognized for **reliability** work.",
                )
            ],
            custom=[
                CustomSection(
                    id="oss-1",
                    title="Open Source <Contributor>",
                    items=[
                        CustomSectionEntry(
                            title="Open Source Contributor",
                            subtitle="**Redis**",
                            description=(
                                "- Contributed a production fix to the **FastAPI Redis SDK**, "
                                "wiring 'REDIS_OTEL_ENABLED'."
                            ),
                        )
                    ],
                )
            ],
            skills=SkillsSection(
                categorized={"Languages": ["C++", "Node.js", "**Python**"]},
                flat=["C++", "Node.js"],
            ),
            section_order=["custom:oss-1", "experience", "education", "projects", "achievements", "skills"],
        ),
        metadata=ResumeDocumentMetadata(generated_at=datetime.now(timezone.utc).isoformat()),
    )


@pytest.mark.parametrize("template_id", sorted(template_ids()))
def test_every_template_renders_bold_and_escapes_html(template_id: str):
    html = populate_html_template(_markdown_document(), template_id=template_id)  # type: ignore[arg-type]

    assert "<strong>backend architecture</strong>" in html
    assert "<strong>AI-powered content</strong>" in html
    assert "<strong>FastAPI Redis SDK</strong>" in html
    assert "<strong>prometheus-fastapi-instrumentator</strong>" in html
    assert "<strong>version 8.0.1</strong>" in html
    assert "<strong>Redis</strong>" in html
    assert "<strong>pipelines</strong>" in html
    assert "<strong>distributed systems</strong>" in html
    assert "<strong>reliability</strong>" in html
    assert "<strong>II</strong>" in html
    assert "<strong>State</strong>" in html
    assert "<strong>Award</strong>" in html
    assert "REDIS_OTEL_ENABLED" in html
    assert "**" not in html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "Jane &lt;Doe&gt;" in html or "JANE &lt;DOE&gt;" in html
    assert "Jane <Doe>" not in html
    assert "JANE <DOE>" not in html
    assert "SyncQues &amp; Co" in html
    assert "&lt;Hyderabad&gt;" in html
    assert "Open Source &lt;Contributor&gt;" in html
    assert "Export &lt;service&gt;" in html
    assert 'class="entry-bullets"' in html
    assert "font-weight: 700" in html
    assert "C++" in html
    assert "Node.js" in html
    assert "<strong>Python</strong>" in html


