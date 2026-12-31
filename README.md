# 上手 · 新人培训

把企业手册、工作流程和师傅的经验，变成新人可以一步步跟着学的岗位训练。

[下载前台练习](https://github.com/ityongsheng/xinren-peixun/releases/download/v3.1.0/front-desk.html) · [快速开始](#快速开始) · [使用说明](docs/从知识库到培训-使用说明.md) · [贡献一个带教场景](https://github.com/ityongsheng/xinren-peixun/issues/new?template=01-scenario.yml) · [MIT 许可证](LICENSE)

> “客户催得急，我能先把草稿发给他吗？”
>
> 新人可以先查公司规定，点开回答里的依据，再和一个继续催促的模拟客户练一遍。带教人能看到他有没有核对版本、选对发送方式、留下交付记录。

![新人打开「我的学习」，看到当前任务、学习路线和已完成的项目](docs/images/learning-path.png)

## 欢迎一起共创

**如果你带过新人，欢迎把他们最容易卡住的一步写给我们。** 不用写代码，也不用准备完整的培训手册。

比如，住客拿着旧版时刻表错过了接驳车，要求酒店报销打车费。你希望新人先问哪句话？哪些事可以当场处理？哪些承诺必须先请示？

- [写一个虚构场景](https://github.com/ityongsheng/xinren-peixun/issues/new?template=01-scenario.yml)　写下岗位、对方的第一句话和你判断过关的标准。
- [反馈一个问题](https://github.com/ityongsheng/xinren-peixun/issues/new?template=02-bug.yml)　告诉我们哪一步走不通，或者哪条回答引用错了资料。
- [提改进建议](https://github.com/ityongsheng/xinren-peixun/issues/new?template=03-feature.yml)　分享你希望学员或带教人下一次怎么用。
- [参与开发和文档](CONTRIBUTING.md)　从一条测试、一个交互细节或一次文档修正开始。

所有公开示例请使用虚构信息。请勿上传企业原件、顾客信息、员工记录或密钥。安全问题请走[私密报告渠道](SECURITY.md)。

## 快速开始

### 只想体验一轮带教

下载 [前台练习 HTML 文件](https://github.com/ityongsheng/xinren-peixun/releases/download/v3.1.0/front-desk.html)，用浏览器打开。先故意答错一题，再切换到「带教人」看记录。

这个[独立示例](examples/front-desk.html)有 6 项能力、12 个情境。选题和补练由固定规则驱动，现场确认由你模拟。无需账号或 API 密钥，刷新即重置。

### 运行完整应用

准备 Git 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。在 macOS 或 Linux 终端运行以下命令。首次安装需联网下载依赖。

```sh
git clone https://github.com/ityongsheng/xinren-peixun.git
cd xinren-peixun
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8796 --no-access-log
```

打开 [本机工作台](http://127.0.0.1:8796/)，点 **用示例资料体验 → 确认发布 → 发布并查看 → 开始学习**。按 `Ctrl+C` 停止服务。

基础版使用本机检索、规则编课和脚本对话。无需模型或付费服务。需要模型讲解、复述点评和更自然的对话时，可选配 Apple Silicon 本机 Qwen 或经授权的 DeepSeek。详见[安装与模型配置](docs/setup.md)。

## 用自己的资料带新人

| 带教人 | 新人 |
| --- | --- |
| 上传资料，核对提取结果，按岗位设置可见范围 | 打开「我的学习」，从当前任务开始 |
| 调整培训顺序，勾选要点，设置演练角色和问题 | 阅读原件、提问、用自己的话复述，再模拟处理 |
| 查看练习记录，针对遗漏的动作给出反馈 | 从复盘里找出漏项，换个说法再练一次 |

支持 PDF、DOCX、PPTX、XLSX、CSV、TXT 和 Markdown。扫描件需先做文字识别。PDF 原页预览需要 Poppler，Office 预览还需要 LibreOffice。也可以先用[三份虚构资料](docs/通用企业示例/)跑通导入和编课。

没有现成的 SOP？可以访谈带教师傅、手动整理，或者参考[餐饮、酒店、零售和通用服务情境包](skills/)。创建企业时无需选择行业。

<details>
<summary>看实际界面 · 问答如何核对来源，演练如何处理追问</summary>

#### 查规定，回看依据

![用虚构企业资料提问并展开原文引用](docs/images/grounded-qa.png)

#### 对练，处理一次临时变化

![面对模拟对象的催促，学员可回复并执行模拟操作](docs/images/practice.png)

</details>

## 我们接下来想解决什么

新人最常问的两个问题是“我现在该学什么”和“我能独立做了吗”。

主应用 3.1 记录课程完成情况和演练成绩。**一次演练即使得了 0 分，结束并查看复盘后也可以记录为已完成。** 带教人需单独检查实际操作，不能用完成率决定上岗。

独立示例展示了我们希望一起打磨的下一步。欢迎带着自己的判断标准参与讨论。

- **分开记录完成与掌握。** 漏掉关键动作时，保留这次尝试，安排有针对性的补练。
- **让下一题随表现变化。** 换一种问法，验证新人遇到新情况能否做出判断。
- **把现场验收交给带教人。** 记录谁观察了哪一步、哪些动作能独立完成、哪些还需跟岗。

## 数据与运行范围

默认使用本机 SQLite。`data/` 中的资料、登录数据、练习记录和备份没有单独加密。只有明确勾选共享时，对应岗位的学员才能看到完整原件。分享前请检查隐藏页、批注、图片与文档属性。

启用 DeepSeek 前，负责人需要确认用途和获准外发的资料版本。调用可能产生费用。试用时请使用虚构数据，避免将本机端口直接开放到公网。详见[资料授权、备份和恢复](docs/setup.md)。

## 开发与许可

应用使用 Python、FastAPI、SQLite 和原生 JavaScript，无需前端构建。运行测试用 `.venv/bin/python -m pytest -q tests`。

[资料与访谈 API](API_knowledge.md) · [编课与授权 API](API_training.md) · [情境陪练 API](API_practice.md) · [贡献指南](CONTRIBUTING.md)

项目采用 [MIT License](LICENSE)。欢迎学习、修改、在自己的团队里使用并分享改进。第三方依赖、模型权重和外部服务适用各自的许可与条款。仓库不包含真实企业知识库或模型权重。
