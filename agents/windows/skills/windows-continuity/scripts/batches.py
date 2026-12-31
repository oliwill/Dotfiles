"""Run checkpointed, local Python or Node batches. Never repeat an uncertain step implicitly."""
import argparse
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


def require(ok, note):
    if not ok:
        raise RuntimeError(note)


def utc():
    return datetime.now(timezone.utc)


def read_time(value):
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(when.tzinfo is not None, "Use an explicit time zone.")
    return when.astimezone(timezone.utc)


def save(path, state):
    state['updated'] = utc().isoformat(timespec='seconds')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(json.dumps(state, indent=2).encode('utf8'))
        f.flush()
        os.fsync(f.fileno())
    Path(f.name).replace(path)


def run(args):
    here = Path.cwd().resolve()
    root = here / 'work' / '.agent-progress'
    require(root.resolve() == root and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,59}', args.job),
            'Use a local workspace and a simple job name.')
    path = root / ('job-' + args.job + '.json')
    lock = path.with_suffix('.lock')
    require(path.resolve() == path and lock.resolve() == lock, 'Linked progress files are not supported.')
    if args.show:
        data = json.loads(path.read_bytes())
        print(json.dumps({k: data[k] for k in ('total','state','updated','next','until')
                          if k in data}, ensure_ascii=True))
        return 0
    source = Path(args.script or '').resolve(strict=True)
    require(source.is_relative_to(here) and source.is_file() and source.suffix.lower() in ('.js','.mjs','.cjs','.py'),
            'Use a reviewed Python or Node script in this workspace.')
    require(1 <= args.count <= 100000 and 1 <= args.timeout <= 120, 'Check count and per-step timeout.')
    require(not args.input_file or Path(args.input_file).resolve().is_relative_to(here), 'Input outside workspace.')
    if source.suffix.lower() == '.py':
        command = [sys.executable, '-B', '-X', 'utf8', str(source)]
    else:
        node = shutil.which('node.exe')
        require(node, 'Node is not available.')
        command = [node, str(source)]
    if args.output_pattern:
        mask = args.output_pattern
        require(mask.count('{index}') == 1 and not re.search(r'[{}:<>|?*]', mask.replace('{index}', ''))
                and not Path(mask).is_absolute() and '..' not in Path(mask).parts,
                'Use one {index} in a local relative output path.')

    def artifact(idx):
        path = here / args.output_pattern.replace('{index}', str(idx))
        require(path.resolve() == path and path.is_relative_to(here) and not path.is_relative_to(root)
                and not path.is_symlink() and path != source and not path.name.startswith('.env'),
                'Check the workspace output path.')
        return path

    def proof(idx):
        item = artifact(idx)
        require(item.is_file() and item.stat().st_size > 0,
                'Expected non-empty batch output. Check before resuming.')
        with item.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()

    def confirm(state):
        require(signature() == key, 'Input changed during this step. Check before resuming.')
        if args.output_pattern:
            state.setdefault('outputs', []).append(proof(state['next']))
        state['next'] += 1

    def signature():
        body = hashlib.sha256(source.read_bytes())
        if args.input_file:
            with Path(args.input_file).open('rb') as stream:
                body.update(hashlib.file_digest(stream,'sha256').digest())
        if args.output_pattern:
            body.update(b'\0outputs\0' + args.output_pattern.encode('utf8'))
        return body.hexdigest()
    key = signature()
    root.mkdir(parents=True,exist_ok=True)
    with lock.open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        state = (json.loads(path.read_bytes()) if path.is_file() else
                 dict(version=1,digest=key,total=args.count,next=0,state='ready'))
        require(state['version']==1 and state['digest']==key and state['total']==args.count,
                'Input, script or count changed. Review the output and choose a new job name.')
        require(0 <= state['next'] <= args.count,'Invalid progress.')
        if args.output_pattern:
            require(len(state.get('outputs', [])) == state['next'], 'Incomplete batch evidence.')
            for i, old in enumerate(state.get('outputs', [])):
                require(proof(i) == old, 'Earlier output changed. Restore or choose a new job.')
        if state.get('until') and utc()<read_time(state['until']):
            print('Waiting until',state['until'])
            return 4
        if state['state'] in ('pending','unconfirmed','network','quota','auth'):
            if not args.resolve:
                print('Reconcile step',state['next'],'before retrying. State:',state['state'])
                return 3
            if args.resolve=='done':
                confirm(state)
            state.pop('until',None)
            state['state']='ready'
            save(path,state)
        elif args.resolve:
            raise RuntimeError('No uncertain step to reconcile.')
        pause={'network':75,'quota':76,'auth':77}
        started = 0
        while state['next']<args.count:
            if args.limit and started >= args.limit:
                print('Checkpoint saved',state['next'],'of',state['total'])
                return 5
            idx=state['next']
            require(signature()==key, 'Input changed. Stopped before the next batch.')
            if args.output_pattern and os.path.lexists(artifact(idx)):
                state['state']='unconfirmed'
                save(path,state)
                print('Output already exists. Verify it before continuing.')
                return 3
            started += 1
            state['state']='pending'
            save(path,state)
            # stdout stays with the caller. The progress record never stores prompts or stdout.
            try:
                code=subprocess.run([*command,str(idx),str(args.count)],cwd=here,
                                    stdin=subprocess.DEVNULL,timeout=args.timeout,check=False).returncode
            except subprocess.TimeoutExpired:
                code=-1
            if code:
                state['state']=next((k for k,v in pause.items() if code==v),'unconfirmed')
                if code==76 and args.reset_at:
                    state['until']=read_time(args.reset_at).isoformat()
                save(path,state)
                print('Stopped at step',idx,'state',state['state'])
                return 3
            confirm(state)
            state['state']='ready'
            save(path,state)
        state['state']='complete'
        save(path,state)
        print('Complete',state['next'],'of',state['total'])
        return 0


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('job')
    parser.add_argument('script',nargs='?')
    parser.add_argument('count',type=int,nargs='?',default=0)
    parser.add_argument('--show',action='store_true')
    parser.add_argument('--input-file')
    parser.add_argument('--output-pattern')
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--timeout',type=int,default=45)
    parser.add_argument('--reset-at')
    parser.add_argument('--resolve',choices=('done','retry'))
    try:
        params=parser.parse_args()
        require(0 <= params.limit <= 100000, 'Check batch limit.')
        if params.reset_at:
            read_time(params.reset_at)
        sys.exit(run(params))
    except (OSError,ValueError,RuntimeError,KeyError) as exc:
        print(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__,file=sys.stderr)
        sys.exit(2)
