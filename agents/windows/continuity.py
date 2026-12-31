"""Local, read-only health summary used by Get-AgentHealth, without endpoints or prompts."""
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import runpy
import sqlite3
import sys

BASE = Path(__file__).resolve().parent
HOME = Path.home()
STATE = HOME / 'AppData/Local/Dotfiles/Continuity'


def cold_starts():
    p = HOME / '.codex/logs_2.sqlite'
    db = sqlite3.connect(p.as_uri()+'?mode=ro',uri=True,timeout=2)
    try:
        db.execute("pragma query_only=on")
        db.execute("pragma trusted_schema=off")
        since = int((datetime.now()-timedelta(hours=24)).timestamp())
        recent = Counter()
        for msg, in db.execute("select feedback_log_body from logs where ts>=? and target='codex_mcp_startup'", (since,)):
            match = re.search(r'server_name="([\w@.-]{1,60})" reason="startup still pending; omitted from this turn"',msg)
            if match:
                recent[match[1]] += 1
        return dict(recent)
    finally:
        db.close()


def status():
    result={}
    try:
        result['T3']=runpy.run_path(str(BASE/'t3-watch.py'))['check']('status')
        cfg=json.loads((HOME/'.t3/userdata/settings.json').read_bytes())
        result['T3']['quotaPause']=cfg.get('snoozeLimitedThreads') is True
        result['T3']['quotaResume']=cfg.get('autoResumeLimitedThreads') is True
    except Exception as exc:
        result['T3']={'state':'unverified','error':type(exc).__name__}
    try:
        pending=runpy.run_path(str(BASE/'clients.py'))['changes'](HOME,BASE.parent)
        result['localMcpLauncherEditsNeeded']=len(list(pending))
    except Exception:
        result['localMcpLauncherEditsNeeded']='check clients or packages'
    try:
        result['coldStartWarnings24h']=cold_starts()
    except Exception:
        result['coldStartWarnings24h']='log unavailable'
    try:
        health = runpy.run_path(str(BASE/'mcp-health.py'))
        result['recentMcp'] = health['recent']()
        if '--mcp' in sys.argv:
            result['clientMcp'] = health['cli']()
    except Exception as exc:
        result['clientMcp'] = {'status': 'unverified', 'reason': type(exc).__name__}
    if '--progress' in sys.argv:
        root = Path.cwd().resolve() / 'work/.agent-progress'
        if root.resolve() != root:
            raise ValueError('Unexpected progress folder')
        jobs = []
        for p in sorted(root.glob('job-*.json')):
            if p.resolve() != p or not re.fullmatch(r'job-[a-z0-9_-]{1,60}\.json', p.name):
                continue
            try:
                obj = json.loads(p.read_bytes())
                state = obj.get('state')
                if state not in ('pending','unconfirmed','ready','quota','network','auth','complete'):
                    state = 'unknown'
                jobs.append(dict(job=p.stem[4:],state=state,confirmed=int(obj['next']),
                                 total=int(obj['total']),verifiedFiles=len(obj.get('outputs', []))))
            except (ValueError, OSError, TypeError, KeyError):
                jobs.append(dict(job=p.stem[4:],state='unreadable'))
        result['localProgress'] = jobs
    return result


def route(reason):
    guide={
        'pending':'Recheck the session tool list once. Use the matching public source if available. Do not start a second server.',
        'web500':'For a public URL use web.run open on that URL. If allowed, use a browser on the original page. Never forward private content.',
        'quota':'Save the last confirmed step. Honor the reset time. Use native T3 continuation if available before retrying.',
        'auth':'Pause. Check account availability and permissions. Do not retry a write blindly.',
        'network':'Save the last confirmed step. Recheck the destination when connected before replaying any operation.',
        'expired':'Discard the stale handle. Check persisted files and reconcile the pending batch before resuming.'
    }
    return guide[reason]


if __name__=='__main__':
    if len(sys.argv)==2 and not sys.argv[1].startswith('--'):
        print(route(sys.argv[1]))
    else:
        print(json.dumps(status(),ensure_ascii=False,indent=2))
