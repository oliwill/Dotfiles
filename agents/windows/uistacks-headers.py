"""Local UIStacks header provider. Only the client should consume the pipe."""
import json
from pathlib import Path
import re
import sys


def header(source):
    if source.resolve() != source or not source.is_file():
        raise ValueError('Expected a local credential file')
    pattern = re.compile(r'UISTACKS_MCP_TOKEN=([A-Za-z0-9._~+/-]+=*)')
    with source.open('r', encoding='utf-8-sig') as stream:
        matches = [m[1] for line in stream if (m := pattern.fullmatch(line.rstrip('\n')))]
    if len(matches) != 1:
        raise ValueError('Check local UIStacks settings')
    return dict(Authorization='Bearer ' + matches[0])


if __name__ == '__main__':
    if not sys.stdout or sys.stdout.isatty() or len(sys.argv) != 1:
        sys.exit(2)
    try:
        payload = header(Path.home() / '.config/dotfiles/secrets.env')
        sys.stdout.write(json.dumps(payload, separators=(',', ':')) + '\n')
    except Exception:
        sys.exit(1)
