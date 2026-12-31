# 一起来做「上手」

最欢迎的贡献是一件具体的小事。你带新人时常说的一句提醒，可能正好能让一道练习更有用。

## 有带教经验，可以从一个场景开始

打开[场景共创表单](https://github.com/ityongsheng/xinren-peixun/issues/new?template=01-scenario.yml)，用自己的话写一段虚构经历。可以参考下面的例子。

| 要写什么 | 示例 |
| --- | --- |
| 岗位和任务 | 交付专员，把定稿交给客户 |
| 对方第一句话 | “离开会还有五分钟，你把草稿先发我看一眼。” |
| 新人能查到什么 | 练习规定写明草稿只限内部使用，交付前需核对最终版本 |
| 怎样算做对 | 说明限制，核实版本，由负责人确认后通过受控链接交付，并登记回执 |
| 怎样算需要重练 | 直接发送附件，或在负责人未确认时自行定稿 |

只写自己有权公开的内容。请重新编写场景，换用虚构岗位人物、规则和数字。即使隐去姓名，也请勿上传真实订单、合同、录音、内部手册和未公开的培训材料。

## 觉得哪里不好用

- [反馈问题](https://github.com/ityongsheng/xinren-peixun/issues/new?template=02-bug.yml)时，请写下操作步骤、期望结果和实际结果。问答引用有误时，最好附上能复现问题的虚构短文和问题。
- [提出改进建议](https://github.com/ityongsheng/xinren-peixun/issues/new?template=03-feature.yml)时，讲清楚谁在什么场景里需要它，以及怎样才算有用。
- 如果涉及权限、资料泄露或密钥，请看[安全报告说明](SECURITY.md)，避免将细节公开。

## 想改代码或文档

1. Fork 仓库，克隆自己的副本。在独立分支完成一项改动。
2. 按 [README](README.md#快速开始) 安装依赖，用示例资料复现你要解决的问题。
3. 补充最小测试。界面改动请同时检查桌面和窄屏，截图只用虚构资料。
4. 检查 `git diff --cached` 和提交记录，再向 `main` 发起 Pull Request。说明解决了什么、如何验证、哪些部分还未测过。

### 从哪里找代码

| 想改什么 | 主要文件 | 可先运行的测试 |
| --- | --- | --- |
| 答疑、原文和知识缺口 | `knowledge.py`、`web/reader.js` | `tests/test_blind_qa.py` |
| 编课、复述和学习进度 | `training.py`、`web/journey.js` | `tests/test_training.py` |
| 情境对话与复盘 | `practice.py`、`web/main.js` | `tests/test_practice_v2.py` |
| 行业情境包 | `skills/*/SKILL.md` 和 `pack.json` | `tests/test_packs.py` |
| 资料授权和模型调用 | `originals.py`、`providers.py` | `tests/test_originals.py`、`tests/test_platform.py` |
| 独立进度演示 | `examples/front-desk.html` | 浏览器中检查答错、补练、换题和现场确认 |

### 本地检查

```sh
.venv/bin/python -m pytest -q tests/test_training.py
.venv/bin/python -m pytest -q tests
```

日常测试使用临时数据库与虚构数据，不要求真实模型密钥。完整文件预览测试还需 Poppler 和 LibreOffice。检查本地模型、浏览器流程或可选的云端调用时，参阅[回归检查](docs/setup.md#回归检查)。云端实测会产生用量。

修改进度判断时，请同时给出一条应通过和一条不应通过的回答。修改资料权限时，请覆盖跨企业、跨岗位和资料换版后的行为。

## 提交前再看一眼

- 只暂存需要的文件。别把 `data/`、`.models/`、`.env`、日志、备份、一次性登录链接或工作聊天带进 Git 历史。
- 新增依赖、图片或示例时说明来源和许可，确保可以公开分发。
- 提交到本项目的代码、文档和示例请按项目的 [MIT 许可证](LICENSE) 贡献。
- 欢迎指出不同意见。讨论具体的工作场景、判断依据和复现步骤，尊重每位参与者。
