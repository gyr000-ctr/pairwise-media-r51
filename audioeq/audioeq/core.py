"""audioeq 核心 API：RBJ biquad 级联参数均衡器（仅标准库）。

系数严格遵循 Robert Bristow-Johnson 的 Audio EQ Cookbook 公式，
传递函数::

    H(z) = (b0 + b1 z^-1 + b2 z^-2) / (1 + a1 z^-1 + a2 z^-2)

每个 biquad 以归一化系数 (b0, b1, b2, a1, a2) 表示，多级串联时
总幅频响应为各级响应之积。
"""

import math

__all__ = ["Eq", "InvalidFilterTypeError", "InvalidQError"]


# 支持的 RBJ 滤波器类型（Audio EQ Cookbook 全部 8 种）。
_FILTER_TYPES = frozenset((
    "lowpass", "highpass", "bandpass", "notch",
    "allpass", "peak", "lowshelf", "highshelf",
))


class InvalidFilterTypeError(ValueError):
    """非法滤波器类型。"""


class InvalidQError(ValueError):
    """非法 Q 值。"""


def _biquad_coefficients(kind, f0, gain_db, q, rate):
    """按 RBJ Audio EQ Cookbook 计算单个 biquad 的归一化系数。"""
    w0 = 2.0 * math.pi * f0 / rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)

    if kind == "peak" or kind == "lowshelf" or kind == "highshelf":
        amp = 10.0 ** (gain_db / 40.0)
    else:
        amp = 1.0

    if kind == "lowpass":
        b0 = (1.0 - cos_w0) / 2.0
        b1 = 1.0 - cos_w0
        b2 = (1.0 - cos_w0) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "highpass":
        b0 = (1.0 + cos_w0) / 2.0
        b1 = -(1.0 + cos_w0)
        b2 = (1.0 + cos_w0) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "bandpass":
        # 常数 0 dB 峰值增益的带通（cookbook BPFG1 变体）。
        b0 = alpha
        b1 = 0.0
        b2 = -alpha
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "notch":
        b0 = 1.0
        b1 = -2.0 * cos_w0
        b2 = 1.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "allpass":
        b0 = 1.0 - alpha
        b1 = -2.0 * cos_w0
        b2 = 1.0 + alpha
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "peak":
        b0 = 1.0 + alpha * amp
        b1 = -2.0 * cos_w0
        b2 = 1.0 - alpha * amp
        a0 = 1.0 + alpha / amp
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha / amp
    elif kind == "lowshelf":
        sqrt_a = math.sqrt(amp)
        ap = amp + 1.0
        am = amp - 1.0
        b0 = amp * (ap - am * cos_w0 + 2.0 * sqrt_a * alpha)
        b1 = 2.0 * amp * (am - ap * cos_w0)
        b2 = amp * (ap - am * cos_w0 - 2.0 * sqrt_a * alpha)
        a0 = ap + am * cos_w0 + 2.0 * sqrt_a * alpha
        a1 = -2.0 * (am + ap * cos_w0)
        a2 = ap + am * cos_w0 - 2.0 * sqrt_a * alpha
    else:  # highshelf
        sqrt_a = math.sqrt(amp)
        ap = amp + 1.0
        am = amp - 1.0
        b0 = amp * (ap + am * cos_w0 + 2.0 * sqrt_a * alpha)
        b1 = -2.0 * amp * (am + ap * cos_w0)
        b2 = amp * (ap + am * cos_w0 - 2.0 * sqrt_a * alpha)
        a0 = ap - am * cos_w0 + 2.0 * sqrt_a * alpha
        a1 = 2.0 * (am - ap * cos_w0)
        a2 = ap - am * cos_w0 - 2.0 * sqrt_a * alpha

    return (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


class Eq:
    """RBJ biquad 级联参数均衡器。

    ``bands`` 为 ``(type, f0, gain_db, q)`` 四元组序列，
    信号按列表顺序依次通过各级 biquad。
    """

    def __init__(self, rate, bands):
        if not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
            raise ValueError("采样率必须为正数")
        if not bands:
            raise ValueError("至少需要一个滤波频段")

        coeffs = []
        for band in bands:
            try:
                kind, f0, gain_db, q = band
            except (TypeError, ValueError) as exc:
                raise ValueError("频段必须是 (type, f0, gain_db, q) 四元组") from exc

            if not isinstance(kind, str) or kind not in _FILTER_TYPES:
                raise InvalidFilterTypeError("非法滤波器类型: %r" % (kind,))
            if not isinstance(f0, (int, float)) or not math.isfinite(f0) \
                    or f0 <= 0.0 or 2.0 * f0 >= rate:
                raise ValueError("中心频率必须位于 (0, Nyquist) 区间内")
            if not isinstance(gain_db, (int, float)) or not math.isfinite(gain_db):
                raise ValueError("增益必须为有限数值")
            if not isinstance(q, (int, float)) or not math.isfinite(q) or q <= 0.0:
                raise InvalidQError("Q 必须为正数")

            coeffs.append(_biquad_coefficients(kind, float(f0),
                                               float(gain_db), float(q), float(rate)))

        self._rate = float(rate)
        self._coeffs = coeffs

    def coefficients(self, band):
        """返回第 ``band`` 级的归一化系数 (b0, b1, b2, a1, a2)。"""
        if not isinstance(band, int) or not 0 <= band < len(self._coeffs):
            raise ValueError("频段索引越界")
        return self._coeffs[band]

    def response(self, f):
        """频率 ``f``（Hz）处级联系统的幅频响应（线性幅度）。"""
        if not isinstance(f, (int, float)) or not math.isfinite(f) or f < 0.0:
            raise ValueError("频率必须为非负有限值")
        w = 2.0 * math.pi * f / self._rate
        phi = math.cos(w)
        cos2 = 2.0 * phi * phi - 1.0  # cos(2w)

        magnitude = 1.0
        for b0, b1, b2, a1, a2 in self._coeffs:
            num_sq = (b0 + b1 * phi + b2 * cos2) ** 2 \
                + (b1 * math.sin(w) + b2 * math.sin(2.0 * w)) ** 2
            den_sq = (1.0 + a1 * phi + a2 * cos2) ** 2 \
                + (a1 * math.sin(w) + a2 * math.sin(2.0 * w)) ** 2
            magnitude *= math.sqrt(num_sq / den_sq)
        return magnitude

    def process(self, samples):
        """对样本序列跑完整级联，返回新的 ``list[float]``，不修改输入。"""
        # 先物化输入（兼容一次性迭代器）；NaN/Inf 会污染差分状态并静默扩散，直接拒绝。
        out = [float(x) for x in samples]
        isfinite = math.isfinite
        for x in out:
            if not isfinite(x):
                raise ValueError("样本必须为有限数值")
        for b0, b1, b2, a1, a2 in self._coeffs:
            # Transposed Direct Form II，每级两个状态变量。
            z1 = 0.0
            z2 = 0.0
            for i in range(len(out)):
                x = out[i]
                y = b0 * x + z1
                z1 = b1 * x - a1 * y + z2
                z2 = b2 * x - a2 * y
                out[i] = y
        return out
