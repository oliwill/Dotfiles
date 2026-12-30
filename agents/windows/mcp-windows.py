"""Provision the two local stdio servers. No global installs, login or .env changes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.home() / 'AppData/Local/Dotfiles/Continuity/mcp-1'
NODE = Path(shutil.which('node.exe') or 'node.exe')
SPECS = {
    '@testsprite/testsprite-mcp': ('0.0.48', 'testsprite-mcp-plugin'),
    'chrome-devtools-mcp': ('1.17.0', 'chrome-devtools-mcp'),
}


def entries(root=ROOT):
    commands = {}
    for name, (version, program) in SPECS.items():
        package = root / 'node_modules' / name
        meta = json.loads((package / 'package.json').read_bytes())
        if meta['name'] != name or meta['version'] != version:
            raise RuntimeError('Unexpected version ' + name)
        entry = (package / meta['bin'][program]).resolve(strict=True)
        if not entry.is_file() or not entry.is_relative_to(package):
            raise RuntimeError('Unexpected entry point')
        commands[name] = entry
    return commands


def provision():
    if os.name != 'nt' or ROOT.resolve() != ROOT or not NODE.is_file():
        raise RuntimeError('Check local Python and Node installation')
    if ROOT.exists():
        return entries()
    npm = NODE.parent / 'node_modules/npm/bin/npm-cli.js'
    if not npm.is_file():
        raise RuntimeError('Node installation does not contain npm')
    ROOT.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='packages-', dir=ROOT.parent))
    (stage / 'package.json').write_text(json.dumps(dict(private=True,
        dependencies={k: v[0] for k,v in SPECS.items()})), 'utf8')
    args = [str(NODE), str(npm), 'install', '--ignore-scripts', '--no-audit', '--no-fund',
            '--registry=https://registry.npmjs.org/', '--prefer-offline', '--fetch-retries=1',
            '--fetch-timeout=30000', '--no-update-notifier', '--loglevel=error']
    proc = subprocess.run(args, cwd=stage, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise RuntimeError('Install failed. No active package directory replaced.')
    entries(stage)
    stage.rename(ROOT)
    return entries()


if __name__ == '__main__':
    active = provision() if sys.argv[1:] == ['install'] else entries()
    for pkg, command in active.items():
        print(pkg, SPECS[pkg][0], command.name)
