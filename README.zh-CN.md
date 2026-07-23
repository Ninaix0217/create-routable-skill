# Create Routable Skill

[English](README.md)

[![Tests](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml/badge.svg)](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

帮助你创建“更容易被 Agent 正确选中”的 Codex Skill，而不只是创建一个被选中后能够运行的 Skill。

`create-routable-skill` 把 Skill 创建变成一套可验证的路由契约流程：发布前明确正向触发、排除边界、相似 Skill 区分和可执行回归用例。

## 为什么需要它

一个 Skill 即使实现完全正确，也可能在真实环境中失败：

- Agent 根本没有调用它；
- 名称相近的 Skill 抢走了请求；
- 一个宽泛关键词导致大量误触发；
- 新增 Skill 后，旧 Skill 的路由行为悄悄发生变化。

根本原因是：路由发生在 `SKILL.md` 正文加载之前。选择阶段主要依赖 Skill 的 `name` 和 `description`，所以路由信号必须被当作一等契约设计和测试。

```mermaid
flowchart LR
    A["真实用户请求"] --> B["正例与负例边界"]
    B --> C["目录冲突扫描"]
    C --> D["可路由的名称与描述"]
    D --> E["正例 / 负例 / 易混淆 / 组合测试"]
    E --> F["通过验证的 Skill"]
```

## 它能做什么

- 收集必须命中和必须拒绝的真实请求。
- 明确目标 Skill 与最近邻 Skill 的可观察边界。
- 扫描已安装 Skill 元数据，召回潜在词法冲突。
- 生成结构化路由规范。
- 确定性校验新建与更新契约。
- 把路由用例编译成 JSONL 评测集。
- 约束 metadata、正文、references、scripts 和 assets 的渐进加载结构。
- 分开评估路由质量和任务执行质量。

## 它不是什么

- 不代替系统 `skill-creator` 处理普通 Skill 脚手架。
- 不负责安装或执行已有 Skill。
- 不负责创建 Plugin。
- 不等于生产级 Embedding 索引、Top-K 召回器或训练式 Router。
- 冲突扫描脚本只负责生成待检查候选，词法分数不是语义冲突的证明。

## 安装

直接对 Codex 说：

```text
使用 $skill-installer 安装这个 Skill：
https://github.com/Ninaix0217/create-routable-skill/tree/main/skill/create-routable-skill
```

或者在 Windows PowerShell 中执行：

```powershell
python "$env:USERPROFILE\.codex\skills\.system\skill-installer\scripts\install-skill-from-github.py" `
  --repo Ninaix0217/create-routable-skill `
  --path skill/create-routable-skill
```

安装后，Skill 会在下一轮对话中可用。

## 使用示例

显式设计路由：

```text
使用 $create-routable-skill 设计一个 Terraform 模块审查 Skill。
它不能因为出现 Terraform 就误触发到执行命令、普通基础设施编码或云架构咨询。
```

修复误触发：

```text
我的 spreadsheets Skill 看到 report 就会触发，
连纯文字周报也会被选中。请诊断边界并补充回归测试。
```

目录治理：

```text
发布前审计这个新 Skill 与我现有 Skill 的冲突，
生成正例、负例、易混淆用例和多 Skill 协作用例。
```

## 输出契约

每份路由规范包含：

- `create` 或 `update` 模式；
- canonical name，以及更新时的现有路径；
- 能力目的和首轮路由 description；
- 至少三个正向触发和三个排除场景；
- 与易混淆 Skill 的双向区分；
- 输入、输出和渐进加载资源；
- Positive、Negative、Confusable、Composition 四类测试。

可以查看 [Terraform 审查示例](examples/terraform-review.spec.json) 及其生成的 [JSONL 评测集](examples/terraform-review.routing-tests.jsonl)。

## 命令行工具

校验规范：

```bash
python skill/create-routable-skill/scripts/validate_routing_spec.py \
  examples/terraform-review.spec.json
```

扫描冲突候选：

```bash
python skill/create-routable-skill/scripts/analyze_skill_catalog.py \
  --candidate examples/terraform-review.spec.json \
  --format text
```

生成路由测试：

```bash
python skill/create-routable-skill/scripts/generate_routing_tests.py \
  examples/terraform-review.spec.json \
  --output examples/terraform-review.routing-tests.jsonl
```

三个 Python 工具只使用标准库。

## 评测模型

| 类别 | 评测问题 |
| --- | --- |
| Positive | 应命中时是否选择目标 Skill？ |
| Negative | 面对主题相关但超出范围的请求，是否能拒绝？ |
| Confusable | 能否区分每个相邻 Skill 边界的两侧？ |
| Composition | 能否识别主 Skill、辅助 Skill 和协作关系？ |

任务是否完成和路由是否正确必须分开评分。即使最终任务完成了，没有选中预期 Skill 仍然属于路由失败。

## 开发与贡献

```bash
python -m unittest discover -s tests -v
```

CI 会在多个 Python 版本上运行测试，并确认仓库中的示例评测集可以被确定性重新生成。贡献要求见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全问题见 [SECURITY.md](SECURITY.md)。

## 许可证

MIT © 2026 Ninaix0217
