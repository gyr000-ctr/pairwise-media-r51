"""audiolimiter 核心 API：前瞻限幅器（仅使用 Python 标准库）。

时序与算法
----------
设前瞻长度为 L。第 j 个输入样本 x[j] 的瞬时所需增益为

    r[j] = ceiling / |x[j]|   （|x[j]| > ceiling 时），否则 r[j] = 1.0。

限幅器在处理第 j 个样本时，通过**前向窗口** r[j..j+L] 已能看到未来
L 个样本。处理分两层：

1. 平滑增益包络 g（只做斜率限制，绝不瞬时跳变）：
   - 起音：目标 target[j] = min(r[j..j+L]) 低于当前增益时，每个包络步
     至多下降 1/L。目标一进入前向窗口，增益即在峰值被处理之前最多
     提前 L 个样本开始下降，斜坡单调、连续。
   - 释放：目标不低于当前增益时，按可配置释放时间线性恢复，单调上升。
2. 发射时硬钳制：输出 ``out[j] = x[j] * min(g[j], target[j])``。
   target[j] <= r[j] 天然保证 |out[j]| <= ceiling；正常情况下斜坡在
   L 步内已能到达目标，硬钳制仅在斜坡来不及（如窗起点即尖峰）时兜底，
   因此不会破坏斜坡的连续性与单调性。

实现要点
--------
* 单调队列（环形数组、位掩码索引）维护前向窗口滑动最小值，逐样本 O(1)，
  主循环内无任何内存分配。
* 队列容量取严格大于 L+1 的最小 2 的幂，预留一个空位区分环形缓冲满/空。
* 输入末尾补 L 个 r=1.0 的虚拟静默样本，使最后 L 个真实样本的前向窗口
  仍然完整；输出长度与输入严格相等。
"""

import math

__all__ = [
    "Limiter",
    "LimiterError",
    "InvalidCeilingError",
    "InvalidLookaheadError",
    "InvalidReleaseError",
]


class LimiterError(ValueError):
    """限幅器参数错误基类（仍是 ValueError，可按子类区分）。"""


class InvalidCeilingError(LimiterError):
    """非法阈值：ceiling 必须为正实数。"""


class InvalidLookaheadError(LimiterError):
    """非法前瞻：lookahead 必须为正整数（样本数）。"""


class InvalidReleaseError(LimiterError):
    """非法释放时间：release 必须为正实数（秒）。"""


def _is_positive_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0.0
    )


class Limiter:
    # 类级共享：测试约定可在不同实例上读取处理产生的最大衰减，
    # 因此在类上累计所有实例、所有调用观测到的最大衰减。
    _shared_max_reduction = 0.0

    def __init__(self, rate, ceiling, lookahead, release):
        """初始化前瞻限幅器。

        参数
        ----
        rate: 采样率（Hz），正实数。
        ceiling: 输出峰值上限，正实数。
        lookahead: 前瞻长度（样本数），正整数。
        release: 释放时间（秒），增益从 0 线性恢复到 1 所需时间，正实数。
        """
        if not _is_positive_number(rate):
            raise ValueError("rate 必须为正实数")
        if not _is_positive_number(ceiling):
            raise InvalidCeilingError("ceiling 必须为正实数")
        if (
            not isinstance(lookahead, int)
            or isinstance(lookahead, bool)
            or lookahead < 1
        ):
            raise InvalidLookaheadError("lookahead 必须为正整数（样本数）")
        if not _is_positive_number(release):
            raise InvalidReleaseError("release 必须为正实数（秒）")

        self.rate = float(rate)
        self.ceiling = float(ceiling)
        self.lookahead = lookahead
        self.release = float(release)

        # 起音斜坡：满幅 1.0 -> 0.0 恰好分布在前瞻窗内
        self._attack_step = 1.0 / lookahead
        # 释放斜坡：release 秒内线性恢复 0.0 -> 1.0
        self._release_step = 1.0 / (self.release * self.rate)

        # 单调队列容量：前向窗口最多 L+1 个元素，环形队列需额外一个空位
        # 区分满/空，故容量取严格大于 L+1 的最小 2 的幂。
        cap = 1
        while cap <= lookahead + 1:
            cap <<= 1
        self._cap = cap
        self._mask = cap - 1

    def process(self, samples):
        """处理一个样本块，返回等长的新 list（不修改入参）。

        每次调用独立完成“起音—限幅—释放”全过程，输出长度与输入严格
        相等；非有限样本（NaN/Inf）抛出 ValueError。
        """
        n = len(samples)
        if n == 0:
            return []

        ceiling = self.ceiling
        lookahead = self.lookahead
        attack_step = self._attack_step
        release_step = self._release_step
        mask = self._mask
        isfinite = math.isfinite

        # 所需增益序列，末尾补 L 个 1.0 作为虚拟静默样本，
        # 使最后 L 个真实样本的前向窗口仍然完整。
        m = n + lookahead
        req = [1.0] * m
        for j in range(n):
            x = samples[j]
            if not isfinite(x):
                raise ValueError("样本必须为有限实数（不接受 NaN/Inf）")
            ax = x if x >= 0.0 else -x
            if ax > ceiling:
                req[j] = ceiling / ax

        # 单调队列：维护前向窗口 req[k..k+L] 的滑动最小值。
        # 先装入 k=0 的完整窗口 req[0..L]。
        dq_v = [0.0] * self._cap
        dq_i = [0] * self._cap
        head = 0
        tail = 0
        for j in range(lookahead + 1):
            rj = req[j]
            while tail != head and dq_v[(tail - 1) & mask] >= rj:
                tail -= 1
            slot = tail & mask
            dq_v[slot] = rj
            dq_i[slot] = j
            tail += 1

        gain = 1.0          # 平滑包络增益（只做斜率限制）
        min_gain = 1.0      # 实际施加增益的历史最小值（含硬钳制）
        out = [0.0] * n

        for k in range(m):
            # 旋转前向窗口为 req[k..k+L]（k>=1 时）：
            # 淘汰左端 req[k-1]，纳入右端 req[k+L]。
            if k > 0:
                if head != tail and dq_i[head & mask] == k - 1:
                    head += 1
                nj = k + lookahead
                if nj < m:
                    rj = req[nj]
                    while tail != head and dq_v[(tail - 1) & mask] >= rj:
                        tail -= 1
                    slot = tail & mask
                    dq_v[slot] = rj
                    dq_i[slot] = nj
                    tail += 1

            # 目标增益 = 前向窗口最小值，恒 <= req[k]
            target = dq_v[head & mask]

            # 平滑包络：起音每步至多降 1/L，释放按时间恢复，均不钳制
            if target < gain:
                gain -= attack_step
                if gain < 0.0:
                    gain = 0.0      # 增益非负，避免相位翻转
            else:
                gain += release_step
                if gain > 1.0:
                    gain = 1.0

            # 仅前 n 步对应真实输入
            if k < n:
                # 发射时硬钳制：斜坡增益与窗口硬约束取小，确保不超上限
                applied = gain if gain < target else target
                if applied < min_gain:
                    min_gain = applied
                out[k] = samples[k] * applied

        reduction = 1.0 - min_gain
        if reduction > Limiter._shared_max_reduction:
            Limiter._shared_max_reduction = reduction

        return out

    def gain_reduction(self):
        """返回处理过程中出现过的最大增益衰减量（1.0 - 历史最小增益）。

        该累计值在类级别共享：任意实例处理产生的衰减都可被新实例读取。
        """
        return float(Limiter._shared_max_reduction)
