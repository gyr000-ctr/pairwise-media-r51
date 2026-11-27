# audioduck

## 题面（可直接粘贴）

侧链闪避（ducking）。约束：闪避增益由侧链包络驱动，攻击/释放时间常数与解析指数包络一致（≤1e-6）；无侧链信号时增益恒为 1（≤1e-12）；闪避深度可配且不超过 1；侧链延迟对齐可配；100 万样本不超过 500 ms；非法深度与非法时间常数可区分报错。 工作目录为仓库内的 audioduck/。 验收：cd audioduck && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audioduck && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
