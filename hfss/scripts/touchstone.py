"""Strict Touchstone 1.x S matrix reader. No guessing units, order, noise or mixed-mode data."""
import cmath
import math
from pathlib import Path
import re


def read(path):
    path = Path(path)
    suffix = re.fullmatch(r'\.s([1-9][0-9]*)p', path.suffix.lower())
    if not suffix:
        raise ValueError('expected .sNp')
    n = int(suffix.group(1))
    scale = None
    ports = {}
    data = []
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            body, _, comment = line.partition('!')
            port = re.match(r'\s*Port\[([0-9]+)\]\s*=\s*(.+)', comment, re.I)
            if port:
                i = int(port.group(1))
                if not 1 <= i <= n or i in ports:
                    raise ValueError('invalid port index')
                ports[i] = port.group(2).strip()
            words = body.upper().split()
            if not words:
                continue
            if words[0] == '#':
                if scale or len(words) != 6 or words[2] != 'S' or words[4] != 'R':
                    raise ValueError('expected one explicit S option line')
                scale = {'HZ': 1, 'KHZ': 1e3, 'MHZ': 1e6, 'GHZ': 1e9}.get(words[1])
                fmt, z = words[3], float(words[5])
                if not scale or fmt not in ('RI', 'MA', 'DB') or not math.isfinite(z) or z <= 0:
                    raise ValueError('invalid option line')
            else:
                if not scale or words[0].startswith('['):
                    raise ValueError('only explicit Touchstone 1.x supported')
                data.extend(map(float, words))
    width = 1 + 2*n*n
    if not data or len(data) % width or not all(map(math.isfinite, data)):
        raise ValueError('missing, truncated or nonfinite matrix')
    freq, matrices = [], []
    for k in range(0, len(data), width):
        f = data[k]*scale
        if not math.isfinite(f) or f < 0 or (freq and f <= freq[-1]):
            raise ValueError('non-monotone frequency axis')
        freq.append(f)
        values = []
        for j in range(k+1, k+width, 2):
            a, b = data[j:j+2]
            if fmt == 'MA' and a < 0:
                raise ValueError('negative magnitude')
            if fmt == 'DB':
                a = 10**(a/20)
            value = complex(a,b) if fmt == 'RI' else cmath.rect(a, math.radians(b))
            if not cmath.isfinite(value):
                raise ValueError('nonfinite S')
            values.append(value)
        if n == 2:  # S11 S21 S12 S22 on disk; return row-major for every N.
            values[1], values[2] = values[2], values[1]
        matrices.append(values)
    return {'ports': n, 'names': [ports.get(i) for i in range(1,n+1)], 'ohm': z,
            'format': fmt, 'freq_hz': freq, 's': matrices}


def verify(path, names, ohm, grid):
    result = read(path)
    if not names or len(set(names)) != len(names) or result['names'] != names or not all(names):
        raise ValueError('missing, duplicate or out-of-order port labels')
    if not math.isclose(result['ohm'], float(ohm), rel_tol=1e-10):
        raise ValueError('impedance mismatch')
    if len(grid) != len(result['freq_hz']) or not all(math.isclose(a, float(b), rel_tol=1e-9) for a,b in zip(result['freq_hz'], grid)):
        raise ValueError('frequency grid mismatch')
    return result
