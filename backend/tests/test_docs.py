"""M2 validation tests for control HTML, treatment Markdown, and llms.txt."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from backend.config import PROJECT_ROOT
from backend.student_api import VALID_BRANCHES

CONTROL_HTML = PROJECT_ROOT / "docs" / "control" / "index.html"
TREATMENT_MD = PROJECT_ROOT / "docs" / "treatment" / "index.md"
LLMS_TXT = PROJECT_ROOT / "docs" / "treatment" / "llms.txt"

SHARED_REQUIRED_FACTS = [
    "/v1",
    "/v1/students",
    "/v1/students/{id}",
    "X-API-Key",
    "sk_demo_docslab",
    "application/json",
    "name",
    "email",
    "branch",
    *VALID_BRANCHES,
    "stu_",
    "created_at",
    "201",
    "200",
    "401",
    "404",
    "409",
    "422",
    "unauthorized",
    "duplicate_email",
    "not_found",
    "empty_body",
    "invalid_json",
    "invalid_payload",
    "missing_field",
    "extra_field",
    "invalid_name",
    "invalid_email",
    "invalid_branch",
    "code",
    "message",
    "field",
]


class _HTMLValidator(HTMLParser):
    VOID_ELEMENTS = frozenset({"meta", "link", "br", "hr", "img", "input"})

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.tags_seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs) -> None:  # type: ignore[override]
        self.tags_seen.add(tag)
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:  # type: ignore[override]
        if tag in self.VOID_ELEMENTS:
            return
        assert self.stack and self.stack[-1] == tag, f"Unbalanced HTML tag </{tag}>; stack={self.stack}"
        self.stack.pop()


def _read_utf8_no_bom(path: Path) -> str:
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"{path} must not contain a UTF-8 BOM"
    return raw.decode("utf-8")


def test_docs_exist_and_have_identical_facts() -> None:
    for doc_path in (CONTROL_HTML, TREATMENT_MD, LLMS_TXT):
        assert doc_path.is_file(), f"Missing doc file: {doc_path}"

    control_text = _read_utf8_no_bom(CONTROL_HTML)
    treatment_text = _read_utf8_no_bom(TREATMENT_MD)

    for fact in SHARED_REQUIRED_FACTS:
        assert fact in control_text, f"Control HTML missing required fact: {fact!r}"
        assert fact in treatment_text, f"Treatment MD missing required fact: {fact!r}"


def test_control_html_is_valid_reference_without_worked_examples() -> None:
    html_text = _read_utf8_no_bom(CONTROL_HTML)
    validator = _HTMLValidator()
    validator.feed(html_text)
    validator.close()
    assert validator.stack == [], f"Unclosed HTML tags: {validator.stack}"
    assert {"html", "head", "body", "table", "thead", "tbody", "tr", "th", "td"}.issubset(
        validator.tags_seen
    )
    # Control must stay a terse reference with no worked JSON examples or workflow guide
    assert '"branch": "CSE"' not in html_text
    assert '"data": {' not in html_text
    assert "```" not in html_text


def test_treatment_markdown_has_examples_fixes_and_workflow() -> None:
    md_text = _read_utf8_no_bom(TREATMENT_MD)
    assert "```json" in md_text
    assert "## End-to-End Workflow: Create Then Fetch" in md_text
    assert "### Common Errors & Fixes" in md_text
    assert '"X-API-Key": "sk_demo_docslab"' in md_text
    assert '"branch": "CSE"' in md_text
    assert '"data": {' in md_text


def test_llms_txt_matches_llmstxt_org_spec_and_resolves_links() -> None:
    llms_text = _read_utf8_no_bom(LLMS_TXT)
    non_empty = [line.strip() for line in llms_text.splitlines() if line.strip()]
    assert non_empty[0].startswith("# "), "llms.txt must start with an H1 title"
    assert non_empty[1].startswith("> "), "llms.txt must include a blockquote summary right after H1"

    h2_sections: dict[str, list[str]] = {}
    current_h2: str | None = None
    for line in non_empty[2:]:
        if line.startswith("## "):
            current_h2 = line[3:].strip()
            h2_sections.setdefault(current_h2, [])
        elif line.startswith("- "):
            assert current_h2 is not None, f"List item outside H2 section: {line}"
            h2_sections[current_h2].append(line)
        else:
            assert current_h2 is None, f"Unexpected non-list line inside H2 '{current_h2}': {line}"

    assert len(h2_sections) >= 2
    assert "Optional" in h2_sections, "llms.txt must include an '## Optional' section"

    item_pattern = re.compile(r"^- \[([^\]]+)\]\(([^)]+)\): (.+)$")
    treatment_headings = {
        re.sub(r"[^a-z0-9\s-]", "", line.lstrip("#").strip().lower()).replace(" ", "-")
        for line in _read_utf8_no_bom(TREATMENT_MD).splitlines()
        if line.startswith("#")
    }

    for section_name, items in h2_sections.items():
        assert items, f"H2 section '{section_name}' must not be empty"
        for item in items:
            match = item_pattern.match(item)
            assert match is not None, f"Invalid llms.txt link item syntax: {item}"
            target = match.group(2)
            rel_path, _, anchor = target.partition("#")
            resolved = (LLMS_TXT.parent / rel_path).resolve()
            assert resolved.is_file(), f"Broken llms.txt link target: {target}"
            if anchor:
                assert anchor in treatment_headings, f"Missing anchor #{anchor} in {rel_path}"
