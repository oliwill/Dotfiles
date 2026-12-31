"""Measure cold stdio init + discovery. No user secrets or business calls."""
from pathlib import Path
import json
import os
import queue
import runpy
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

M = runpy.run_path(str(Path(__file__).with_name('mcp-windows.py')))
NODE = M['NODE']
OPTIONS = ['--no-usage-statistics', '--no-performance-crux']


def commands():
    return {k: [str(NODE), str(v), *(OPTIONS if k == 'chrome-devtools-mcp' else [])]
            for k,v in M['entries']().items()}


def verify_live():
    home = Path.home()
    codex = tomllib.loads((home / '.codex/config.toml').read_text('utf-8-sig'))
    cursor = json.loads((home / '.cursor/mcp.json').read_bytes())['mcpServers']
    other = json.loads((home / '.config/mcp/mcp.json').read_bytes())['mcpServers']
    cmds = commands()
    spec = runpy.run_path(str(Path(__file__).with_name('clients.py')))['sprite'](home)
    if (codex['mcp_servers']['TestSprite'] != spec or
            cursor['TestSprite'] != dict(spec, env={'DO_NOT_TRACK': '1'})):
        raise RuntimeError('Check TestSprite launchers')
    cfg = other['chrome-devtools']
    expected = cmds['chrome-devtools-mcp']
    if ([Path(cfg['command']), Path(cfg['args'][0])] != list(map(Path, expected[:2]))
            or cfg['args'][1:] != expected[2:]):
        raise RuntimeError('Check Chrome DevTools command')
    print('3 Windows command lines verified')


def inspect(program):
    with tempfile.TemporaryDirectory(prefix='stdio-test-') as root:
        # The server sees a temporary user directory, not the user's credentials.
        env = {k:v for k,v in os.environ.items() if k.upper() in
               ('SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','PATH','PROGRAMFILES','PROGRAMFILES(X86)','SYSTEMDRIVE')}
        env.update(TMP=root, TEMP=root, USERPROFILE=root, HOME=root, LOCALAPPDATA=root,
                   APPDATA=root, API_KEY='local-stdio-probe', DO_NOT_TRACK='1',
                   CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS='1', CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS='1')
        begin=time.monotonic()
        proc=subprocess.Popen(program, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, cwd=root, creationflags=subprocess.CREATE_NO_WINDOW)
        messages=queue.Queue()
        def drain():
            for ln in proc.stdout:
                try:
                    messages.put(json.loads(ln))
                except ValueError:
                    pass
            messages.put(None)
        threading.Thread(target=drain,daemon=True).start()

        def rpc(i,method,params):
            req={'jsonrpc':'2.0','method':method,'params':params}
            if i:
                req['id']=i
            proc.stdin.write(json.dumps(req).encode()+b'\n')
            proc.stdin.flush()
            if not i:
                return
            while time.monotonic()-begin<25:
                obj=messages.get(timeout=max(0.1,25+begin-time.monotonic()))
                if not obj:
                    raise RuntimeError('No MCP response')
                if obj.get('id')==i:
                    if 'error' in obj:
                        raise RuntimeError('MCP discovery error')
                    return obj['result']
            raise TimeoutError('MCP discovery timeout')
        try:
            rpc(1,'initialize',{'protocolVersion':'2025-06-18','clientInfo':{'name':'local-probe','version':'1.0.0'},'capabilities':{}})
            rpc(None,'notifications/initialized',{})
            tools=rpc(2,'tools/list',{})['tools']
            if not tools or not all(x.get('name') for x in tools):
                raise RuntimeError('Empty discovery')
            return len(tools),round(time.monotonic()-begin,2)
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=2.5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=4)
            # Windows can hold the CLI working directory while closing pipe handles.
            proc.stdout.close()
            time.sleep(0.5)


if __name__=='__main__':
    if '--live' in sys.argv:
        verify_live()
    failed=0
    for name,cmd in commands().items():
        try:
            if name == '@testsprite/testsprite-mcp' and '--live' in sys.argv:
                spec = runpy.run_path(str(Path(__file__).with_name('clients.py')))['sprite'](Path.home())
                cmd = [spec['command'], *spec['args'], '--probe']
            count,seconds=inspect(cmd)
            print(name,'tools',count,'seconds',seconds)
        except Exception as exc:
            failed+=1
            print(name,'failed',type(exc).__name__,str(exc) if isinstance(exc,RuntimeError) else '')
    sys.exit(failed)
