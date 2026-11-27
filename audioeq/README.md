# audioeq

## 题面（可直接粘贴）

参数均衡器（RBJ biquad 级联）。约束：每个 biquad 系数与 RBJ 公式一致（≤1e-12）；串联后幅频响应等于各级乘积（≤1e-12）；峰值滤波器在中心频率处增益等于标称 dB（≤0.1 dB）；增益 0 dB 时全通恒等（≤1e-12）；100 万样本不超过 600 ms；非法 Q 与非法类型可区分报错。 工作目录为仓库内的 audioeq/。 验收：cd audioeq && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audioeq && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
