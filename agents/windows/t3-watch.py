"""Windows-only local T3 readiness and missed-run checks. Never dispatch a task."""
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import http.client
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

HOME = Path.home()
BASE = HOME / ".t3"
DATA = BASE / "userdata"
STATE = HOME / "AppData/Local/Dotfiles/Continuity"
APP = HOME / "AppData/Local/Programs/t3code/T3 Code (Nightly).exe"
RUNTIME = DATA / "server-runtime.json"


def require(ok):
    if not ok:
        raise RuntimeError("Windows T3 preflight failed")


def time_value(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().isoformat(timespec="seconds")


def schedule():
    file = DATA / "statev2.sqlite"
    require(file.is_file() and file.resolve() == file)
    con = sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=4)
    try:
        con.execute("pragma trusted_schema=off")
        con.execute("pragma query_only=on")
        rows = con.execute("""SELECT next_run_at,last_run_at,last_run_status,task_id,schedule_json,last_run_queued,
                          (SELECT r.status FROM orchestration_v2_projection_runs r
                           WHERE r.thread_id=scheduled_tasks.thread_id
                             AND r.requested_at>=scheduled_tasks.last_run_at
                             AND julianday(r.requested_at) <= julianday(scheduled_tasks.last_run_at)+0.125
                           ORDER BY r.requested_at LIMIT 1),
                          instr(lower(coalesce(last_run_error,'')),'server was not running')>0
                          FROM scheduled_tasks WHERE enabled=1 ORDER BY next_run_at""").fetchall()
    finally:
        con.close()
    target = STATE / 'friday.json'
    tracking = json.loads(target.read_bytes())['id'] if target.is_file() else None
    return summarize(rows, datetime.now().astimezone(), tracking)


def summarize(rows, now, tracking):
    # Friday 18:00 local. A previous week's completed row cannot verify this occurrence.
    due = (now - timedelta(days=(now.weekday()-4) % 7)).replace(
        hour=18, minute=0, second=0, microsecond=0)
    if now < due:
        due -= timedelta(days=7)
    result = []
    matched = False
    for n, t, status, task, schedule_data, queued, run, miss in rows:
        ours = hashlib.sha256(task.encode()).hexdigest() == tracking
        matched |= ours
        recent = bool(t and due <= datetime.fromisoformat(t.replace('Z', '+00:00')) <= now)
        spec = json.loads(schedule_data)
        expected = (spec.get('type') == 'fixed_time' and spec.get('weekdays') == [5]
                    and spec.get('timeOfDay') == '18:00')
        run = run if run in ('completed','running','queued','failed','interrupted','cancelled') else None
        outcome = status if status in ('succeeded','failed','completed','running','queued',
                  'cancelled','interrupted') else 'other'
        late = bool(n and (now - datetime.fromisoformat(n.replace('Z', '+00:00'))).total_seconds() > 300)
        problem = None
        if ours:
            if not expected:
                problem = 'schedule-changed'
            elif miss and status == 'failed':
                problem = 'missed'
            elif late:
                problem = 'overdue'
            elif not recent and now >= due + timedelta(minutes=5):
                problem = 'no-current-run'
            elif outcome in ('failed', 'cancelled', 'interrupted'):
                problem = outcome
            elif run in ('failed', 'cancelled', 'interrupted'):
                problem = 'thread-' + run
            elif outcome in ('queued','running') or (queued and run != 'completed'):
                problem = 'pending'
            elif outcome not in ('completed','succeeded'):
                problem = outcome
            elif run != 'completed':
                problem = 'pending'
            elif not n:
                problem = 'no-next-run'
        elif late or outcome == 'failed':
            problem = 'overdue' if late else 'failed'
        result.append(dict(next=time_value(n), last=time_value(t), outcome=outcome,
                           missed=bool(miss and status == 'failed'), overdue=late,
                           threadEvidence=run, friday=ours, current=recent if ours else None, issue=problem))
    if not matched:
        result.append(dict(friday=True, issue='not-enabled' if tracking else 'not-configured',
                           missed=False, overdue=False, outcome='unknown'))
    return result


