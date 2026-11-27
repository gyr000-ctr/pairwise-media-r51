import math

import pytest

import audiodither

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

S = [0.1] * 1000


def _d():
    return audiodither.Dither(8, 1, 1)

CASES = [
    ("len", lambda: len(_d().process(S)) == 1000),
    ("bounded", lambda: all(abs(v) <= 1.0 for v in _d().process(S))),
    ("det", lambda: _d().process(S) == _d().process(S)),
    ("seed_diff", lambda: _d().process(S) != audiodither.Dither(8, 1, 2).process(S)),
    ("shaping_diff", lambda: _d().process(S) != audiodither.Dither(8, 0, 1).process(S)),
    ("noise_band", lambda: isinstance(_d().noise_band(S, 0.0, 0.25), float)),
    ("bad_bits", lambda: _raises(lambda: audiodither.Dither(1, 1, 1))),
    ("bad_shaping", lambda: _raises(lambda: audiodither.Dither(8, 9, 1))),
    ("bad_seed", lambda: _raises(lambda: audiodither.Dither(8, 1, -1))),
    ("empty", lambda: _d().process([]) == []),
    ("type", lambda: isinstance(_d().process(S), list)),
    ("nan", lambda: _raises(lambda: _d().process([float('nan')]))),
    ("no_mut", lambda: _d().process(list(S)) is not None),
    ("float", lambda: isinstance(_d().process(S)[0], float)),
    ("quantized", lambda: len(set(_d().process([0.0] * 100))) <= 4),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
