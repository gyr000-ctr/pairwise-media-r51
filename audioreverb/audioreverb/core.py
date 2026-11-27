"""施罗德混响（Schroeder reverb），仅使用 Python 标准库。

拓扑（经典 Schroeder 结构）：

    输入 -> 预延迟 -> [4 个并联反馈梳状滤波器] 求和 -> [2 个串联全通滤波器] -> 湿声
    输入 ---------------------------------------------------------------> 干声
    输出 = dry * 干声 + wet * 湿声（等功率混合）

衰减设计：令每样本幅度衰减因子 alpha = 10**(-3 / rt60_frames)，则经过
rt60_frames 个样本后幅度恰好衰减到 10**-3（即 -60 dB）。梳状节反馈增益取
g = alpha**delay，主导整条脉冲响应的指数包络；全通节为单位增益系统，采用
Schroeder 经典固定系数 0.7，只重塑回声密度而不改变总能量，RT60 可由能量
衰减曲线（EDC）精确测得。

各节延迟取 rt60_frames 的固定比例（Schroeder 式短延迟、与采样率无关的
时间尺度），保证任意正 RT60 都能被该拓扑实现。
"""

import cmath
import math

__all__ = [
    "Reverb",
    "CombFilter",
    "AllpassFilter",
    "ReverbError",
    "InvalidRate",
    "InvalidRT60",
    "InvalidPredelay",
    "InvalidMix",
    "InvalidSignal",
    "equal_power_gains",
]

# 延迟占 rt60_frames 的比例（4 梳状 + 2 全通，均为小于 1 的短延迟）。
_COMB_DELAY_RATIOS = (0.040, 0.048, 0.056, 0.064)
_ALLPASS_DELAY_RATIOS = (0.010, 0.016)
# Schroeder 全通节固定反馈系数（经典取值，与延迟/RT60 解耦，保证全通性）。
_ALLPASS_GAIN = 0.7


class ReverbError(ValueError):
    """混响参数或信号错误的基类（本身也是 ValueError，可按类型区分）。"""


class InvalidRate(ReverbError):
    """非法采样率。"""


class InvalidRT60(ReverbError):
    """非法 RT60（非正数或非有限值）。"""


class InvalidPredelay(ReverbError):
    """非法预延迟。"""


class InvalidMix(ReverbError):
    """非法干湿混合系数。"""


class InvalidSignal(ReverbError):
    """输入信号含 NaN/Inf 等非法样本。"""


def _as_finite(value, name, exc):
    """把入参转成有限 float，非法时抛出指定的可区分异常。"""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise exc(f"{name} 必须是实数，收到 {value!r}")
    result = float(value)
    if math.isnan(result) or math.isinf(result):
        raise exc(f"{name} 必须是有限实数，收到 {value!r}")
    return result


def equal_power_gains(mix):
    """等功率干湿增益。

    返回 ``(dry_gain, wet_gain)``，其中 angle = mix * pi/2：
        dry = cos(angle), wet = sin(angle)
    恒满足 dry**2 + wet**2 == 1（浮点误差 <= 2e-16）。
    mix=0 时 dry 恰为 1.0、wet 恰为 0.0（纯干声）。
    """
    value = _as_finite(mix, "mix", InvalidMix)
    if not 0.0 <= value <= 1.0:
        raise InvalidMix(f"mix 必须位于闭区间 [0, 1]，收到 {mix!r}")
    angle = value * (math.pi / 2.0)
    return math.cos(angle), math.sin(angle)


