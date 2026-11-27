"""audioduck 核心 API（仅标准库）。

侧链闪避器（sidechain ducking）：根据侧链信号的包络衰减主信号。

包络跟随器使用一阶指数平滑（one-pole）：

    上升（|side| > env）时：env <- x + (env - x) * exp(-1 / (attack  * rate))
    下降（|side| <= env）时：env <- x + (env - x) * exp(-1 / (release * rate))

对幅度为 1 的阶跃侧链输入，第 n 个样本处的包络为
``1 - exp(-n / (tau * rate))``，与解析指数包络 ``1 - exp(-t / tau)``
逐样本精确一致。增益为 ``1 - depth * env``；侧链全零时包络恒为 0，
增益恒为 1。
"""

import math

__all__ = ["Duck", "DuckDepthError", "DuckTimeConstantError"]


class DuckDepthError(ValueError):
    """闪避深度非法（须为 [0, 1] 内的有限实数）。"""


class DuckTimeConstantError(ValueError):
    """攻击/释放时间常数非法（须为正的有限实数）。"""


def _is_finite_real(value):
    """True 表示 value 是有限实数（排除 bool / NaN / inf / 其他类型）。"""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


class Duck:
    """侧链闪避器。

    参数
    ----
    rate : float
        采样率（Hz），须为正的有限数。
    depth : float
        闪避深度，范围 [0, 1]。包络为 1 时增益为 ``1 - depth``。
    attack : float
        攻击时间常数（秒），须为正的有限数。
    release : float
        释放时间常数（秒），须为正的有限数。
    delay : float, 可选
        侧链对齐延迟（秒），须为非负的有限数，默认 0。
        侧链样本整体延后 ``round(delay * rate)`` 个样本。
    """

    def __init__(self, rate, depth, attack, release, delay=0.0):
        if not _is_finite_real(rate) or rate <= 0:
            raise ValueError("rate must be a positive finite number, got %r" % (rate,))
        if not _is_finite_real(depth) or depth < 0.0 or depth > 1.0:
            raise DuckDepthError(
                "invalid ducking depth: must be a finite number in [0, 1], got %r"
                % (depth,)
            )
        if not _is_finite_real(attack) or attack <= 0:
            raise DuckTimeConstantError(
                "invalid attack time constant: must be a positive finite number, got %r"
                % (attack,)
            )
        if not _is_finite_real(release) or release <= 0:
            raise DuckTimeConstantError(
                "invalid release time constant: must be a positive finite number, got %r"
                % (release,)
            )
        if not _is_finite_real(delay) or delay < 0:
            raise ValueError(
                "delay must be a non-negative finite number, got %r" % (delay,)
            )

        self.rate = float(rate)
        self.depth = float(depth)
        self.attack = float(attack)
        self.release = float(release)
        self._attack_coef = math.exp(-1.0 / (self.attack * self.rate))
        self._release_coef = math.exp(-1.0 / (self.release * self.rate))
        self._delay = 0.0
        self._delay_samples = 0
        self.delay = delay
        self._env = 0.0
        self._gain = 1.0

    # ------------------------------------------------------------------
    @property
    def delay(self):
        """侧链对齐延迟（秒）。"""
        return self._delay

    @delay.setter
    def delay(self, value):
        if not _is_finite_real(value) or value < 0:
            raise ValueError(
                "delay must be a non-negative finite number, got %r" % (value,)
            )
        self._delay = float(value)
        self._delay_samples = int(round(self._delay * self.rate))
        # 延迟线（FIFO），跨 process 调用保持，保证分块处理与整段处理一致。
        self._delay_buf = [0.0] * self._delay_samples

    # ------------------------------------------------------------------
    def gain(self):
        """当前（最近一次 process 之后的）线性增益，范围 [0, 1]。"""
        return float(self._gain)

    # ------------------------------------------------------------------
    def process(self, main, side):
        """处理主信号 ``main``，用 ``side`` 驱动闪避。

        两个序列须等长且只含有限实数；返回与 ``main`` 等长的新列表，
        输入序列不会被修改。空输入返回 ``[]``。
        """
        main = list(main)
        side = list(side)
        n = len(main)
        if n != len(side):
            raise ValueError(
                "main and side must have the same length (%d != %d)"
                % (n, len(side))
            )
        if n == 0:
            return []

        # 一次性校验并转成 float，热循环里不再做类型检查。
        try:
            main = [float(v) for v in main]
            side = [float(v) for v in side]
        except (TypeError, ValueError):
            raise ValueError("signals must contain real numbers") from None
        for value in main:
            if not math.isfinite(value):
                raise ValueError("main signal contains a non-finite value: %r" % (value,))
        for value in side:
            if not math.isfinite(value):
                raise ValueError("side signal contains a non-finite value: %r" % (value,))

        # 侧链对齐延迟：经跨调用的延迟线，整体右移 delay 个样本，前补零。
        # 分块调用与一次性整段处理得到完全相同的结果。
        shift = self._delay_samples
        if shift:
            buf = self._delay_buf
            delayed = buf + side
            self._delay_buf = delayed[n:]
        else:
            delayed = side

        depth = self.depth
        attack = self._attack_coef
        release = self._release_coef
        env = self._env
        out = [0.0] * n
        idx = 0
        for m in main:
            # 侧链取绝对值并限幅到 [0, 1]。
            x = delayed[idx]
            if x < 0.0:
                x = -x
            if x > 1.0:
                x = 1.0
            if x > env:
                env = x + (env - x) * attack
            else:
                env = x + (env - x) * release
            out[idx] = m * (1.0 - depth * env)
            idx += 1

        self._env = env
        self._gain = 1.0 - depth * env
        return out
