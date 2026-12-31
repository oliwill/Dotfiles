"""Windows-only Dotfiles overlay. Run via the three agents/*.sh entry points."""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

AGENTS = Path(__file__).resolve().parents[1]
REPO = AGENTS.parent
HOME = Path.home()
BRANCH = "codex/windows-agent-sync"
TEMPLATE = AGENTS / "codex/config-windows.toml.tmpl"
LOCAL = HOME / ".codex/config.toml"
STATE = HOME / "AppData/Local/Dotfiles"
SETTINGS = ("model", "model_provider", "model_reasoning_effort", "forced_login_method")
SAFE_PATHS = ("agents/windows", "agents/omp/config-windows.yml",
              "agents/codex/config-windows.toml.tmpl", "agents/apply.sh",
              "agents/sync.sh", "agents/push.sh")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def git(*args, check=True, timeout=30):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=REPO, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    require(not check or not result.returncode, "Git operation failed: " + args[0])
    return result


def ref(name):
    return git("rev-parse", "--verify", name).stdout.decode().strip()


def clean():
    return not git("status", "--porcelain", "--untracked-files=normal").stdout


def write(path, data, expected=None):
    """Do not redirect writes via a reparse point or clobber concurrent edits."""
    require(not path.is_symlink() and not path.is_junction(), "refusing linked destination")
    if path.exists() and path.read_bytes() == data:
        return False
    require(path.resolve() == path, "destination through a link")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    staged = Path(temp.name)
    try:
        if expected is None:
            require(not os.path.lexists(path), "destination already exists")
            staged.rename(path)
        else:
            require(path.read_bytes() == expected, "destination changed during sync")
            staged.replace(path)
    finally:
        if staged.exists():
            staged.unlink()
    return True


def settings(text, source):
    """Edit only portable defaults and explicit MCP switches. Preserve all other lines."""
    root = True
    server = None
    done = set()
    output = []
    endings = "\r\n" if "\r\n" in text else "\n"

    def finish():
        if server and server not in done:
            flag = source.get("mcp_servers", {}).get(server, {}).get("enabled")
            if isinstance(flag, bool):
                output.append("enabled = " + str(flag).lower() + endings)

    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            finish()
            root = False
            header = re.fullmatch(r'\[mcp_servers\.("?[@\w-]+"?)\]', line.strip())
            server = header[1].strip('"') if header else None
        pair = re.match(r"^(\w+)\s*=", line)
        if pair:
            key = pair[1]
            value = None
            if root and key in SETTINGS:
                value = source.get(key)
                if value is not None:
                    require(isinstance(value, str) and re.fullmatch(r"[\w./:+-]{1,96}", value),
                            "unsupported default")
            elif server and key == "enabled":
                done.add(server)
                value = source.get("mcp_servers", {}).get(server, {}).get(key)
                require(value is None or isinstance(value, bool), "invalid MCP switch")
            if value is not None and tomllib.loads(line).get(key) != value:
                line = key + " = " + json.dumps(value) + endings
        output.append(line)
    finish()
    result = "".join(output)
    tomllib.loads(result)
    return result


def render_new(text):
    # First install only. Do not run a shell on the secrets file.
    secret_file = HOME / ".config/dotfiles/secrets.env"
    values = {}
    keys = set(re.findall(r"__([A-Z][A-Z0-9_]*)__", text))
    if secret_file.is_file():
        for line in secret_file.read_text("utf-8-sig").splitlines():
            key, sep, value = line.removeprefix("export ").partition("=")
            if sep and key.strip() in keys:
                values[key.strip()] = value.strip().strip("'\"")
    for key in keys:
        value = os.environ.get(key) or values.get(key)
        require(value and re.fullmatch(r"[-A-Za-z0-9_/.+=:@]{1,4096}", value), "missing local secret")
        text = text.replace("__" + key + "__", value)
    tomllib.loads(text)
    return text


def codex(collect=False):
    template = TEMPLATE.read_bytes()
    original = template.decode("utf-8")
    if not LOCAL.exists():
        require(not collect, "no local Codex config")
        return write(LOCAL, render_new(original.replace("__WINDOWS_HOME__", HOME.as_posix()).replace(
            "__WINDOWS_PYTHON__", Path(sys.executable).as_posix())).encode())
    live = LOCAL.read_bytes()
    current = live.decode("utf-8-sig")
    if collect:
        updated = settings(original, tomllib.loads(current))
        return write(TEMPLATE, updated.encode(), template)
    result = settings(current, tomllib.loads(original))
    if result == current:
        return False
    return write(LOCAL, result.encode("utf-8-sig" if live.startswith(b"\xef\xbb\xbf") else "utf-8"), live)


def with_guidance(base, addition):
    # Never modify the common instruction file.
    start = b"<!-- windows-continuity -->"
    end = b"<!-- /windows-continuity -->"
    require(start not in base and end not in base, "Review guidance markers")
    return b"\n".join([base.rstrip(b"\r\n"), b"", start, addition.strip(), end, b""])


