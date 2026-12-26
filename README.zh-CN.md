# AlphaBase

[English](README.md) | **简体中文**

[![CI](https://github.com/skyline93/alphabase/actions/workflows/ci.yml/badge.svg)](https://github.com/skyline93/alphabase/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/types-mypy-blue.svg)](https://mypy-lang.org/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

一个本地优先的市场数据研究底座。契约驱动、数据源可替换、面向长期积累。

```bash
pip install alphabase-market
alphabase export --index 000300
```

## 为什么要有它

做市场数据的难点不在"怎么调接口"，而在于：怎么把一份不断增长、可查询的事实留住，
既不重复抓取已有数据，又不会被上游的某次改动悄悄改变你数字的含义。

AlphaBase 把这件事当成**数据契约**问题来处理，而不是当成缓存问题。

## 它给你什么

- **一份契约，而不是一层封装。** 每个字段在 `contracts/` 里只定义一次：规范名、
  类型、单位，以及最重要的**口径**——这个值是在什么计量基准下产生的。
  下游读的是规范字段，看不到上游接口。
- **换源只影响局部。** 每个字段都带一条有序的 provider 链。某个源变形或消失，
  链路就往下走，契约不动。
- **失败会降级，不会崩。** 传输层负责缓存、节流与退避：限流就等，请求被拒就停，
  代理坏了自动改直连。上游再怎么抽风也不会把整次运行弄断。
- **缺失也是一条被记录的事实。** 缺失值存成 `NULL` 加一个原因码，
  永远不是估算值、插值或者 0。

## 范围

AlphaBase 是数据底座，不是交易系统。它不做实时行情流、不做组合管理、不带界面。
契约里有两类东西是**故意不收**的：需要人工填写的字段，以及能由其他已存事实算出来的
字段——分位数、比率、连续年数都在读取时计算，这样它们不会因为输入的更新而过期。

## 安装

```bash
pip install alphabase-market
```

分发名带后缀是因为 PyPI 上的 `alphabase` 属于另一个无关项目。导入名和命令名都仍是
`alphabase`：

```python
from alphabase.core.contract import load_contracts
```

坦率说明一个风险：若把本项目与另一个 `alphabase` 包装在同一个环境里，
两者会占用同一个导入名，而 pip 不会给出任何提示。请把它们放在不同的虚拟环境中。

需要 Python 3.11 及以上。读取与校验契约本身不需要任何第三方依赖；
数据源部分使用 akshare、pandas 和 openpyxl。

## 用法

抓取某个指数的成分股及其行情与财务数据：

```bash
alphabase export                              # 在工作目录写出 .xlsx
alphabase export --offline                    # 只用已有缓存
alphabase export --refresh                    # 忽略缓存，重新抓取
alphabase export --data-dir ~/alphabase-data  # 把数据放到别处
```

查看契约：

```bash
python -m alphabase.core.contract   # 每个数据集、它的字段与 provider 链
```

在仓库里直接运行也可以：`python main.py ...` 或 `python -m alphabase ...`。

## 文档

- [docs/contract.md](docs/contract.md) —— 数据契约，由契约文件自动生成
- [docs/data-sources.md](docs/data-sources.md) —— 哪个上游接口提供哪个字段、
  代价多少、哪些源可以放心缓存
- [docs/data-gaps.md](docs/data-gaps.md) —— 哪些数据拿不到，以及为什么
- [docs/implementation-plan.md](docs/implementation-plan.md) —— 设计决策与路线图

## 状态

早期阶段。契约已冻结在 v1.0.0 并由测试守护；传输层、数据源与命令行可用。
持久化存储与增量调度是下一步，详见实施计划。

## 参与贡献

欢迎提 issue 和 pull request。请先看 [CONTRIBUTING.md](CONTRIBUTING.md)：
里面有开发环境、`.claude/rules/` 下的各项约定，以及怎么新增一个数据源。

## 许可证

MIT —— 见 [LICENSE](LICENSE)。
