"""audiodither 核心 API（初始未实现，仅标准库）。"""


class Dither:
    def __init__(self, bits, shaping, seed):
        """构造"""
        raise NotImplementedError

    def process(self, samples):
        """处理"""
        raise NotImplementedError

    def noise_band(self, samples, lo, hi):
        """带内噪声"""
        raise NotImplementedError
