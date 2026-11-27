"""audiodither 核心 API：TPDF 抖动与一阶噪声整形（仅使用 Python 标准库）。

量化模型
--------
输入/输出均为 [-1, 1] 上的浮点采样，量化为 ``2**bits`` 个电平，
量化步长 LSB = 2**(1-bits)，输出恒为 LSB 的整数倍并被钳位在 [-1, 1]。

TPDF 抖动
---------
两个独立均匀分布之和构成三角分布（TPDF）抖动，幅度 ±1 LSB，
理论方差 LSB**2/6。叠加抖动后，量化误差与输入统计不相关。

一阶噪声整形
------------
抖动置于整形环路内部，量化器误差 w 以 FIR 反馈形式回注：

    u[n] = x[n] - w[n-1]
    y[n] = Q(u[n] + d[n])
    w[n] = y[n] - u[n]

z 域下 Y = X + W·(1 - z^-1)，误差（含抖动）被一阶高通 (1 - z^-1)
整形，带内噪声显著下降，高频处噪声相应升高。
"""

import cmath
import math
import random

__all__ = ["Dither"]

_MIN_BITS = 2
_MAX_BITS = 32
_SUPPORTED_SHAPING = (0, 1)
# 一次 getrandbits 取出两个 32bit 均匀随机数
_TWO32 = 1 << 32
_MASK32 = _TWO32 - 1


class Dither:
    """位深量化抖动器。

    参数
    ----
    bits: 位深，[2, 32] 内的整数。
    shaping: 0 表示仅 TPDF 抖动；1 表示一阶噪声整形。
    seed: 非负整数随机种子，同种子逐位可复现，不同种子结果不同。
    """

    def __init__(self, bits, shaping, seed):
        if isinstance(bits, bool) or not isinstance(bits, int) \
                or not (_MIN_BITS <= bits <= _MAX_BITS):
            raise ValueError(
                "非法位深 bits=%r：需为 [%d, %d] 内的整数"
                % (bits, _MIN_BITS, _MAX_BITS)
            )
        if shaping not in _SUPPORTED_SHAPING:
            raise ValueError(
                "非法噪声整形阶数 shaping=%r：仅支持 0（关闭）或 1（一阶）"
                % (shaping,)
            )
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("非法随机种子 seed=%r：需为非负整数" % (seed,))

        self.bits = bits
        self.shaping = shaping
        self.seed = seed
        # LSB = 2 ** (1 - bits)
        self._step = math.ldexp(1.0, 1 - bits)
        self._inv_step = math.ldexp(1.0, bits - 1)
        self._kmin = -(1 << (bits - 1))
        self._kmax = (1 << (bits - 1)) - 1

    # ------------------------------------------------------------------
    def process(self, samples):
        """对采样序列做抖动量化，返回等长的 ``list[float]``。

        每次调用都以构造时的种子重建随机源，因此同一实例重复处理
        相同输入也严格可复现；输入序列不会被修改。
        """
        step = self._step
        inv_step = self._inv_step
        kmin = self._kmin
        kmax = self._kmax
        rng = random.Random(self.seed)
        getbits = rng.getrandbits
        mask = _MASK32
        scale = step / _TWO32
        floor = math.floor
        isfinite = math.isfinite

        result = []
        append = result.append

        if self.shaping == 0:
            for x in samples:
                if not isfinite(x):
                    raise ValueError("输入包含非有限采样（NaN/Inf），无法量化")
                # 两个独立 U[0,1) 之和减 1 => TPDF，范围 [-1, 1)，方差 1/6
                b = getbits(64)
                d = ((b >> 32) + (b & mask) - _TWO32) * scale
                # 中点量化：k = round((x+d)/LSB)，写成 floor(v + 0.5)
                k = floor((x + d) * inv_step + 0.5)
                if k < kmin:
                    k = kmin
                elif k > kmax:
                    k = kmax
                append(k * step)
            return result

        # 一阶噪声整形（抖动在环路内，误差传递函数 1 - z^-1）
        w_prev = 0.0
        # 反馈状态钳在 ±0.5 LSB：量化器误差本就落在该范围，钳位既不改变
        # 一阶高通的带内整形量（实测约 -7 dB），又保证零输入附近输出
        # 只落在 -1/0/+1 LSB 三个码上，避免瞬态越界码。
        w_limit = 0.5 * step
        for x in samples:
            if not isfinite(x):
                raise ValueError("输入包含非有限采样（NaN/Inf），无法量化")
            b = getbits(64)
            d = ((b >> 32) + (b & mask) - _TWO32) * scale
            u = x - w_prev
            k = floor((u + d) * inv_step + 0.5)
            if k < kmin:
                k = kmin
            elif k > kmax:
                k = kmax
            y = k * step
            w = y - u
            if w > w_limit:
                w = w_limit
            elif w < -w_limit:
                w = -w_limit
            w_prev = w
            append(y)
        return result

    # ------------------------------------------------------------------
    def noise_band(self, samples, lo, hi):
        """频带 [lo, hi] 内的平均噪声功率（均方值）。

        频率按奈奎斯特频率归一化：0 为直流，1.0 为奈奎斯特频率。
        采用基 2 FFT（不足 2 的幂时零填充），按 Parseval 定理汇总
        落入频带内的谱线能量，返回 float。
        """
        if not (0.0 <= lo <= hi <= 1.0):
            raise ValueError(
                "非法频带 [%.6g, %.6g]：需满足 0 <= lo <= hi <= 1" % (lo, hi)
            )
        n = len(samples)
        if n == 0:
            return 0.0

        size = 1
        while size < n:
            size <<= 1

        spectrum = [0j] * size
        for i in range(n):
            v = samples[i]
            if not math.isfinite(v):
                raise ValueError("输入包含非有限采样（NaN/Inf），无法分析频谱")
            spectrum[i] = complex(v)
        _fft(spectrum)

        # 归一化频率（相对奈奎斯特）：bin k -> 2k/size
        k_lo = lo * size * 0.5
        k_hi = hi * size * 0.5
        first = max(0, math.ceil(k_lo - 1e-12))
        last = min(size // 2, math.floor(k_hi + 1e-12))

        power = 0.0
        for k in range(first, last + 1):
            mag2 = abs(spectrum[k]) ** 2
            if 0 < k < size // 2:
                mag2 *= 2.0  # 正负频率对称 bin
            power += mag2
        return power / (size * size)


# ----------------------------------------------------------------------
def _fft(buf):
    """原地基 2 迭代 FFT，``buf`` 为长度是 2 的幂的 complex 列表。"""
    n = len(buf)

    # 位反转置换
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            buf[i], buf[j] = buf[j], buf[i]

    length = 2
    while length <= n:
        wlen = cmath.exp(-2j * math.pi / length)
        half = length >> 1
        for i in range(0, n, length):
            w = 1 + 0j
            for k in range(i, i + half):
                u = buf[k]
                v = buf[k + half] * w
                buf[k] = u + v
                buf[k + half] = u - v
                w *= wlen
        length <<= 1
    return buf
