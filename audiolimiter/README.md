# audiolimiter

## 题面（可直接粘贴）

前瞻限幅器。约束：输出峰值严格不超过上限（≤1e-12）；前瞻窗内增益提前下降（起音斜坡单调）；释放时间可配且增益恢复单调；线性段（低于阈值）逐样本不变（≤1e-12）；100 万样本不超过 500 ms；非法阈值与非法前瞻可区分报错。 工作目录为仓库内的 audiolimiter/。 验收：cd audiolimiter && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audiolimiter && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