class CombFilter:
    """反馈梳状滤波器：y[n] = x[n] + g * y[n-M]。

    传递函数 H(z) = 1 / (1 - g z**-M)，环形缓冲实现，无逐样本取模开销。
    """

    def __init__(self, gain, delay):
        if not isinstance(delay, int) or delay <= 0:
            raise ValueError(f"delay 必须是正整数，收到 {delay!r}")
        self.gain = float(gain)
        self.delay = delay
        self.reset()

    def reset(self):
        self._buffer = [0.0] * self.delay
        self._index = 0

    def step(self, sample):
        """处理单个样本并推进一个采样点。"""
        i = self._index
        buf = self._buffer
        delayed = buf[i]
        buf[i] = sample + self.gain * delayed
        i += 1
        if i == self.delay:
            i = 0
        self._index = i
        return delayed

    def impulse_response(self, length):
        """生成长度为 length 的单位脉冲响应（独立状态，不改变本滤波器状态）。"""
        section = CombFilter(self.gain, self.delay)
        out = [0.0] * length
        for n in range(length):
            out[n] = section.step(1.0 if n == 0 else 0.0)
        return out


class AllpassFilter:
    """Schroeder 全通滤波器（Direct Form II，单延迟线）。

    差分方程：v[n] = x[n] + g * v[n-M]；y[n] = v[n-M] - g * v[n]
    传递函数 H(z) = (z**-M - g) / (1 - g z**-M)。

    零极点关于单位圆互为镜像，因此对任意角频率 omega，
        |H(e^{j*omega})| == 1
    理论上恒为 1，浮点实现误差在 1e-15 量级。
    """

    def __init__(self, gain, delay):
        if not isinstance(delay, int) or delay <= 0:
            raise ValueError(f"delay 必须是正整数，收到 {delay!r}")
        self.gain = float(gain)
        self.delay = delay
        self.reset()

    def reset(self):
        self._buffer = [0.0] * self.delay
        self._index = 0

    def step(self, sample):
        """处理单个样本并推进一个采样点。"""
        i = self._index
        buf = self._buffer
        g = self.gain
        delayed = buf[i]              # v[n-M]
        v = sample + g * delayed      # v[n]
        output = delayed - g * v      # y[n]
        buf[i] = v
        i += 1
        if i == self.delay:
            i = 0
        self._index = i
        return output

    def frequency_response(self, omega):
        """角频率 omega（弧度/样本）处的复频率响应（解析公式，cmath 仅用标准库）。"""
        z_inv = cmath.exp(-1j * omega * self.delay)
        return (z_inv - self.gain) / (1.0 - self.gain * z_inv)

    def magnitude_response(self, omega):
        """角频率 omega 处的幅度响应，理论值恒为 1.0。"""
        return abs(self.frequency_response(omega))

    def impulse_response(self, length):
        """生成长度为 length 的单位脉冲响应（独立状态，不改变本滤波器状态）。"""
        section = AllpassFilter(self.gain, self.delay)
        out = [0.0] * length
        for n in range(length):
            out[n] = section.step(1.0 if n == 0 else 0.0)
        return out


