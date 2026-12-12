"""Parse the files in content/ into plain Python dicts and validate them.

Formats (all human-editable):
* blueprint.json, days.json, flashcards.json
* lessons/*.md   -> front matter between '---' lines, then Markdown with nine '## ' sections
* questions/*.txt -> blocks that start with '=== <ID>' (format documented in content/questions/FORMAT.md)
"""
import json
import re
from pathlib import Path

REQUIRED_SECTIONS = [
    "Simple explanation", "Learn", "Real-world example", "Architecture", "Python code",
    "Hands-on exercise", "Common mistakes", "Exam tips", "Summary",
]


class ContentError(ValueError):
    pass


def _value(raw: str):
    raw = raw.strip()
    if raw[:1] in "[{" or re.fullmatch(r"-?\d+(\.\d+)?", raw):
        return json.loads(raw)
    return raw


def parse_lesson(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ContentError(f"{path.name}: missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if line.strip():
            k, _, v = line.partition(":")
            meta[k.strip()] = _value(v)
    body = m.group(2).strip()
    sections = split_sections(body)
    missing = [s for s in REQUIRED_SECTIONS if s not in sections]
    if missing:
        raise ContentError(f"{path.name}: missing sections {missing}")
    for name in REQUIRED_SECTIONS:
        if len(sections[name].split()) < 25:
            raise ContentError(f"{path.name}: section '{name}' is too short to be real content")
    for key in ("slug", "title", "day", "domain", "objectives"):
        if key not in meta:
            raise ContentError(f"{path.name}: front matter needs '{key}'")
    meta["body_md"] = body
    return meta


def split_sections(body: str) -> dict:
    """Split Markdown on level-2 headings. Returns {heading: markdown}."""
    out, current, buf = {}, None, []
    in_code = False
    for line in body.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if not in_code and line.startswith("## "):
            if current:
                out[current] = "\n".join(buf).strip()
            current, buf = line[3:].strip(), []
        else:
            buf.append(line)
    if current:
        out[current] = "\n".join(buf).strip()
    return out


_OPT = re.compile(r"^([A-F])(\*?)\)\s+(.*?)\s+\|\|\s+(.*)$")


def parse_questions(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"^=== ", text, flags=re.M)[1:]
    questions = []
    for block in blocks:
        lines = block.rstrip().splitlines()
        qid = lines[0].strip()
        q = {"id": qid, "options": [], "correct": []}
        mode, stem = "head", []
        for line in lines[1:]:
            if mode == "head":
                if line.strip() == "Q:":
                    mode = "stem"
                    continue
                if line.strip():
                    k, _, v = line.partition(":")
                    q[k.strip()] = v.strip()
                continue
            m = _OPT.match(line)
            if m:
                mode = "opts"
                key, star, opt_text, why = m.groups()
                q["options"].append({"key": key, "text": opt_text, "why": why})
                if star:
                    q["correct"].append(key)
                continue
            if line.startswith("EXPLAIN:"):
                q["explanation"] = line[8:].strip()
                mode = "explain"
                continue
            if line.startswith("TRAP:"):
                q["trap"] = line[5:].strip()
                mode = "trap"
                continue
            if mode == "stem":
                stem.append(line)
            elif mode == "explain" and line.strip():
                q["explanation"] += " " + line.strip()
            elif mode == "trap" and line.strip():
                q["trap"] += " " + line.strip()
            elif line.strip():
                raise ContentError(f"{path.name} {qid}: unexpected line: {line[:60]}")
        q["stem"] = "\n".join(stem).strip()
        q["type"] = q.get("type", "single")
        _validate_question(path.name, q)
        questions.append(q)
    return questions


def _validate_question(fname: str, q: dict) -> None:
    where = f"{fname} {q['id']}"
    for key in ("objective", "difficulty", "stem", "explanation", "trap"):
        if not q.get(key):
            raise ContentError(f"{where}: missing {key}")
    if len(q["options"]) < 4:
        raise ContentError(f"{where}: needs at least 4 options")
    if q["type"] == "single" and len(q["correct"]) != 1:
        raise ContentError(f"{where}: single-answer question must have exactly 1 correct option")
    if q["type"] == "multi" and len(q["correct"]) < 2:
        raise ContentError(f"{where}: multiple-response question needs 2+ correct options")
    if q["difficulty"] not in ("easy", "medium", "hard"):
        raise ContentError(f"{where}: difficulty must be easy/medium/hard")
    keys = [o["key"] for o in q["options"]]
    if len(set(keys)) != len(keys):
        raise ContentError(f"{where}: duplicate option keys")
    if not set(q["correct"]) <= set(keys):
        raise ContentError(f"{where}: correct answer {q['correct']} is not one of the options {keys}")


def load_all(content_dir: Path) -> dict:
    blueprint = json.loads((content_dir / "blueprint.json").read_text(encoding="utf-8"))
    days = json.loads((content_dir / "days.json").read_text(encoding="utf-8"))
    flashcards = json.loads((content_dir / "flashcards.json").read_text(encoding="utf-8"))
    lessons = [parse_lesson(p) for p in sorted((content_dir / "lessons").glob("*.md"))]
    questions = []
    for p in sorted((content_dir / "questions").glob("*.txt")):
        questions.extend(parse_questions(p))

    objective_ids = {o["id"] for d in blueprint["domains"] for o in d["objectives"]}
    lesson_slugs = {l["slug"] for l in lessons}
    seen = set()
    for q in questions:
        if q["id"] in seen:
            raise ContentError(f"duplicate question id {q['id']}")
        seen.add(q["id"])
        if q["objective"] not in objective_ids:
            raise ContentError(f"{q['id']}: unknown objective {q['objective']}")
    for l in lessons:
        for o in l["objectives"]:
            if o not in objective_ids:
                raise ContentError(f"lesson {l['slug']}: unknown objective {o}")
    for d in days:
        for s in d["lessons"]:
            if s not in lesson_slugs:
                raise ContentError(f"day {d['id']}: unknown lesson {s}")
    return {"blueprint": blueprint, "days": days, "flashcards": flashcards,
            "lessons": lessons, "questions": questions}
