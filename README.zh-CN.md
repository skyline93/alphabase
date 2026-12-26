# AlphaBase

[English](README.md) | **简体中文**

[![CI](https://github.com/skyline93/alphabase/actions/workflows/ci.yml/badge.svg)](https://github.com/skyline93/alphabase/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/types-mypy-blue.svg)](https://mypy-lang.org/)
[![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC.svg)](https://pytest.org)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#环境要求)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

一个本地优先的市场数据研究底座。

```bash
pip install alphabase
alphabase export --index 000300
```

它要解决的不是"怎么调接口"，而是"怎么把一份不断增长、可查询的事实长期留住——
不重复抓取、上游接口升级也不会把整条流水线打坏"。

## 它是什么

* 一份**契约**（`contracts/`）：每个字段只定义一次——规范名、类型、单位，
  以及最重要的**口径**（这个值是在什么计量基准下产生的）。
* 一层**传输层**：与外部世界打交道，但永远不会让程序崩溃——磁盘缓存、请求节流、
  指数退避、同域名共享冷却、熔断，以及环境代理不可用时自动改直连。
* 一组**数据源**：抓取事实，并把它们映射到契约的字段名上。
* 一个**本地存储**：随时间持续积累，同一个问题不会向网络问第二次。

## 设计规则

下面这些是代码强制执行的规则，不是口号：

1. **契约是唯一稳定的接口。** 下游读的是规范字段，看不到 akshare，
   也看不到任何上游列名。
2. **存储只放源方观测到的事实。** 需要由其他值算出来的，由下游在读取时计算，不入库；
   需要人工填写的，不进存储。
3. **每个字段都有有序的降级链。** 某个源变形或消失，链路就换到下一个源，
   契约本身不变。
4. **缺失本身也是一条被记录的事实。** 值存为 NULL，同时记下缺失原因码。
   不做估算、不做插值、不拿相邻期的值来填。
5. **口径随数据一起传递。** "营业总收入"和"扣非归母净利润"不能互换，
   也不允许任何下游层把它们静默统一。

## 环境要求

* **Python 3.11+** —— 契约文件是 TOML，用标准库读取，所以 3.11 是硬性下限。
* 运行时依赖：`akshare`、`pandas`、`openpyxl`、`typer`、`rich`
* 仅开发需要：`ruff`、`mypy`、`pytest`、`bandit`、`pip-audit`
  （见 `requirements-dev.txt`）

读取与校验契约本身不需要任何第三方依赖。

支持平台：macOS、Linux、Windows。CI 在 Ubuntu 上覆盖 Python 3.11 / 3.12 / 3.13。

## 用法

加载并查看契约：

```bash
python -m alphabase.core.contract          # 每个数据集的概要
```

重新生成契约文档：

```bash
python tools/gen_contract_doc.py          # 写出 docs/contract.md
python tools/gen_contract_doc.py --check  # 校验文档是否与契约同步（CI 会跑）
```

运行示例导出（指数成分股 + 行情 + 财务指标）：

```bash
alphabase export                              # 在工作目录写出 .xlsx
alphabase export --offline                    # 只用已有缓存
alphabase export --refresh                    # 忽略缓存，重新抓取
alphabase export --data-dir ~/alphabase-data  # 把数据放到别处
alphabase export --help                       # 全部参数
```

直接在仓库里运行（不安装）也可以用 `python main.py ...` 或
`python -m alphabase ...`。

命令行用 [typer](https://typer.tiangolo.com) 构建，输出用
[rich](https://rich.readthedocs.io) 渲染：抓取时有进度提示，结束时给出
抓取日志表和一份数据预览。

## 开发

```bash
pip install -e .
pip install -r requirements-dev.txt

ruff check . && ruff format --check .
mypy
pytest tests/ -q
python -m alphabase.core.contract
python tools/gen_contract_doc.py --check
```

CI 会在每次推送时、在受支持的各个 Python 版本上跑同一套检查，
外加依赖审计与 Bandit 扫描。提交前请先看
[CONTRIBUTING.md](CONTRIBUTING.md) 里列出的设计规则。

### 代码规模

单文件超过 300 行应考虑拆分，超过 500 行必须拆分。目的是让每个模块都便于审阅——
这条靠代码评审执行，而不是靠 linter。

## 文档

* [docs/contract.md](docs/contract.md) —— 数据契约，由契约文件自动生成
* [docs/data-sources.md](docs/data-sources.md) —— 哪个 akshare 接口提供哪个字段、
  代价多少次请求、哪些源可以永久缓存
* [docs/data-gaps.md](docs/data-gaps.md) —— 哪些数据拿不到，以及为什么
* [docs/implementation-plan.md](docs/implementation-plan.md) —— 实施计划与背后的决策

## 状态

契约已冻结在 v1.0.0 并有测试守护。传输层与数据源可用。持久化存储
（SQLite，四个区：原始响应、provider 记录、canonical 记录、缺失矩阵）
与增量调度是接下来的里程碑，详见实施计划。

## 许可证

MIT —— 见 [LICENSE](LICENSE)。
