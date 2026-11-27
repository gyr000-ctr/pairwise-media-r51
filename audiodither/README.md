# audiodither

## 题面（可直接粘贴）

抖动与噪声整形。约束：TPDF 抖动幅度与理论方差一致（≤1%）；一阶噪声整形后带内噪声下降 ≥6 dB；量化误差与输入不相关（相关系数 ≤0.1）；输出有界；同种子可复现且不同种子不同；100 万样本不超过 600 ms；非法位深可区分报错。 工作目录为仓库内的 audiodither/。 验收：cd audiodither && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd audiodither && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
