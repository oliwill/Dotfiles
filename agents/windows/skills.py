"""Inventory, isolate and restore only reviewed Windows skill entries. Never unlink a target."""
import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HOME = Path.home()
ARCHIVES = HOME / "AppData/Local/Dotfiles/SkillArchives"
CLIENTS = (".cursor", ".factory", ".moltbot", ".openclaw", ".qwen", ".zencoder", ".codeium/windsurf")
TARGETS = (".agents/skills", ".claude/skills", ".pi/agent/skills")
PLACEHOLDERS = {"ai-evals", "analyzing-user-feedback", "behavioral-product-design",
                "brand-storytelling", "generative-ui", "hormuz-strait", "trade",
                "vercel-composition-patterns"}


def insist(ok):
    if not ok:
        raise RuntimeError("Skill entry or backup changed; inspect before retrying")


def physical(path):
    return path.resolve(strict=True) == path and not path.is_junction() and not path.is_symlink()


def target(path):
    return Path(os.readlink(path).removeprefix("\\\\?\\"))


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def existing(path):
    return os.path.lexists(path)


def fingerprint(path):
    if path.is_junction():
        return "junction:" + str(target(path))
    if path.is_file() and physical(path):
        return "file:" + digest(path)
    insist(path.name == "arc" and physical(path))
    files = list(path.iterdir())
    insist(files and all(f.is_file() and physical(f) and f.suffix == ".md" for f in files))
    data = sorted((f.name, digest(f)) for f in files)
    return "folder:" + hashlib.sha256(repr(data).encode()).hexdigest()


def inventory():
    common = HOME / ".agents/skills"
    codex = HOME / ".codex/skills"
    library = HOME / ".config/magpie/library/skills"
    plugin = codex.parent / "plugins/cache/t3-pstack/t3-pstack/2.11.0/skills"
    insist(physical(common) and physical(codex))
    for root in CLIENTS:
        folder = HOME / root / "skills"
        if not folder.exists():
            continue
        insist(physical(folder))
        for p in folder.iterdir():
            if p.is_junction() and not p.exists() and target(p) == common / p.name and not existing(common / p.name):
                yield p, "broken"
    for root in TARGETS:
        folder = HOME / root
        if not folder.exists():
            continue
        insist(physical(folder))
        for name in sorted(PLACEHOLDERS):
            p = folder / name
            if p.is_file() and physical(p) and p.stat().st_size < 150:
                v = p.read_text("utf-8").strip()
                if v in ("/Users/al/.cc-switch/skills/" + name, "../../.agents/skills/" + name):
                    yield p, "placeholder"
    for p in codex.iterdir():
        dup = common / p.name
        if p.is_junction():
            dest = target(p)
            if dest == library / p.name and (dup / "SKILL.md").is_file() and physical(dup):
                if (p / "SKILL.md").is_file() and digest(p / "SKILL.md") == digest(dup / "SKILL.md"):
                    yield p, "shared"
            elif dest == codex.parent / "pstack/skills" / p.name and (plugin / p.name / "SKILL.md").is_file():
                if p.name != "make-bot-ui" and (p / "SKILL.md").is_file():
                    yield p, "pstack"
        elif p.name == "arc" and p.is_dir() and dup.is_dir() and fingerprint(p) == fingerprint(dup):
            yield p, "arc"


def safe_path(path):
    rel = path.relative_to(HOME)
    roots = {Path(q) for q in TARGETS} | {Path(".codex/skills")} | {Path(q) / "skills" for q in CLIENTS}
    insist(rel.parent in roots and re.fullmatch(r"[A-Za-z0-9_.-]+", path.name) and
           ".." not in rel.parts and physical(path.parent))


def move(path, dst, expected):
    insist(not existing(dst) and fingerprint(path) == expected)
    dst.parent.mkdir(parents=True, exist_ok=True)
    insist(physical(dst.parent) and path.drive == dst.drive)
    path.rename(dst)
    insist(fingerprint(dst) == expected and not existing(path))


def restore(root):
    insist(root.parent == ARCHIVES and physical(root))
    plan = json.loads((root / "manifest.json").read_text("utf-8"))
    todo = []
    for name, kind, fp in plan:
        dest = HOME / name
        original = root / "entries" / name
        safe_path(dest)
        if existing(original):
            insist(physical(original.parent) and not existing(dest) and fingerprint(original) == fp)
            todo.append((original, dest, fp))
        else:
            insist(existing(dest) and fingerprint(dest) == fp)
    for original, dest, fp in reversed(todo):
        move(original, dest, fp)
    print("[skills] restored", len(todo))


def isolate(counts):
    prepared = []
    for p, kind in inventory():
        safe_path(p)
        prepared.append((p.relative_to(HOME).as_posix(), kind, fingerprint(p)))
    actual = Counter(row[1] for row in prepared)
    insist(dict(actual) == counts)
    if not prepared:
        return
    root = ARCHIVES / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    insist(root.resolve() == root)
    root.mkdir(parents=True)
    (root / "manifest.json").write_text(json.dumps(prepared, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        for name, kind, fp in prepared:
            p = HOME / name
            safe_path(p)
            move(p, root / "entries" / name, fp)
    except BaseException:
        restore(root)
        raise
    print("[skills] archived", root.name, dict(actual))


if __name__ == "__main__":
    insist(os.name == "nt")
    if len(sys.argv)==1:
        print(dict(Counter(k for p,k in inventory())))
    elif sys.argv[1]=="restore" and len(sys.argv)==3 and re.fullmatch(r"\d{8}-\d{6}-\d{6}",sys.argv[2]):
        restore(ARCHIVES / sys.argv[2])
    elif sys.argv[1]=="isolate" and len(sys.argv)==3:
        isolate(json.loads(sys.argv[2]))
    else:
        raise SystemExit("skills.py [isolate counts-json | restore timestamp]")
