"""Keep one active Codex entry per known duplicate without changing shared skills."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path


def exclusions(home: Path) -> list[Path]:
    shared = home / ".agents/skills"
    local = home / ".codex/skills"
    results: list[Path] = []
    for keep in sorted((local / "pstack/skills").glob("*/SKILL.md")):
        alternate = shared / keep.parent.name / "SKILL.md"
        if not alternate.is_file() or keep.samefile(alternate):
            continue
        if keep.read_bytes() == alternate.read_bytes():
            results.append(alternate)

    keep = local / ".system/skill-creator/SKILL.md"
    alternate = shared / "skill-creator/SKILL.md"
    if (
        alternate.is_file()
        and keep.is_file()
        and not keep.samefile(alternate)
        and all(
            re.search(r"(?m)^name:\s*skill-creator\s*$", p.read_text(encoding="utf-8"))
            for p in (alternate, keep)
        )
    ):
        results.append(alternate)
    return results


def render(home: Path) -> str:
    blocks = [
        "[[skills.config]]\npath = "
        + json.dumps("~/" + p.relative_to(home).as_posix())
        + "\nenabled = false\n"
        for p in exclusions(home)
    ]
    if not blocks:
        return ""
    return (
        "# BEGIN Codex duplicate skills\n"
        + "\n".join(blocks)
        + "# END Codex duplicate skills\n"
    )


def refresh(home: Path) -> None:
    """Refresh just our own generated block. Leave hand-managed entries untouched."""
    path = home / ".codex/config.toml"
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        return
    before = path.read_bytes()
    text = before.decode("utf-8")
    start = "# BEGIN Codex duplicate skills"
    end = "# END Codex duplicate skills"
    if text.count(start) != text.count(end) or text.count(start) > 1:
        raise RuntimeError("review duplicate skill markers in config.toml")
    block = render(home)
    if start in text:
        base, _, tail = text.partition(start)
        existing, marker, rest = tail.partition(end)
        for line in existing.splitlines():
            if line.strip() and not (
                line in ("[[skills.config]]", "enabled = false")
                or re.fullmatch(r'path = "~/.agents/skills/[^/]+/SKILL.md"', line)
            ):
                raise RuntimeError("hand-edited skill block, review config.toml")
        if not marker:
            raise RuntimeError("unexpected duplicate skill marker order")
        updated = base + block + rest.removeprefix("\r").removeprefix("\n")
    elif block and "[[skills.config]]" not in text:
        updated = text.rstrip() + "\n\n" + block
    else:
        return
    if before == updated.encode():
        return
    if sys.version_info >= (3, 11):
        import tomllib

        tomllib.loads(updated)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(updated.encode())
    try:
        if path.read_bytes() != before:
            raise RuntimeError("Codex configuration changed during sync, retry")
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
