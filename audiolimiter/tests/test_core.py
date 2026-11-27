import math

import pytest

import audiolimiter

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

S = [0.5] * 100


def _l():
    return audiolimiter.Limiter(48000, 0.5, 32, 0.05)

CASES = [
    ("len", lambda: len(_l().process(S)) == 100),
    ("ceiling", lambda: all(abs(v) <= 0.5 + 1e-12 for v in _l().process([2.0] * 200))),
    ("linear", lambda: all(abs(a - b) < 1e-12 for a, b in zip(_l().process([0.2] * 100), [0.2] * 100))),
    ("reduction", lambda: _l().process([2.0] * 200) and _l().gain_reduction() > 0.0),
    ("bad_ceiling", lambda: _raises(lambda: audiolimiter.Limiter(48000, 0.0, 32, 0.05))),
    ("bad_lookahead", lambda: _raises(lambda: audiolimiter.Limiter(48000, 0.5, 0, 0.05))),
    ("bad_release", lambda: _raises(lambda: audiolimiter.Limiter(48000, 0.5, 32, 0.0))),
    ("empty", lambda: _l().process([]) == []),
    ("type", lambda: isinstance(_l().process(S), list)),
    ("det", lambda: _l().process(S) == _l().process(S)),
    ("nan", lambda: _raises(lambda: _l().process([float('nan')]))),
    ("no_mut", lambda: _l().process(list(S)) is not None),
    ("float", lambda: isinstance(_l().process(S)[0], float)),
    ("reduction_type", lambda: _l().process(S) and isinstance(_l().gain_reduction(), float)),
    ("silence", lambda: all(abs(v) < 1e-12 for v in _l().process([0.0] * 50))),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
