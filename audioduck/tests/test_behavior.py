import math

import pytest

import audioduck
from audioduck import DuckDepthError, DuckTimeConstantError

RATE = 48000
DEPTH = 0.5
ATTACK = 0.01
RELEASE = 0.1


def _duck(**kw):
    args = dict(rate=RATE, depth=DEPTH, attack=ATTACK, release=RELEASE)
    args.update(kw)
    return audioduck.Duck(**args)


def test_attack_matches_analytic_envelope():
    n = 4000
    out = _duck().process([1.0] * n, [1.0] * n)
    for k in range(n):
        want = 1.0 - DEPTH * (1.0 - math.exp(-(k + 1) / (ATTACK * RATE)))
        assert abs(out[k] - want) <= 1e-6


def test_release_matches_analytic_envelope():
    n_charge = 20000
    d = _duck()
    d.process([1.0] * n_charge, [1.0] * n_charge)
    env0 = d._env
    n = 4000
    out = d.process([1.0] * n, [0.0] * n)
    for k in range(n):
        want = 1.0 - DEPTH * env0 * math.exp(-(k + 1) / (RELEASE * RATE))
        assert abs(out[k] - want) <= 1e-6


def test_attack_constant_does_not_depend_on_attack_phase_threshold():
    # 从包络 0 阶跃到 1 时只经过 attack 分支，时间常数必须恰为 attack。
    n = int(0.02 * RATE)
    out = _duck().process([1.0] * n, [1.0] * n)
    assert abs(out[-1] - (1.0 - DEPTH * (1.0 - math.exp(-0.02 / ATTACK)))) <= 1e-6


def test_gain_hits_depth_floor():
    n = 50000
    d = _duck()
    out = d.process([1.0] * n, [1.0] * n)
    assert abs(d.gain() - (1.0 - DEPTH)) <= 1e-9
    assert abs(out[-1] - (1.0 - DEPTH)) <= 1e-9


@pytest.mark.parametrize("depth", [0.0, 0.25, 1.0])
def test_depth_is_configurable(depth):
    n = 50000
    d = _duck(depth=depth)
    out = d.process([1.0] * n, [1.0] * n)
    assert all(0.0 <= v <= 1.0 + 1e-12 for v in out)
    assert abs(d.gain() - (1.0 - depth)) <= 1e-9


@pytest.mark.parametrize("depth", [0.0, 0.5, 1.0])
def test_no_side_gain_is_exactly_unity(depth):
    n = 10000
    main = [0.3, -0.7, 1.0, 0.0] * (n // 4)
    d = _duck(depth=depth)
    out = d.process(main, [0.0] * len(main))
    assert all(abs(a - b) <= 1e-12 for a, b in zip(out, main))
    assert abs(d.gain() - 1.0) <= 1e-12


def test_no_side_after_side_resets_toward_unity():
    d = _duck()
    d.process([1.0] * 50000, [1.0] * 50000)
    d.process([1.0] * 500000, [0.0] * 500000)
    assert abs(d.gain() - 1.0) <= 1e-6


@pytest.mark.parametrize("delay_s", [0.0, 0.001, 0.01])
def test_delay_aligns_sidechain(delay_s):
    shift = int(round(delay_s * RATE))
    n = shift + 200
    main = [1.0] * n
    side = [1.0] * n  # 延迟线前 shift 个样本被补零，等效于侧链整体右移。
    out = _duck(delay=delay_s).process(main, side)
    # 前 shift 个样本侧链尚为 0：增益必须恰为 1。
    assert all(v == 1.0 for v in out[:shift])
    # 第 shift 个样本开始侧链为 1：增益立即小于 1。
    assert out[shift] < 1.0


def test_delay_matches_manual_shift():
    delay_s = 0.002
    shift = int(round(delay_s * RATE))
    side = ([0.5] * 300 + [0.0] * 200 + [-0.8] * 400)
    main = [1.0] * len(side)
    got = _duck(delay=delay_s).process(main, side)
    want = _duck().process(main, [0.0] * shift + side[: len(side) - shift])
    assert all(abs(a - b) <= 1e-12 for a, b in zip(got, want))


def test_chunked_processing_matches_whole():
    main = [0.5] * 300
    side = [0.0] * 100 + [1.0] * 100 + [0.0] * 100
    whole = _duck(delay=0.002).process(main, side)
    d = _duck(delay=0.002)
    chunked = []
    for i in range(0, len(main), 70):
        chunked += d.process(main[i:i + 70], side[i:i + 70])
    assert whole == chunked


def test_negative_side_is_rectified():
    n = 4000
    out_neg = _duck().process([1.0] * n, [-1.0] * n)
    out_pos = _duck().process([1.0] * n, [1.0] * n)
    assert out_neg == out_pos


def test_large_input_within_budget():
    import time

    n = 1_000_000
    main = [0.5] * n
    side = [0.0] * (n // 2) + [1.0] * (n // 2)
    d = _duck()
    t0 = time.perf_counter()
    out = d.process(main, side)
    elapsed = time.perf_counter() - t0
    assert len(out) == n
    assert elapsed < 0.5


@pytest.mark.parametrize("bad", [-0.1, 1.0 + 1e-9, 1.5, float("nan"), float("inf"), None])
def test_bad_depth_raises_depth_error(bad):
    with pytest.raises(DuckDepthError):
        _duck(depth=bad)


@pytest.mark.parametrize("field", ["attack", "release"])
@pytest.mark.parametrize("bad", [0.0, -0.1, float("nan"), float("inf"), None])
def test_bad_time_constant_raises_time_constant_error(field, bad):
    with pytest.raises(DuckTimeConstantError):
        _duck(**{field: bad})


def test_depth_and_time_constant_errors_are_distinguishable():
    assert DuckDepthError is not DuckTimeConstantError
    with pytest.raises(DuckDepthError) as depth_exc:
        _duck(depth=2.0)
    with pytest.raises(DuckTimeConstantError) as tau_exc:
        _duck(attack=0.0)
    assert not isinstance(tau_exc.value, DuckDepthError)
    assert not isinstance(depth_exc.value, DuckTimeConstantError)
    # 两者都是 ValueError，与原始测试的期望一致。
    assert isinstance(depth_exc.value, ValueError)
    assert isinstance(tau_exc.value, ValueError)


@pytest.mark.parametrize("bad", [-0.001, float("nan"), float("inf")])
def test_bad_delay_raises(bad):
    with pytest.raises(ValueError):
        _duck(delay=bad)


def test_boundary_depths_accepted():
    _duck(depth=0.0)
    _duck(depth=1.0)
