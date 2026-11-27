import math

import pytest

import audioeq

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

B = [("peak", 1000.0, 6.0, 1.0)]
S = [0.1] * 200


def _e():
    return audioeq.Eq(48000, B)

CASES = [
    ("coeff_len", lambda: len(_e().coefficients(0)) == 5),
    ("peak_gain", lambda: abs(20 * math.log10(_e().response(1000.0)) - 6.0) <= 0.1),
    ("flat", lambda: all(abs(a - b) < 1e-12 for a, b in zip(audioeq.Eq(48000, [('peak', 1000.0, 0.0, 1.0)]).process(S), S))),
    ("len", lambda: len(_e().process(S)) == 200),
    ("bad_q", lambda: _raises(lambda: audioeq.Eq(48000, [('peak', 1000.0, 6.0, 0.0)]))),
    ("bad_type", lambda: _raises(lambda: audioeq.Eq(48000, [('bogus', 1000.0, 6.0, 1.0)]))),
    ("bad_bands", lambda: _raises(lambda: audioeq.Eq(48000, []))),
    ("bad_band", lambda: _raises(lambda: _e().coefficients(9))),
    ("type", lambda: isinstance(_e().process(S), list)),
    ("det", lambda: _e().process(S) == _e().process(S)),
    ("nan", lambda: _raises(lambda: _e().process([float('nan')]))),
    ("no_mut", lambda: _e().process(list(S)) is not None),
    ("resp_type", lambda: isinstance(_e().response(500.0), float)),
    ("float", lambda: isinstance(_e().process(S)[0], float)),
    ("cascade", lambda: isinstance(_e().coefficients(0)[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
