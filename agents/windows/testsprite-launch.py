"""Windows-only TestSprite stdio launch. No API key in arguments, stdout or client files."""
import ctypes as ct
from ctypes import wintypes as wt
from getpass import getpass
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
STATE = HOME / 'AppData/Local/Dotfiles/Continuity'
BOX = STATE / 'testsprite.dpapi'


class Blob(ct.Structure):
    _fields_ = [('cb', wt.DWORD), ('data', ct.c_void_p)]


def protect(data, encrypt=True):
    mem = ct.create_string_buffer(data)
    source, out = Blob(len(data), ct.addressof(mem)), Blob()
    fn = ct.windll.crypt32.CryptProtectData if encrypt else ct.windll.crypt32.CryptUnprotectData
    try:
        if not fn(ct.byref(source), None, None, None, None, 1, ct.byref(out)):
            raise OSError('Unavailable credential')
        return ct.string_at(out.data, out.cb)
    finally:
        ct.memset(ct.addressof(mem), 0, len(data))
        if out.data:
            ct.memset(out.data, 0, out.cb)
            ct.windll.kernel32.LocalFree(ct.c_void_p(out.data))


def valid(value):
    if not value or not 12 <= len(value) <= 4096 or not value.isascii() or any(
        not 33 <= ord(c) <= 126 for c in value
    ) or value.startswith(('__', '$', '<')):
        raise ValueError('Check the local credential')
    return value


def acquire():
    if BOX.resolve() != BOX or BOX.is_symlink():
        raise RuntimeError('Unexpected credential path')
    if BOX.is_file():
        return valid(protect(BOX.read_bytes(), False).decode()), 'DPAPI'
    # First installation only. No shell evaluation or environment-file writes.
    source = HOME / '.config/dotfiles/secrets.env'
    if source.is_file() and source.resolve() == source:
        for line in source.read_text('utf-8-sig').splitlines():
            name, sep, val = line.removeprefix('export ').partition('=')
            if sep and name.strip() == 'TESTSPRITE_WINDOWS_API_KEY':
                return valid(val.strip().strip("'\"")), 'local-file'
    raise OSError('Provision a Windows credential')


def save(value, replace=False):
    encoded = valid(value).encode()
    if BOX.resolve() != BOX or STATE.resolve() != STATE or BOX.is_symlink():
        raise RuntimeError('Unexpected credential path')
    STATE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=STATE, delete=False) as tmp:
        tmp.write(protect(encoded))
        tmp.flush()
        os.fsync(tmp.fileno())
    path = Path(tmp.name)
    if protect(path.read_bytes(), False) != encoded:
        raise RuntimeError('Credential readback failed')
    if replace:
        path.replace(BOX)
    else:
        path.rename(BOX)
    if acquire()[0] != value:
        raise RuntimeError('Credential readback failed')


def main(args):
    if args == ['--enroll']:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise RuntimeError('Use a local interactive terminal')
        value = valid(getpass('New Windows TestSprite key (hidden): ').strip())
        if value != getpass('Confirm key (hidden): ').strip():
            raise RuntimeError('Input mismatch')
        save(value, replace=True)
        print('Windows credential saved and verified locally.')
        return 0
    if args == ['--check']:
        print('Windows credential readable:', acquire()[1])
        return 0
    if args not in ([], ['--probe']):
        return 2
    tools = runpy.run_path(str(ROOT / 'mcp-windows.py'))
    node = Path('E:/Program Files/nodejs/node.exe').resolve(strict=True)
    root = ROOT.parents[2] / 'AppData/Local/Dotfiles/Continuity/mcp-1' if args else STATE / 'mcp-1'
    if root.resolve() != root:
        raise RuntimeError('Unexpected installation path')
    entry = tools['entries'](root)['@testsprite/testsprite-mcp']
    if node.name.lower() != 'node.exe' or node != Path('E:/Program Files/nodejs/node.exe'):
        raise RuntimeError('Check the pinned local Node path')
    env = {k:v for k,v in os.environ.items() if k.upper() in {
        'SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','PATH','PROGRAMFILES','PROGRAMFILES(X86)',
        'SYSTEMDRIVE','TEMP','TMP','USERPROFILE','HOME','LOCALAPPDATA','APPDATA','HOMEDRIVE',
        'HOMEPATH','USERNAME','HTTPS_PROXY','HTTP_PROXY','NO_PROXY','DO_NOT_TRACK'}}
    env['API_KEY'] = 'local-stdio-probe' if args else acquire()[0]
    return subprocess.run([str(node), str(entry)], env=env, stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW, check=False).returncode


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('Check the Windows TestSprite credential or installation.', file=sys.stderr)
        sys.exit(2)
