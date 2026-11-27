# audioreverb

## 题面（可直接粘贴）

施罗德混响。约束：梳状+全通串联，脉冲响应长度 = 预延迟+RT60（帧数可测）；RT60 与解析 -60 dB 衰减时间差 ≤5%；全通段幅度响应恒 1（≤1e-9）；干湿混合等功率（平方和 1，≤1e-12）；100 万样本不超过 900 ms；非法 RT60 可区分报错。 工作目录为仓库内的 audioreverb/。 验收：cd audioreverb && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audioreverb && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
