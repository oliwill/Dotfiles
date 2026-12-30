"""Prepare narrow Windows launcher edits. Preserve every unrelated field and all credentials."""
import copy
import json
from pathlib import Path
import re
import runpy
import tomllib


def changes(home, agents):
    commands = runpy.run_path(str(agents / 'windows/mcp-check.py'))['commands']()
    test = commands['@testsprite/testsprite-mcp']
    chrome = commands['chrome-devtools-mcp']
    old = 'npx @testsprite/testsprite-mcp@latest'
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
        command = 'node.exe' if kind == 'tmpl' else Path(cmd[0]).as_posix()
        path = Path(cmd[1])
        arg = ('__WINDOWS_HOME__/' + path.relative_to(home).as_posix()
               if kind == 'tmpl' else path.as_posix())
        arguments = [arg] + cmd[2:]
        current = target['command']
        if current == command and target.get('args') == arguments:
            continue
        if name == 'TestSprite':
            if current != old or target.get('args'):
                raise RuntimeError('TestSprite launcher changed. Review before applying.')
        elif (not current.startswith('/Users/') or not current.endswith('/chrome-devtools-mcp')
              or 'env' in target or 'args' in target):
            raise RuntimeError('Chrome launcher changed. Review before applying.')
        target.update(command=command,args=arguments)
        if is_json:
            pattern = r'(?m)^([ \t]*)"command": *' + re.escape(json.dumps(current)) + ','
            if name == 'TestSprite':
                pattern += re.escape(newline) + r'[ \t]*' + re.escape(old_args) + ','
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
