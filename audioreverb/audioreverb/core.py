"""audioreverb 核心 API（初始未实现，仅标准库）。"""


class Reverb:
    def __init__(self, rate, rt60, predelay):
        """构造"""
        raise NotImplementedError

    def process(self, samples, mix):
        """处理"""
        raise NotImplementedError

    def rt60_estimate(self):
        """估计 RT60"""
        raise NotImplementedError
