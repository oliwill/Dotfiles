"""Offline integration tests for the agent sync entry points. Requires Bash and Git."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
RULES = "agents/codex/AGENTS.md"
BASE = "# Shared rules v1\n"
UPDATED = "# Shared rules v2\n"
LOCAL = 'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "ultra"\n[desktop]\nlabel = "local-only"\n'


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="offline agent sync ")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "Mac User"
        self.other = root / "Other User"
        self.origin = root / "origin.git"
        self.repo = self.home / ".dotfiles-agents"
        self.peer = self.other / ".dotfiles-agents"
        self.live = self.home / ".codex"
        self.outer = self.home / "Dotfiles"
        self.bin = root / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        self.platform("Darwin")
        for home in (self.home, self.other):
            (home / "tmp").mkdir(parents=True)

        self.git(root, "init", "--bare", "-b", "main", self.origin)
        self.git(self.other, "init", "-b", "main", self.peer)
        agents = self.peer / "agents"
        agents.mkdir()
        for pattern in ("*.sh", "*.py", "fish/*.fish"):
            for source in SOURCE.glob(pattern):
                target = agents / source.relative_to(SOURCE)
                target.parent.mkdir(exist_ok=True)
                shutil.copy2(source, target)
        for entry in ("apply.sh", "sync.sh", "push.sh"):
            self.assertTrue((agents / entry).is_file(), entry)
        fixtures = {
            RULES: BASE,
            "agents/codex/config.toml.tmpl": 'model = "mac-default"\n',
            "agents/codex/config-windows.toml.tmpl": 'model = "windows-default"\n',
            "agents/skills/demo/SKILL.md": "# Demo\n",
            "agents/claude/settings.json": "{}\n",
            "agents/claude/settings-windows.json": "{}\n",
            "agents/pi/settings.json": "{}\n",
            "agents/gemini/GEMINI.md": "# Gemini\n",
            "notes.txt": "tracked\n",
        }
        for name, value in fixtures.items():
            put(self.peer / name, value)
        self.git(self.peer, "add", ".")
        self.git(self.peer, "commit", "-m", "baseline")
        self.git(self.peer, "remote", "add", "origin", self.origin)
        self.git(self.peer, "push", "-u", "origin", "main")
        self.git(self.home, "clone", self.origin, self.repo)
        self.base = self.git(self.origin, "rev-parse", "HEAD")

        for home in (self.home, self.other):
            outer = home / "Dotfiles"
            self.git(home, "init", "-b", "main", outer)
            (outer / "agents").symlink_to(
                home / ".dotfiles-agents/agents", target_is_directory=True
            )
            put(outer / "unrelated.txt", "outer repo\n")
            self.git(outer, "add", "unrelated.txt")
            self.git(outer, "commit", "-m", "unrelated")
            put(outer / "unrelated.txt", "my changes\n")
        self.outer_head = self.git(self.outer, "rev-parse", "HEAD")
        self.outer_status = self.git(self.outer, "status", "--porcelain")

    def tearDown(self):
        self.assertEqual(self.git(self.outer, "rev-parse", "HEAD"), self.outer_head)
        self.assertEqual(
            self.git(self.outer, "status", "--porcelain"), self.outer_status
        )
        self.assertEqual((self.outer / "unrelated.txt").read_text(), "my changes\n")

    def platform(self, name):
        uname = self.bin / "uname"
        put(
            uname,
            f'#!/bin/sh\nif [ "$1" = "-s" ]; then echo "{name}"; else exec /usr/bin/uname "$@"; fi\n',
        )
        uname.chmod(0o755)

    def command(self, cwd, *args, check=True):
        home = self.other if cwd in (self.other, self.peer) else self.home
        env = {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "TMPDIR": str(home / "tmp"),
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "C",
        }
        result = subprocess.run(
            args,
            check=False,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if check:
            self.assertEqual(
                result.returncode, 0, f"{args}: {result.stdout}\n{result.stderr}"
            )
        return result

    def git(self, cwd, *args):
        return self.command(cwd, "git", *args).stdout.strip()

    def script(self, name, *args, check=True):
        return self.command(
            self.home, "bash", self.outer / "agents" / name, *args, check=check
        )

    def publish(self):
        put(self.peer / RULES, UPDATED)
        self.git(self.peer, "commit", "-am", "peer update")
        self.git(self.peer, "push")

    def test_apply_preserves_existing_astra_and_machine_fields(self):
        config = self.live / "config.toml"
        put(config, LOCAL)
        self.script("apply.sh")
        self.script("apply.sh")
        for value in ("gpt-6.3-astra", "ultra", "local-only"):
            self.assertIn(value, config.read_text())
        self.assertEqual((self.live / "AGENTS.md").read_text(), BASE)

    def test_first_install_mac(self):
        self.script("apply.sh")
        self.assertIn("mac-default", (self.live / "config.toml").read_text())

    def test_first_install_git_bash(self):
        self.platform("MINGW64_NT-10.0")
        self.script("apply.sh")
        self.assertIn("windows-default", (self.live / "config.toml").read_text())

    def test_incremental_sync_with_dirty_tree_then_noop(self):
        rules = self.live / "AGENTS.md"
        put(rules, BASE)
        put(self.live / "config.toml", LOCAL)
        put(self.repo / "notes.txt", "local edit\n")
        put(self.repo / "agents/skills/local/SKILL.md", "untracked\n")
        put(self.home / ".claude/settings.json", '{"local": true}\n')
        self.publish()
        self.script("sync.sh")
        self.assertEqual(
            self.git(self.repo, "rev-parse", "HEAD"),
            self.git(self.origin, "rev-parse", "HEAD"),
        )
        self.assertEqual(rules.read_text(), UPDATED)
        os.utime(rules, (1000000000, 1000000000))
        self.script("sync.sh")
        self.assertEqual(rules.stat().st_mtime, 1000000000)
        self.assertEqual((self.live / "config.toml").read_text(), LOCAL)
        self.assertEqual((self.repo / "notes.txt").read_text(), "local edit\n")
        self.assertEqual(
            (self.repo / "agents/skills/local/SKILL.md").read_text(), "untracked\n"
        )
        self.assertEqual(
            (self.home / ".claude/settings.json").read_text(), '{"local": true}\n'
        )

    def test_divergent_live_rules_survive_repeated_sync(self):
        rules = self.live / "AGENTS.md"
        put(rules, "customized locally\n")
        self.publish()
        for _ in range(2):
            self.script("sync.sh", check=False)
            self.assertEqual(rules.read_text(), "customized locally\n")

    def test_conflicting_worktree_edits_survive_sync(self):
        put(self.repo / RULES, "unfinished\n")
        put(self.live / "AGENTS.md", BASE)
        self.publish()
        self.script("sync.sh", check=False)
        self.assertEqual((self.repo / RULES).read_text(), "unfinished\n")
        self.assertEqual((self.live / "AGENTS.md").read_text(), BASE)

    def test_sync_never_writes_through_live_symlink(self):
        external = self.home / "unrelated.md"
        put(external, BASE)
        self.live.mkdir()
        (self.live / "AGENTS.md").symlink_to(external)
        self.publish()
        self.script("sync.sh", check=False)
        self.assertEqual(external.read_text(), BASE)

    def test_diverged_branch_rejected(self):
        put(self.repo / "notes.txt", "independent commit\n")
        self.git(self.repo, "commit", "-am", "local")
        previous = self.git(self.repo, "rev-parse", "HEAD")
        put(self.live / "AGENTS.md", BASE)
        self.publish()
        self.assertNotEqual(self.script("sync.sh", check=False).returncode, 0)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), previous)
        self.assertEqual((self.live / "AGENTS.md").read_text(), BASE)

    def test_simultaneous_shell_startups_converge(self):
        put(self.live / "AGENTS.md", BASE)
        self.publish()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.script, "sync.sh", check=False) for _ in range(2)]
            self.assertIn(0, [job.result().returncode for job in jobs])
        self.assertEqual((self.live / "AGENTS.md").read_text(), UPDATED)
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_push_only_uses_selected_source_not_live_files(self):
        put(self.repo / RULES, UPDATED)
        put(self.repo / "agents/skills/demo/SKILL.md", "unrelated change\n")
        put(self.repo / "agents/untracked.txt", "private draft\n")
        put(self.live / "AGENTS.md", "different live rules\n")
        put(self.live / "config.toml", LOCAL)
        put(self.home / ".claude/settings.json", '{"local": true}\n')
        self.script("push.sh", "--only", RULES)
        self.assertEqual(
            self.git(self.origin, "diff", "--name-only", self.base, "HEAD"), RULES
        )
        self.assertEqual(
            self.git(self.origin, "show", f"HEAD:{RULES}"), UPDATED.strip()
        )
        self.assertEqual(
            (self.repo / "agents/skills/demo/SKILL.md").read_text(),
            "unrelated change\n",
        )
        self.assertEqual(
            (self.repo / "agents/untracked.txt").read_text(), "private draft\n"
        )
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--name-only"), "")
        self.assertEqual((self.live / "config.toml").read_text(), LOCAL)

    def test_push_rejects_escape_from_agents(self):
        put(self.repo / "notes.txt", "not shared\n")
        result = self.script("push.sh", "--only", "agents/../notes.txt", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.git(self.origin, "rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), self.base)

    def test_credentials_rejected_without_staging(self):
        path = "agents/claude/settings.json"
        put(self.repo / path, '{"env": {"ANTHROPIC_AUTH_TOKEN": "unit-test-marker"}}\n')
        result = self.script("push.sh", "--only", path, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("unit-test-marker", result.stderr)
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--name-only"), "")
        self.assertEqual(self.git(self.origin, "rev-parse", "HEAD"), self.base)

    def test_collect_rejects_untracked_draft(self):
        draft = "agents/skills/draft/SKILL.md"
        put(self.repo / draft, "draft")
        put(self.home / ".agents/skills/draft/SKILL.md", "new")
        self.assertNotEqual(
            self.script("push.sh", "--collect", draft, check=False).returncode, 0
        )
        self.assertEqual((self.repo / draft).read_text(), "draft")

    def test_apply_missing_variable_fails_without_creating_config(self):
        path = "agents/codex/config.toml.tmpl"
        put(self.repo / path, 'name = "__MISSING_SETTING__"\n')
        self.assertNotEqual(
            self.script("apply.sh", "--only", path, check=False).returncode, 0
        )
        self.assertFalse((self.live / "config.toml").exists())

    def test_only_unrelated_staged_changes_remain(self):
        put(self.repo / "notes.txt", "staged edit\n")
        self.git(self.repo, "add", "notes.txt")
        put(self.repo / RULES, UPDATED)
        self.script("push.sh", "--only", RULES)
        self.assertEqual(
            self.git(self.origin, "diff", "--name-only", self.base, "HEAD"), RULES
        )
        self.assertEqual(
            self.git(self.repo, "diff", "--cached", "--name-only"), "notes.txt"
        )

    def test_crlf_baseline_updates(self):
        put(self.live / "AGENTS.md", BASE.replace("\n", "\r\n"))
        self.publish()
        self.script("sync.sh")
        self.assertEqual((self.live / "AGENTS.md").read_text(), UPDATED)

    def test_dedup_when_both_copies_match_and_reenable_if_missing(self):
        skill = "demo/SKILL.md"
        primary = self.home / ".codex/skills/pstack/skills" / skill
        alternate = self.home / ".agents/skills" / skill
        put(primary, "# Demo\n")
        put(alternate, "# Demo\n")
        config = self.live / "config.toml"
        put(config, LOCAL)
        self.script("sync.sh")
        self.script("sync.sh")
        self.assertEqual(config.read_text().count("[[skills.config]]"), 1)
        self.assertIn("~/.agents/skills/demo/SKILL.md", config.read_text())
        primary.unlink()
        self.script("sync.sh")
        self.assertNotIn("[[skills.config]]", config.read_text())
        self.assertEqual(config.read_text().strip(), LOCAL.strip())

    def test_optional_mcp_omitted_when_missing(self):
        path = "agents/codex/config.toml.tmpl"
        put(
            self.repo / path,
            'model = "test"\n[mcp_servers.opt]\ncommand = "test"\n[mcp_servers.opt.env]\nAPI_KEY = "__DEMO_OPTIONAL__"\n[mcp_servers.open]\ncommand = "open"\n',
        )
        self.script("apply.sh", "--only", path)
        config = (self.live / "config.toml").read_text()
        self.assertIn("mcp_servers.open", config)
        self.assertNotIn("mcp_servers.opt", config)
        self.assertNotIn("__DEMO_OPTIONAL__", config)

    def test_fish_install_no_overwrite(self):
        config = self.home / ".config/fish/config.fish"
        put(config, "# local\n")
        self.script("apply.sh", "--only", "agents/fish/dotsync.fish")
        self.assertEqual(config.read_text(), "# local\n")
        self.assertIn("sync.sh", (config.parent / "conf.d/dotsync.fish").read_text())


if __name__ == "__main__":
    unittest.main()
