"""Read-only, bounded history and optional CLI registration check. No tool calls."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tomllib

HOME = Path.home()
WATCH = ('uistacks','kovaview','web-reader','node_repl')


def recent():
    path = HOME / '.codex/thread_history_1.sqlite'
    since = int((datetime.now()-timedelta(hours=24)).timestamp()*1000)
    db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
    try:
        db.execute('pragma trusted_schema=off')
        db.execute('pragma query_only=on')
        data = {}
        for server, calls, fails, done in db.execute("""
            SELECT json_extract(item_json,'$.server'), count(*),
                   sum(json_extract(item_json,'$.status')='failed'),
                   max(CASE WHEN json_extract(item_json,'$.status')='completed' THEN created_at_ms END)
            FROM thread_items WHERE item_type='mcpToolCall' AND created_at_ms>=?
              AND json_extract(item_json,'$.server') IN (?,?,?,?)
            GROUP BY 1""", (since,*WATCH)):
            data[server] = dict(calls24h=calls, failed24h=fails,
                                lastSuccess=datetime.fromtimestamp(done/1000).isoformat(timespec='minutes') if done else None)
        return data
    finally:
        db.close()


def cli():
    config = tomllib.loads((HOME/'.codex/config.toml').read_text('utf-8-sig'))
    servers = config['mcp_servers']
    exe = Path(servers['node_repl']['env']['CODEX_CLI_PATH']).resolve(strict=True)
    if (exe.name.lower() != 'codex.exe' or not exe.is_relative_to('C:/Program Files/WindowsApps')
            or not exe.parts[3].lower().startswith('openai.codex_')):
        raise RuntimeError('Check the current Codex installation')
    response = subprocess.run([str(exe), '-c', 'analytics.enabled=false', 'mcp', 'list', '--json'],
                              capture_output=True, timeout=30, check=True,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    details = json.loads(response.stdout)
    registered = {s['name']:s for s in details if s['name'] in servers and
                  re.fullmatch(r'[@\w.-]{1,70}',s['name'])}
    active = {n for n,v in registered.items() if v.get('enabled')}
    return dict(configured=len(servers), enabled=len(active),
                missingFromCLI=len(set(servers)-set(registered)),
                notLoggedIn=sorted(n for n in active if registered[n].get('auth_status') == 'not_logged_in'),
                note='Registration only. Recheck the active session once before using a fallback.')


def faster_helper(raw, template, previous):
    import sys
    key = 'http_headers_helper'
    text = raw.decode('utf-8-sig')
    doc = tomllib.loads(text)
    spec = doc['mcp_servers']['uistacks']
    if spec.get(key) != previous or not previous.lower().startswith('powershell.exe -noprofile'):
        raise RuntimeError('Review existing UIStacks configuration')
    exe = '__WINDOWS_PYTHON__' if template else Path(sys.executable).as_posix()
    home = '__WINDOWS_HOME__' if template else HOME.as_posix()
    cmd = '"' + exe + '" -I -B -X utf8 "' + home + '/Dotfiles/agents/windows/uistacks-headers.py"'
    old = key + " = " + "'" * 3 + previous + "'" * 3
    if not template:
        cmd = subprocess.list2cmdline([exe, '-I', '-B', '-X', 'utf8', home + '/Dotfiles/agents/windows/uistacks-headers.py'])
    if text.count(old) != 1:
        raise RuntimeError('Unexpected helper declaration')
    spec[key] = cmd
    updated = text.replace(old, key + " = '" + cmd + "'")
    if tomllib.loads(updated) != doc:
        raise RuntimeError('Unrelated configuration change')
    return updated.encode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf8')