def verdict(info):
    if info['state'] != 'ready':
        return 2
    if info['action'] == 'check':
        issues = {s.get('issue') for s in info['schedule']} - {None}
        if issues:
            return 4 if issues == {'pending'} else 3
    return 0


def running(pid):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    handle = k.OpenProcess(0x1000, False, pid)
    if not handle:
        return ctypes.get_last_error() == 5
    try:
        code = wintypes.DWORD()
        return bool(k.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value == 259)
    finally:
        k.CloseHandle(handle)


def probe():
    data = (json.loads(RUNTIME.read_bytes()) if RUNTIME.is_file()
            else dict(host='127.0.0.1', port=3773, pid=0))
    require(data['host'] == '127.0.0.1' and 1024 < int(data['port']) < 65536)
    alive = bool(data['pid']) and running(int(data['pid']))
    conn = http.client.HTTPConnection('127.0.0.1', int(data['port']), timeout=2.5)
    try:
        conn.request("GET", "/", headers={"Connection": "close"})
        response = conn.getresponse()
        return ("ready" if alive and response.status in (200, 301, 302, 304, 307, 308, 401, 403, 404)
                else "busy"), int(data["port"]), response.status
    except ConnectionRefusedError:
        return ("pending" if alive else "offline"), int(data["port"]), None
    except (OSError, http.client.HTTPException):
        return "pending", int(data["port"]), None
    finally:
        conn.close()


def launch(port):
    # Use the installed desktop CLI entry with the same switches as the bundled t3.cmd.
    entry = APP.parent / "resources/server.asar/apps/server/dist/bin.mjs"
    wrapper = BASE / "bin/t3.cmd"
    require(all(p.is_file() and p.resolve() == p for p in
                (APP, wrapper, APP.parent / "resources/server.asar")))
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('T3CODE_', 'ELECTRON_'))}
    env.update(T3CODE_HOME=str(BASE), T3CODE_CLI_PATH=str(wrapper),
               ELECTRON_RUN_AS_NODE='1', T3CODE_DESKTOP_CLI_LAUNCHER='1',
               T3CODE_LAN='false', T3CODE_NO_BROWSER='true')
    command = [str(APP), str(entry), "--mode", "desktop", "--no-browser", "--host",
               "127.0.0.1", "--port", str(port), "--base-dir", str(BASE)]
    return subprocess.Popen(command, cwd=HOME, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def check(action):
    before = schedule()
    state, port, status = probe()
    started = False
    owner = None
    if action == 'ensure' and state == "offline":
        owner = launch(port)
        started = True
    if action == 'ensure' and state in ('offline', 'pending'):
        for _ in range(45):
            time.sleep(1)
            try:
                state, _, status = probe()
            except (FileNotFoundError, ValueError):
                continue
            if state == "ready" or (owner and owner.poll() is not None):
                break
    result = dict(when=datetime.now().astimezone().isoformat(timespec='seconds'),
                  action=action, state=state, http=status, launched=started,
                  schedule=schedule() if started else before)
    if owner and owner.poll() is not None:
        result['launcherExit'] = owner.returncode
    return result


def main():
    import msvcrt
    require(sys.platform == 'win32' and BASE.resolve() == BASE and STATE.resolve() == STATE)
    action = sys.argv[1] if len(sys.argv) == 2 else 'status'
    require(action in ('ensure', 'check', 'status'))
    if action == 'status':
        print(json.dumps(check(action)))
        return
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'readiness.lock').open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            info = check(action)
        except Exception as exc:
            info = dict(when=datetime.now().astimezone().isoformat(timespec='seconds'),
                        action=action, state='error', error=type(exc).__name__)
        info['result'] = verdict(info)
        history = STATE / 'readiness.jsonl'
        require(history.resolve() == history)
        with history.open("a", encoding="utf8") as out:
            out.write(json.dumps(info) + "\n")
        if sys.stdout:
            print(json.dumps(info))
        sys.exit(info['result'])


if __name__ == "__main__":
    main()
