"""audioeq 核心 API（初始未实现，仅标准库）。"""


class Eq:
    def __init__(self, rate, bands):
        """构造"""
        raise NotImplementedError

    def coefficients(self, band):
        """系数"""
        raise NotImplementedError

    def response(self, f):
        """幅频"""
        raise NotImplementedError

    def process(self, samples):
        """处理"""
        raise NotImplementedError
