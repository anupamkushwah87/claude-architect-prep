"""Markdown -> HTML for trusted, admin-authored content (lessons, questions, revision notes)."""
import markdown as _md

from .content_loader import REQUIRED_SECTIONS, split_sections

_EXT = ["fenced_code", "tables", "sane_lists", "attr_list"]


def md(text: str) -> str:
    return _md.markdown(text or "", extensions=_EXT, output_format="html")


def lesson_sections(body_md: str) -> list[dict]:
    sections = split_sections(body_md)
    ordered = [s for s in REQUIRED_SECTIONS if s in sections] + [s for s in sections if s not in REQUIRED_SECTIONS]
    return [{"title": s, "html": md(sections[s])} for s in ordered]
