"""Expose the installed Cursor pstack marketplace to this Mac's T3 providers.

Install pstack@cursor-plugins in Claude Code first, then run this script.
Existing files owned by another installation are never replaced.
"""
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from filecmp import cmp


def link(source: Path, destination: Path) -> None:
    if destination.is_symlink() and destination.resolve() == source.resolve():
        return
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Existing entry at {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.symlink_to(source, target_is_directory=source.is_dir())


def main() -> None:
    home = Path.home()
    registry = home / ".claude/plugins/known_marketplaces.json"
    marketplace = json.loads(registry.read_text())["cursor-plugins"]
    source = Path(marketplace["installLocation"]) / "pstack"
    manifest = json.loads((source / ".cursor-plugin/plugin.json").read_text())
    if manifest["name"] != "pstack":
        raise ValueError(f"Unexpected plugin at {source}")

    skills = sorted((source / "skills").glob("*/SKILL.md"))
    if not any(skill.parent.name == "poteto-mode" for skill in skills):
        raise ValueError(f"Missing poteto-mode in {source}")

    # Codex can skip skill links pointing into a different plugin checkout.
    # Keep the whole upstream tree together so its relative guide links work.
    codex = home / ".codex/skills/pstack"
    if codex.exists() or codex.is_symlink():
        files = [item for item in source.rglob("*") if item.is_file()]
        if codex.is_symlink() or not all(
            (codex / item.relative_to(source)).is_file()
            and cmp(item, codex / item.relative_to(source), shallow=False)
            for item in files
        ):
            raise FileExistsError(f"Different pstack installation at {codex}")
    else:
        codex.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=codex.parent) as staging:
            copytree(source, Path(staging) / "pstack").rename(codex)

    # Pi uses the shared root. Cursor and Antigravity have native roots.
    for skill in skills:
        directory = skill.parent
        for root in (".agents/skills", ".cursor/skills", ".gemini/config/skills"):
            link(directory, home / root / directory.name)

        # GLM ACP skips symlinked directories. Give it a real user skill
        # directory and link its contents, including playbooks and scripts.
        glm_dir = home / ".claude/skills" / directory.name
        if glm_dir.is_symlink() or (glm_dir.exists() and not glm_dir.is_dir()):
            raise FileExistsError(f"Existing entry at {glm_dir}")
        if glm_dir.is_dir() and not (glm_dir / "SKILL.md").is_symlink():
            raise FileExistsError(f"Existing skill directory at {glm_dir}")
        for child in sorted(directory.iterdir(), key=lambda p: p.name != "SKILL.md"):
            link(child, glm_dir / child.name)

    for agent in (source / "agents").glob("*.md"):
        link(agent, home / ".cursor/agents" / agent.name)
    print(f"pstack {manifest['version']}: {len(skills)} skills")


if __name__ == "__main__":
    main()
