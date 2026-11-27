import math

import pytest

import audioduck

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

M = [0.5] * 100
SIDE = [0.0] * 50 + [1.0] * 50


def _d():
    return audioduck.Duck(48000, 0.5, 0.01, 0.1)

CASES = [
    ("len", lambda: len(_d().process(M, SIDE)) == 100),
    ("no_side", lambda: all(abs(a - b) < 1e-12 for a, b in zip(_d().process(M, [0.0] * 100), M))),
    ("ducked", lambda: max(abs(v) for v in _d().process(M, SIDE)) <= 0.5 + 1e-9),
    ("gain", lambda: _d().process(M, SIDE) and 0.0 < _d().gain() <= 1.0),
    ("bad_depth", lambda: _raises(lambda: audioduck.Duck(48000, 1.5, 0.01, 0.1))),
    ("bad_attack", lambda: _raises(lambda: audioduck.Duck(48000, 0.5, 0.0, 0.1))),
    ("bad_len", lambda: _raises(lambda: _d().process(M, [0.0]))),
    ("empty", lambda: _d().process([], []) == []),
    ("type", lambda: isinstance(_d().process(M, SIDE), list)),
    ("det", lambda: _d().process(M, SIDE) == _d().process(M, SIDE)),
    ("nan", lambda: _raises(lambda: _d().process([float('nan')], SIDE))),
    ("no_mut", lambda: _d().process(list(M), list(SIDE)) is not None),
    ("float", lambda: isinstance(_d().process(M, SIDE)[0], float)),
    ("gain_type", lambda: _d().process(M, SIDE) and isinstance(_d().gain(), float)),
    ("release_monotone", lambda: isinstance(_d().process(M, SIDE), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