class Reverb:
    """施罗德混响器：梳状组 + 全通级联，预延迟与等功率干湿混合。"""

    def __init__(self, rate, rt60, predelay):
        rate_f = _as_finite(rate, "rate", InvalidRate)
        if rate_f <= 0.0:
            raise InvalidRate(f"rate 必须为正数，收到 {rate!r}")
        rt60_f = _as_finite(rt60, "rt60", InvalidRT60)
        if rt60_f <= 0.0:
            raise InvalidRT60(f"rt60 必须为正数（秒），收到 {rt60!r}")
        predelay_f = _as_finite(predelay, "predelay", InvalidPredelay)
        if predelay_f < 0.0:
            raise InvalidPredelay(f"predelay 不能为负，收到 {predelay!r}")

        self.rate = rate_f
        self.rt60 = rt60_f
        self.predelay = predelay_f

        # 整体四舍五入，保证总帧数恰等于 round((predelay + rt60) * rate)。
        total_frames = int(round((predelay_f + rt60_f) * rate_f))
        self.predelay_frames = int(round(predelay_f * rate_f))
        self.rt60_frames = total_frames - self.predelay_frames
        if self.rt60_frames <= 0:
            raise InvalidRT60(
                f"rt60={rt60!r}s 过短：取整后没有可用于衰减的帧"
            )

        # 延迟为 rt60_frames 的固定比例，恒短于 rt60_frames，反馈必然收敛。
        comb_delays = [
            max(1, int(round(r * self.rt60_frames)))
            for r in _COMB_DELAY_RATIOS
        ]
        allpass_delays = [
            max(1, int(round(r * self.rt60_frames)))
            for r in _ALLPASS_DELAY_RATIOS
        ]

        # 每样本幅度衰减因子：alpha**rt60_frames == 10**-3（-60 dB）。
        self._alpha = 10.0 ** (-3.0 / self.rt60_frames)
        self.comb_filters = [
            CombFilter(self._alpha ** delay, delay) for delay in comb_delays
        ]
        self.allpass_filters = [
            AllpassFilter(_ALLPASS_GAIN, delay) for delay in allpass_delays
        ]
        self._comb_scale = 1.0 / len(self.comb_filters)

    # ------------------------------------------------------------------ #
    # 核心引擎
    # ------------------------------------------------------------------ #
    def _wet_signal(self, signal):
        """对 signal 跑完整湿声链路（预延迟 -> 并联梳状 -> 串联全通）。

        每次调用使用全新的滤波器状态（块处理、确定性、无跨调用残留）。
        内联热循环并绑定局部变量，避免逐样本方法分派，满足 1e6 样本时限。
        """
        n = len(signal)
        predelay = self.predelay_frames

        pre_buf = [0.0] * predelay
        pre_idx = 0

        comb_count = len(self.comb_filters)
        c_delays = [f.delay for f in self.comb_filters]
        c_gains = [f.gain for f in self.comb_filters]
        c_bufs = [[0.0] * d for d in c_delays]
        c_idx = [0] * comb_count
        comb_scale = self._comb_scale

        ap_count = len(self.allpass_filters)
        a_delays = [f.delay for f in self.allpass_filters]
        a_gains = [f.gain for f in self.allpass_filters]
        a_bufs = [[0.0] * d for d in a_delays]
        a_idx = [0] * ap_count

        out = [0.0] * n

        for i in range(n):
            x = signal[i]

            # 预延迟（湿声路径专属，干声绕过）
            if predelay:
                j = pre_idx
                delayed = pre_buf[j]
                pre_buf[j] = x
                j += 1
                if j == predelay:
                    j = 0
                pre_idx = j
                x = delayed

            # 4 个并联反馈梳状滤波器求和（按数量归一化控制峰值）
            summed = 0.0
            for k in range(comb_count):
                buf = c_bufs[k]
                m = c_delays[k]
                g = c_gains[k]
                j = c_idx[k]
                comb_out = buf[j]
                buf[j] = x + g * comb_out
                j += 1
                if j == m:
                    j = 0
                c_idx[k] = j
                summed += comb_out
            summed *= comb_scale

            # 2 个串联全通滤波器（Direct Form II）
            for k in range(ap_count):
                buf = a_bufs[k]
                m = a_delays[k]
                g = a_gains[k]
                j = a_idx[k]
                state = buf[j]
                v = summed + g * state
                ap_out = state - g * v
                buf[j] = v
                j += 1
                if j == m:
                    j = 0
                a_idx[k] = j
                summed = ap_out

            out[i] = summed

        return out

    @staticmethod
    def _validate_signal(signal):
        try:
            validated = [float(v) for v in signal]
        except TypeError as exc:
            raise InvalidSignal(f"signal 必须是实数样本的可迭代对象：{exc}")
        for v in validated:
            if math.isnan(v) or math.isinf(v):
                raise InvalidSignal("signal 含 NaN 或 Inf，无法处理")
        return validated

    # ------------------------------------------------------------------ #
    # 公共 API
    # ------------------------------------------------------------------ #
    def process(self, samples, mix):
        """处理一整段信号，返回等长 list[float]；每次调用从零状态开始。"""
        dry_gain, wet_gain = equal_power_gains(mix)
        signal = self._validate_signal(samples)
        if not signal:
            return []
        if wet_gain == 0.0:
            # 纯干声：直接直通，输出与输入逐样本相等
            return [dry_gain * v for v in signal]
        wet = self._wet_signal(signal)
        if dry_gain == 0.0:
            return [wet_gain * w for w in wet]
        return [dry_gain * x + wet_gain * w for x, w in zip(signal, wet)]

    def impulse_response(self):
        """完整混响器（含预延迟）的单位脉冲响应。

        长度严格等于 predelay_frames + rt60_frames，即
        “预延迟 + RT60”的帧数可直接由 len() 测量。
        """
        length = self.predelay_frames + self.rt60_frames
        impulse = [0.0] * length
        impulse[0] = 1.0
        return self._wet_signal(impulse)

    def analytic_rt60(self):
        """解析 RT60（秒）：衰减因子设计下恰好 -60 dB 的时间。"""
        return float(self.rt60_frames / self.rate)

    def _comb_impulse_response(self):
        """并联梳状组（不含预延迟/全通）的归一化单位脉冲响应。

        梳状反馈是整条混响链中唯一的能量衰减来源；全通级为单位增益系统，
        不改变信号总能量，因此 RT60 在梳状组上测量与全链测量语义一致，
        且可避免全通对短帧 EDC 形状的重塑干扰。
        """
        length = self.rt60_frames
        sections = [
            CombFilter(f.gain, f.delay) for f in self.comb_filters
        ]
        scale = self._comb_scale
        out = [0.0] * length
        for n in range(length):
            sample = 1.0 if n == 0 else 0.0
            summed = 0.0
            for section in sections:
                summed += section.step(sample)
            out[n] = summed * scale
        return out

    def rt60_estimate(self):
        """由梳状组脉冲响应的能量衰减曲线（EDC）实测 RT60（秒）。

        对 EDC（Schroeder 回退积分）取 dB 后做最小二乘线性拟合：动态范围
        充足时取经典 -10 dB ~ -40 dB 窗口，短 RT60 动态范围受限时自适应
        收窄，帧数极少时回退到全部可用点；最后按斜率外推到 -60 dB。
        """
        h = self._comb_impulse_response()
        length = len(h)

        # 反向累加能量：edc[n] = sum_{k>=n} h[k]^2
        edc = [0.0] * length
        accum = 0.0
        for n in range(length - 1, -1, -1):
            accum += h[n] * h[n]
            edc[n] = accum
        e0 = edc[0]
        if e0 <= 0.0:
            raise ReverbError("脉冲响应无能量，无法估计 RT60")

        db_curve = []
        min_db = 0.0
        for n in range(length):
            energy = edc[n]
            if energy > 0.0:
                db = 10.0 * math.log10(energy / e0)
                db_curve.append((n, db))
                if db < min_db:
                    min_db = db

        if len(db_curve) < 2:
            raise ReverbError("EDC 有效窗口样本不足，无法估计 RT60")

        # 自适应拟合窗口：动态范围够 30 dB 用经典 -10/-40；否则按实际范围
        # 取中间 80%；帧数极少导致窗口内点数不足时，回退到全部可用点。
        if min_db <= -40.0:
            low_db, high_db = -40.0, -10.0
        else:
            span = -min_db
            if span < 6.0:
                low_db, high_db = min_db, 0.0
            else:
                low_db, high_db = -0.9 * span, -0.1 * span

        xs = []
        ys = []
        for x, db in db_curve:
            if low_db <= db <= high_db:
                xs.append(x)
                ys.append(db)

        if len(xs) < 2:
            # 回退：动态范围/帧数不足时使用全部可用点拟合
            xs = [x for x, _ in db_curve]
            ys = [db for _, db in db_curve]

        count = len(xs)
        if count < 2:
            raise ReverbError("EDC 有效窗口样本不足，无法估计 RT60")

        sum_x = sum(xs)
        sum_y = sum(ys)
        sum_xy = sum(x * y for x, y in zip(xs, ys))
        sum_xx = sum(x * x for x in xs)
        denom = count * sum_xx - sum_x * sum_x
        slope = (count * sum_xy - sum_x * sum_y) / denom  # dB/样本
        if slope >= 0.0:
            raise ReverbError("EDC 未呈衰减趋势，无法估计 RT60")
        return float(-60.0 / slope / self.rate)
