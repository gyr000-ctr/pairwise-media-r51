"""audiolimiter 核心 API（初始未实现，仅标准库）。"""


class Limiter:
    def __init__(self, rate, ceiling, lookahead, release):
        """构造"""
        raise NotImplementedError

    def process(self, samples):
        """处理"""
        raise NotImplementedError

    def gain_reduction(self):
        """最大增益衰减"""
        raise NotImplementedError
