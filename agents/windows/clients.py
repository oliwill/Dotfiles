"""Prepare narrow Windows launcher edits. Preserve every unrelated field and all credentials."""
import copy
import json
from pathlib import Path
import re
import runpy
import tomllib
import sys


def sprite(home, template=False):
    root = '__WINDOWS_HOME__' if template else home.as_posix()
    return dict(command='python.exe' if template else Path(sys.executable).as_posix(),
                args=['-I', '-B', '-X', 'utf8', root + '/Dotfiles/agents/windows/testsprite-launch.py'])


def migrate(raw, home, kind, secret):
    encoding = 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf8'
    text = raw.decode(encoding)
    json_file = kind == 'json'
    parse = json.loads if json_file else tomllib.loads
    doc = parse(text)
    cfg = doc['mcpServers' if json_file else 'mcp_servers']['TestSprite']
    new = sprite(home, kind == 'tmpl')
    expect_env = {'API_KEY': secret}
    if json_file:
        new['env'] = {'DO_NOT_TRACK': '1'}
        expect_env.update(new['env'])
    if cfg == new:
        return raw
    if set(cfg) != {'command', 'args', 'env'} or cfg['env'] != expect_env:
        raise RuntimeError('Unexpected TestSprite settings')
    if len(cfg['args']) != 1 or not cfg['args'][0].replace(chr(92), '/').endswith(
            '/mcp-1/node_modules/@testsprite/testsprite-mcp/dist/index.js'):
        raise RuntimeError('Unexpected TestSprite entry')
    cfg.clear()
    cfg.update(new)
    newline = '\r\n' if '\r\n' in text else '\n'
    if json_file:
        match = re.search(r'(?m)^([ \t]*)"TestSprite"\s*:\s*(?=\{)', text)
        if not match:
            raise RuntimeError('Unexpected client format')
        _, end = json.JSONDecoder().raw_decode(text, match.end())
        block = json.dumps(new, indent=2).replace('\n', newline + match[1])
        updated = text[:match.end()] + block + text[end:]
    else:
        lo = text.index('[mcp_servers.TestSprite]')
        hi = text.index('[mcp_servers.', text.index('[mcp_servers.TestSprite.env]') + 1)
        lines = ['[mcp_servers.TestSprite]'] + [k + ' = ' + json.dumps(v) for k,v in new.items()]
        updated = text[:lo] + newline.join(lines + ['', '']) + text[hi:]
    if parse(updated) != doc or secret in updated:
        raise RuntimeError('Unexpected changes outside TestSprite')
    return updated.encode(encoding)


def changes(home, agents):
    commands = runpy.run_path(str(agents / 'windows/mcp-check.py'))['commands']()
    test = None
    chrome = commands['chrome-devtools-mcp']
    old_args = '"args": []'
    for p, name, kind, cmd in (
        (agents / 'codex/config-windows.toml.tmpl', 'TestSprite', 'tmpl', test),
        (home / '.codex/config.toml', 'TestSprite', 'toml', test),
        (home / '.cursor/mcp.json', 'TestSprite', 'json', test),
        (home / '.config/mcp/mcp.json', 'chrome-devtools', 'json', chrome),
    ):
        raw = p.read_bytes()
        encoding = 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf8'
        text = raw.decode(encoding)
        newline = '\r\n' if '\r\n' in text else '\n'
        is_json = kind == 'json'
        parse = json.loads if is_json else tomllib.loads
        expected = copy.deepcopy(parse(text))
        target = expected['mcpServers' if is_json else 'mcp_servers'][name]
        if name == 'TestSprite':
            local = sprite(home, kind == 'tmpl')
            if is_json:
                local['env'] = {'DO_NOT_TRACK': '1'}
            if target != local:
                raise RuntimeError('Review the local TestSprite launcher and credential first.')
            continue
        command = 'node.exe' if kind == 'tmpl' else Path(cmd[0]).as_posix()
        path = Path(cmd[1])
        arg = ('__WINDOWS_HOME__/' + path.relative_to(home).as_posix()
               if kind == 'tmpl' else path.as_posix())
        arguments = [arg] + cmd[2:]
        current = target['command']
        if current == command and target.get('args') == arguments:
            continue
        if (not current.startswith('/Users/') or not current.endswith('/chrome-devtools-mcp')
              or 'env' in target or 'args' in target):
            raise RuntimeError('Chrome launcher changed. Review before applying.')
        target.update(command=command,args=arguments)
        if is_json:
            pattern = r'(?m)^([ \t]*)"command": *' + re.escape(json.dumps(current)) + ','
            def replace(match):
                pad = match.group(1)
                lines = ['"command": ' + json.dumps(command)+',', '"args": ' + json.dumps(arguments)+',']
                if name == 'chrome-devtools':
                    target['env'] = {'CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS': '1'}
                    lines.append('"env": ' + json.dumps(target['env']) + ',')
                return newline.join(pad + q for q in lines)
            updated, cnt = re.subn(pattern,replace,text)
        else:
            pattern = r'(?m)^command = ' + re.escape(json.dumps(current)) + r'(?=\r?$)'
            replacement = 'command = ' + json.dumps(command) + newline + 'args = ' + json.dumps(arguments)
            updated, cnt = re.subn(pattern,lambda _: replacement,text)
        if cnt != 1 or parse(updated) != expected:
            raise RuntimeError('Unexpected edits. Refusing client change.')
        yield p,updated.encode(encoding)


if __name__ == '__main__':
    home = Path.home()
    for path,_ in changes(home, Path(__file__).resolve().parents[1]):
        print('Pending Windows launcher',path.relative_to(home).as_posix())
