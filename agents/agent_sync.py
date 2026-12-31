"""Synchronize tracked agent sources, keeping each device's runtime state local."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from codex_skills import refresh

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
WINDOWS = sys.argv[1] == "windows" if len(sys.argv) > 1 else os.name == "nt"
SKIP = {".git", "node_modules", "__pycache__", ".DS_Store", "secrets.env"}
PLACEHOLDER = re.compile(r"__([A-Z0-9_]+)__")


def git(*args, timeout=30, check=True):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        check=False,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    )
    if check and result.returncode:
        # Git errors can include URLs with credentials.
        raise RuntimeError(
            f"git {args[0]} failed ({result.returncode}), check the branch and working tree"
        )
    return result


def value(*args):
    return git(*args).stdout.decode().strip()


def names(*args):
    return [s.decode() for s in git(*args).stdout.split(b"\0") if s]


def atomic(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.chmod(tmp.name, mode)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@contextlib.contextmanager
def locked(path):
    # OS locks are released even after interruption. Keep the lock file in .git.
    with path.open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("another sync is active") from exc
        yield


def safe(path, base):
    parts = path.relative_to(base).parts
    return not any(
        part in SKIP
        or part.startswith(".env")
        or part in ("..", ".")
        or base.joinpath(*parts[: i + 1]).is_symlink()
        for i, part in enumerate(parts)
    )


def targets(name):
    suffix = "-windows" if WINDOWS else ""
    mapping = {
        "codex/AGENTS.md": ".codex/AGENTS.md",
        f"codex/config{suffix}.toml.tmpl": ".codex/config.toml",
        f"claude/settings{suffix}.json": ".claude/settings.json",
        "claude/CLAUDE.md": ".claude/CLAUDE.md",
        "pi/settings.json": ".pi/agent/settings.json",
        "pi/models.json.tmpl": ".pi/agent/models.json",
        "omp/config.yml": ".omp/agent/config.yml",
        "omp/models.yml.tmpl": ".omp/agent/models.yml",
        "paseo/config.json": ".paseo/config.json",
        "gemini/GEMINI.md": ".gemini/GEMINI.md",
    }
    if not WINDOWS and (HOME / ".config/fish").is_dir():
        mapping["fish/dotsync.fish"] = ".config/fish/conf.d/dotsync.fish"
    if name in mapping:
        yield HOME / mapping[name]
    elif name.startswith("skills/") and name.count("/") >= 2:
        for folder in [".agents", ".pi/agent", ".claude"]:
            yield HOME / folder / name
    elif name.startswith("claude/rules/"):
        yield HOME / ("." + name)
    if name == "gemini/GEMINI.md":
        for folder in (HOME / ".t3/userdata/providers/antigravity").glob("*"):
            if folder.is_dir():
                yield folder / "GEMINI.md"


def render(data, *, codex=False):
    text = data.decode()
    keys = set(PLACEHOLDER.findall(text))
    if not keys:
        return data
    secrets = Path(os.getenv("SECRETS_FILE", HOME / ".config/dotfiles/secrets.env"))
    values = {}
    if secrets.is_file():
        for line in secrets.read_text(encoding="utf-8").splitlines():
            key, _, raw = line.strip().removeprefix("export ").partition("=")
            if key.strip() in keys:
                raw = raw.strip()
                if raw[:1] in ("'", '"') and raw[-1:] == raw[:1]:
                    raw = raw[1:-1]
                values[key.strip()] = raw
    for key in keys:
        values[key] = os.getenv(key) or values.get(key)
    if codex:
        # Each credential-backed MCP is optional on a new machine.
        blocks = re.split(r"(?m)(?=^\[)", text)

        def owner(section):
            match = re.match(r"\[mcp_servers\.([^].]+)", section)
            return match[1] if match else ""

        skipped = {
            owner(section)
            for section in blocks
            if owner(section)
            and any(not values[k] for k in PLACEHOLDER.findall(section))
        }
        if skipped:
            print(
                "[dotsync] missing local variables, omitted MCP:",
                ", ".join(sorted(skipped)),
                file=sys.stderr,
            )
            text = "".join(
                section for section in blocks if owner(section) not in skipped
            )
    for key in PLACEHOLDER.findall(text):
        if not values[key]:
            raise ValueError("missing local variable " + key)
    return PLACEHOLDER.sub(
        lambda m: json.dumps(values[m[1]], ensure_ascii=False)[1:-1], text
    ).encode()


def apply(paths, previous=None):
    changes = 0
    conflicts = []
    for path in paths:
        if not path.startswith("agents/"):
            continue
        src = ROOT / path
        dests = list(targets(path[7:]))
        if not dests or not safe(src, ROOT) or not src.is_file():
            continue  # Never delete local files because of remote removals.
        data = src.read_bytes()
        for dest in dests:
            if not safe(dest, HOME):
                continue  # Another installer owns this path.
            if dest.exists():
                if not dest.is_file():
                    conflicts.append(path)
                    continue
                if path.endswith(".tmpl"):
                    continue  # Templates bootstrap only. Never replace a live runtime.
                current = dest.read_bytes()
                if current == data:
                    continue
                if not previous:
                    conflicts.append(path)
                    continue
                old = git("show", f"{previous}:{path}", check=False)
                if old.returncode or (
                    old.stdout != current
                    and (
                        b"\0" in current
                        or old.stdout != current.replace(b"\r\n", b"\n")
                    )
                ):
                    conflicts.append(path)
                    continue
            if path.endswith(".tmpl"):
                try:
                    data = render(data, codex=path.startswith("agents/codex/"))
                except ValueError as exc:
                    print(f"[dotsync] skipped {path}: {exc}", file=sys.stderr)
                    conflicts.append(path)
                    continue
            mode = 0o700 if os.access(src, os.X_OK) else 0o600
            atomic(dest, data, mode)
            changes += 1
    if changes:
        print(f"[dotsync] applied {changes} files")
    if conflicts:
        print(
            f"[dotsync] kept {len(conflicts)} local conflicts, first: {conflicts[0]}",
            file=sys.stderr,
        )
    return not conflicts


def sync(state):
    git(
        "fetch",
        "--quiet",
        "--no-tags",
        "--no-recurse-submodules",
        "origin",
        "refs/heads/main:refs/remotes/origin/main",
        timeout=20,
    )
    head = value("rev-parse", "HEAD")
    remote = value("rev-parse", "origin/main")
    pending = state / "dotsync.pending"
    base = pending.read_text().strip() if pending.exists() else head
    if head != remote:
        git("merge-base", "--is-ancestor", head, remote)
        changed = set(names("diff", "--name-only", "-z", head, remote))
        dirty = set(names("diff", "--name-only", "-z", "HEAD"))
        dirty.update(names("ls-files", "--others", "--exclude-standard", "-z"))
        if dirty & changed:
            raise RuntimeError("incoming changes overlap local edits, merge them first")
        atomic(pending, base.encode())
        git("merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", remote)
    if base != remote:
        paths = names("diff", "--name-only", "-z", base, remote, "--", "agents/")
        if set(paths) & set(names("diff", "--name-only", "-z", "HEAD")):
            raise RuntimeError("pending files have local changes")
        if not apply(paths, base):
            raise RuntimeError(
                "local changes preserved, resolve conflicts then rerun sync"
            )
        pending.unlink(missing_ok=True)
    print("[dotsync] aligned", remote[:10])


def check_source(path, content):
    source = ROOT / path
    if (
        not path.startswith("agents/")
        or not safe(source, ROOT)
        or source.is_dir()
        or Path(path).as_posix() != path
        or any(c in path for c in "*?[]:\\")
        or path.endswith((".pem", ".key", ".p12"))
    ):
        raise RuntimeError("select regular files inside agents/ only")
    if not content:
        return
    # Inspect candidate text in memory before staging. Never log matched text.
    text = content.decode("utf-8", errors="ignore")
    if re.search(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|ghp_|github_pat_)[A-Za-z0-9_-]{18,}",
        text,
    ):
        raise RuntimeError(f"possible credential in {path}")
    if path.endswith((".tmpl", ".toml", ".yml", ".yaml", ".json", ".jsonc", ".ini")):
        for line in text.splitlines():
            # Header helpers read their credentials from a local file.
            if (
                line.lstrip().startswith("http_headers_helper =")
                and path.endswith(".toml.tmpl")
                and ("Get-Content" in line or "/usr/bin/awk" in line)
            ):
                continue
            for match in re.finditer(
                r"(?i)(?:api[_-]?key|auth[_-]?token|bearer[_-]?token|password|secret|authorization)"
                r'["\x27]?\s*[:=]\s*["\x27]?([^"\x27,}]+)',
                line,
            ):
                raw = match[1].strip()
                if raw and not re.fullmatch(
                    r"(?:Bearer )?__[A-Z0-9_]+__|(?:Bearer )?\$\{[A-Z0-9_]+", raw
                ):
                    raise RuntimeError(
                        f"credential field requires a placeholder in {path}"
                    )


def push(args):
    staged = names("diff", "--cached", "--name-only", "-z")
    selected = args.only or args.collect or staged
    if not selected:
        print(
            "[dotsync] no staged files, use --only for sources or --collect for live instructions"
        )
        return
    if set(selected) & set(staged) & set(names("diff", "--name-only", "-z")):
        raise RuntimeError("partially staged files require review")
    if value("ls-remote", "--exit-code", "origin", "refs/heads/main").split()[
        0
    ] != value("rev-parse", "HEAD"):
        raise RuntimeError(
            "local and remote HEAD differ, sync or review the unpublished commit"
        )
    copies = {}
    for path in selected:
        check_source(path, b"")
        src = ROOT / path
        data = src.read_bytes() if src.is_file() else b""
        if args.collect:
            if not (
                path
                in (
                    "agents/codex/AGENTS.md",
                    "agents/claude/CLAUDE.md",
                    "agents/gemini/GEMINI.md",
                )
                or path.startswith(("agents/skills/", "agents/claude/rules/"))
            ):
                raise RuntimeError(
                    "only instructions, rules and skill files may be collected"
                )
            live = next(targets(path[7:]))
            if src.exists() and not names("ls-files", "-z", "--", path):
                raise RuntimeError(f"untracked source already exists: {path}")
            if (
                not safe(live, HOME)
                or not live.is_file()
                or path in staged
                or git("diff", "--quiet", "HEAD", "--", path, check=False).returncode
            ):
                raise RuntimeError(f"review source and live path for {path}")
            data = live.read_bytes()
            copies[src] = data
        check_source(path, data)
    for path, data in copies.items():
        atomic(path, data, 0o644)
    git("add", "--", *selected)
    if git("diff", "--cached", "--quiet", "--", *selected, check=False).returncode == 0:
        print("[dotsync] no changes")
        return
    git("diff", "--cached", "--check", "--", *selected)
    git("commit", "--quiet", "--only", "-m", args.message, "--", *selected)
    commit = value("rev-parse", "HEAD")
    git(
        "push",
        "--quiet",
        "--no-follow-tags",
        "origin",
        commit + ":refs/heads/main",
        timeout=60,
    )
    if (
        value("ls-remote", "--exit-code", "origin", "refs/heads/main").split()[0]
        != commit
    ):
        raise RuntimeError("verify remote HEAD before continuing")
    print("[dotsync] verified origin/main", commit[:10])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=["windows", "mac", "linux"])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync")
    install = commands.add_parser("apply")
    install.add_argument("--only", nargs="+")
    publish = commands.add_parser("push")
    publish.add_argument(
        "message", nargs="?", default="Sync selected agent configuration"
    )
    group = publish.add_mutually_exclusive_group()
    group.add_argument("--only", nargs="+")
    group.add_argument("--collect", nargs="+")
    args = parser.parse_args()
    if Path(value("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise RuntimeError("unexpected repository")
    state = Path(value("rev-parse", "--absolute-git-dir"))
    with locked(state / "dotsync.lock"):
        try:
            if args.command == "apply":
                paths = names("ls-files", "-z", "--", *(args.only or ["agents/"]))
                if args.only and set(args.only) != set(paths):
                    raise RuntimeError("--only requires tracked file paths")
                if not apply(paths):
                    raise RuntimeError(
                        "some targets were preserved or not installed, see above"
                    )
                if not args.only or any(
                    p.startswith(("agents/skills/", "agents/codex/config"))
                    for p in paths
                ):
                    refresh(HOME)
                return
            if value("branch", "--show-current") != "main":
                raise RuntimeError("run on main only")
            if args.command == "push":
                push(args)
            else:
                sync(state)
                refresh(HOME)
                atomic(
                    state / "dotsync.status",
                    ("ok " + value("rev-parse", "HEAD") + "\n").encode(),
                )
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            if args.command == "sync":
                atomic(state / "dotsync.status", (f"error: {exc}\n").encode())
            raise


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"[dotsync] {error}")