def distribute(previous=None):
    """Only apply new files or fast-forward files identical to the previous source."""
    written = kept = 0
    def install(source, dest, overlay=None):
        nonlocal written, kept
        if not source.is_file() or source.is_symlink():
            return
        if dest.is_symlink() or dest.is_junction() or dest.resolve() != dest:
            kept += 1
            return
        data = source.read_bytes()
        if overlay is not None:
            require(overlay.is_file() and overlay.resolve() == overlay, "Review Windows guidance")
            data = with_guidance(data, overlay.read_bytes())
        before = dest.read_bytes() if dest.is_file() else None
        if before is not None:
            if before.replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n"):
                return
            if overlay is not None and before == source.read_bytes():
                written += int(write(dest, data, before))
                return
            if not previous:
                kept += 1
                return
            old = git("show", previous + ":" + source.relative_to(REPO).as_posix(), check=False)
            if overlay is not None and not old.returncode:
                prior = git("show", previous + ":" + overlay.relative_to(REPO).as_posix(), check=False)
                if not prior.returncode:
                    old.stdout = with_guidance(old.stdout, prior.stdout)
            if old.returncode or old.stdout.replace(b"\r\n", b"\n") != before.replace(b"\r\n", b"\n"):
                kept += 1
                return
        written += int(write(dest, data, before))

    roots = ("skills", "windows/skills", "claude/rules")
    files = git("ls-files", "-z", "--", *("agents/" + root for root in roots)).stdout
    targets = (HOME / ".agents/skills", HOME / ".claude/skills", HOME / ".pi/agent/skills")
    for entry in files.decode().split("\0"):
        if not entry:
            continue
        src = REPO / entry
        if src.is_relative_to(AGENTS / "claude/rules"):
            install(src, HOME / ".claude/rules" / src.relative_to(AGENTS / "claude/rules"))
            continue
        windows = src.is_relative_to(AGENTS / "windows")
        base = AGENTS / ("windows/skills" if windows else "skills")
        rel = src.relative_to(base)
        if len(rel.parts) < 2 or not (base / rel.parts[0] / "SKILL.md").is_file():
            continue
        if any(part in {".git", ".env", ".magpie-library", "__pycache__", "node_modules"} or
               part.startswith(".env.") for part in rel.parts):
            continue
        for parent in targets[:1] if windows else targets:
            folder = parent / rel.parts[0]
            if folder.is_junction() or folder.is_symlink():
                continue
            install(src, parent / rel)
    for origin, dest in [
        ("codex/AGENTS.md", ".codex/AGENTS.md"), ("claude/CLAUDE.md", ".claude/CLAUDE.md"),
        ("pi/settings.json", ".pi/agent/settings.json"), ("gemini/GEMINI.md", ".gemini/GEMINI.md"),
        ("paseo/config.json", ".paseo/config.json"), ("omp/config-windows.yml", ".omp/agent/config.yml"),
    ]:
        overlay = AGENTS / "windows/guidance.md" if origin == "codex/AGENTS.md" else None
        install(AGENTS / origin, HOME / dest, overlay)
    print(f"[windows] installed={written} preserved={kept}")


def apply(previous=None):
    codex()
    distribute(previous)


def fetch():
    git("fetch", "--no-tags", "--no-recurse-submodules", "--no-auto-maintenance", "origin",
        "refs/heads/main:refs/remotes/origin/main",
        f"refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}", timeout=25)


def sync():
    require(clean(), "local changes, sync skipped")
    old = ref("HEAD")
    fetch()
    for upstream in ("origin/" + BRANCH, "origin/main"):
        if git("merge-base", "--is-ancestor", upstream, "HEAD", check=False).returncode == 0:
            continue
        require(clean(), "local changes while fetching")
        if not git("merge-base", "--is-ancestor", "HEAD", upstream, check=False).returncode:
            git("merge", "--ff-only", upstream)
        else:
            git("merge-tree", "--write-tree", "HEAD", upstream)
            git("merge", "--no-edit", "--no-stat", upstream)
    mark = STATE / "last-applied"
    previous = mark.read_text().strip() if mark.exists() else old
    tip = ref("HEAD")
    if tip != previous or not mark.exists():
        apply(previous)
        mark.write_text(tip + "\n")
    print("[windows] synchronized " + tip[:10])


def push():
    require(not git("diff", "--cached", "--name-only").stdout, "please review staged changes")
    codex(collect=True)
    changed = git("ls-files", "-mo", "--exclude-standard", "-z").stdout.decode().split("\0")
    for item in filter(None, changed):
        require(item in SAFE_PATHS or item.startswith("agents/windows/"), "unrelated edits, push stopped")
        f = REPO / item
        require(f.is_file() and f.resolve() == f and f.suffix in
                {".py", ".md", ".tmpl", ".sh", ".yml", ".ps1"}, "review file type first")
        text = f.read_text(encoding="utf-8-sig")
        require(not re.search(r'(?i)\b(?:gh[pousr]_|sk-[A-Za-z0-9_-]{12})|-----BEGIN [A-Z ]*PRIVATE KEY', text),
                "possible secret, push stopped")
        for line in text.splitlines():
            if re.match(r'(?i)^\s*["\x27]?(?:[\w-]*[_-])?(?:api[_-]?key|auth[_-]?token|token|password|authorization|secret|x-mcp-key)["\x27]?\s*[:=]',line):
                require(re.search(r"__[A-Z0-9_]+__", line), "unmasked field, push stopped")
    if any(changed):
        git("add", "--", *filter(None, changed))
        git("diff", "--cached", "--check")
        git("commit", "-m", sys.argv[2] if len(sys.argv)>2 else "Update Windows agent settings")
    require(clean(), "working tree changed during push")
    changes = git("diff", "--name-only", "-z", "origin/main...HEAD").stdout.decode().split("\0")
    require(all(p in SAFE_PATHS or p.startswith("agents/windows/") for p in changes if p),
            "changes outside the Windows overlay")
    git("push", "--set-upstream", "origin", "HEAD:refs/heads/" + BRANCH, timeout=90)
    print("[windows] pushed " + ref("HEAD")[:10])


def main():
    require(os.name == "nt", "Windows only")
    require(git("branch", "--show-current").stdout.decode().strip() == BRANCH, "not on Windows branch")
    STATE.mkdir(parents=True, exist_ok=True)
    action = sys.argv[1]
    import msvcrt
    with (STATE / "sync.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        {"apply": apply, "sync": sync, "push": push}[action]()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError) as exc:
        print("[windows] " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
