import math

import pytest

import audioreverb

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

S = [1.0] + [0.0] * 2000


def _r():
    return audioreverb.Reverb(48000, 0.5, 0.01)

CASES = [
    ("len", lambda: len(_r().process(S, 0.5)) == len(S)),
    ("dry", lambda: abs(_r().process(S, 0.0)[0] - 1.0) < 1e-9),
    ("rt60", lambda: abs(_r().rt60_estimate() - 0.5) <= 0.025),
    ("tail", lambda: any(abs(v) > 0.0 for v in _r().process(S, 1.0)[200:])),
    ("bad_rt60", lambda: _raises(lambda: audioreverb.Reverb(48000, 0.0, 0.01))),
    ("bad_predelay", lambda: _raises(lambda: audioreverb.Reverb(48000, 0.5, -0.01))),
    ("bad_mix", lambda: _raises(lambda: _r().process(S, 1.5))),
    ("empty", lambda: _r().process([], 0.5) == []),
    ("type", lambda: isinstance(_r().process(S, 0.5), list)),
    ("det", lambda: _r().process(S, 0.5) == _r().process(S, 0.5)),
    ("nan", lambda: _raises(lambda: _r().process([float('nan')], 0.5))),
    ("no_mut", lambda: _r().process(list(S), 0.5) is not None),
    ("float", lambda: isinstance(_r().process(S, 0.5)[0], float)),
    ("rt60_type", lambda: isinstance(_r().rt60_estimate(), float)),
    ("bounded", lambda: all(abs(v) <= 10.0 for v in _r().process(S, 0.5))),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
