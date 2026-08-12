# Create Routable Skill

[English](README.md)

[![Tests](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml/badge.svg)](https://github.com/Ninaix0217/create-routable-skill/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

帮助你创建“更容易被 Agent 正确选中”的 Codex Skill，而不只是创建一个被选中后能够运行的 Skill。

`create-routable-skill` 把 Skill 创建变成一套可验证的路由契约流程：发布前明确正向触发、排除边界、相似 Skill 区分和机器可读的回归用例。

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
- 用 curated fixtures 评测符合 contract 的 Human / LLM Semantic Reviewer，并提供 expectation 隔离的 blind run 协议。
- 把路由用例编译成 JSONL 评测集。
- 对外部 fresh-context 运行记录进行确定性评分，并区分直接观测、行为推断和不可观测证据。
- 生成分类指标与 case-level 回归报告，不把隐藏 Router telemetry 当成已知事实。
- 约束 metadata、正文、references、scripts 和 assets 的渐进加载结构。
- 分开评估路由质量和任务执行质量。

## 它不是什么

- 不代替系统 `skill-creator` 处理普通 Skill 脚手架。
- 不负责安装或执行已有 Skill。
- 不负责创建 Plugin。
- 不等于生产级 Embedding 索引、Top-K 召回器或训练式 Router。
- 不调用不存在的 Codex 私有 Router API，不承担通用 Prompt 执行，也看不到隐藏候选分数。
- 冲突扫描脚本只负责生成待检查候选，词法分数不是语义冲突的证明。
- Blind 协议只能阻止正常 Prepare 流程泄露 expectation 和跨 suite 混用；不能证明外部 Reviewer 没有通过其他渠道看到答案。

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

JSON 中的 `level` 为兼容性继续保留，只表示 lexical inspection band；文本输出使用 `LEX-*`，不表示冲突严重度或路由概率。

审查规范边界：

```bash
python skill/create-routable-skill/scripts/review_routing_spec.py \
  examples/terraform-review.spec.json \
  --format json \
  --fail-on error
```

报告使用统一 finding schema，并分别统计每个已声明 neighbor 的 target side 与 neighbor side。可选 `--catalog-root` 只检查给定目录中的名称是否存在，不证明语义冲突或生产路由行为。Finding 与 optional semantic review contract 见 [`references/review.md`](skill/create-routable-skill/references/review.md)。

评测 Semantic Reviewer：

```bash
python skill/create-routable-skill/scripts/benchmark_semantic_review.py \
  skill/create-routable-skill/references/semantic-review-fixtures.json \
  --outputs skill/create-routable-skill/references/semantic-review-reference-output.jsonl \
  --format text \
  --fail-on benchmark
```

Reference output 只是一个符合 contract 的示例，不是自然语言 exact-match 答案。Benchmark 测试 reviewer 对 fixture-defined concepts、evidence、clean control、abstention 和 forbidden claims 的处理，不测试 Runtime Router。

运行 expectation 隔离的 Semantic Review pilot：

```bash
python skill/create-routable-skill/scripts/run_blind_semantic_benchmark.py prepare \
  skill/create-routable-skill/references/semantic-review-fixtures.json \
  --payload run/reviewer-payload.json \
  --manifest run/manifest.json
```

只把生成的 payload 和公开 output contract 交给外部 Reviewer。收到 JSONL 后，再依次使用 `capture`、`verify` 和 `score` 子命令。Runner 不调用模型、不验证 Reviewer 真实身份，也不重新实现 scorer。完整协议见 [`semantic-benchmark.md`](skill/create-routable-skill/references/semantic-benchmark.md#blind-benchmark-protocol)。

生成路由测试：

```bash
python skill/create-routable-skill/scripts/generate_routing_tests.py \
  examples/terraform-review.spec.json \
  --output examples/terraform-review.routing-tests.jsonl
```

评估已观测路由：

```bash
python skill/create-routable-skill/scripts/evaluate_routing.py \
  examples/terraform-review.routing-tests.jsonl \
  --observations path/to/observations.jsonl \
  --output path/to/routing-report.json
```

Observation 格式和证据等级见 [`references/evaluation.md`](skill/create-routable-skill/references/evaluation.md)。评估器不会自己提交 Prompt 或读取内部 Router；外部运行适配器负责 fresh context 和原始请求执行。

七个 Python 工具只使用标准库。

## 评测模型

| 类别 | 评测问题 |
| --- | --- |
| Positive | 应命中时是否选择目标 Skill？ |
| Negative | 面对主题相关但超出范围的请求，是否能拒绝？ |
| Confusable | 能否区分每个相邻 Skill 边界的两侧？ |
| Composition | 能否识别主 Skill、辅助 Skill 和协作关系？ |

任务是否完成和路由是否正确必须分开评分。即使最终任务完成了，没有选中预期 Skill 仍然属于路由失败。

报告必须同时给出直接证据覆盖率、不可观测 case 和 case-level 回归，不能用行为推断冒充生产路由准确率。

## 开发与贡献

```bash
python -m unittest discover -s tests -v
```

CI 会在多个 Python 版本上运行测试，并确认仓库中的示例评测集可以被确定性重新生成。贡献要求见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全问题见 [SECURITY.md](SECURITY.md)。

## 许可证

MIT © 2026 Ninaix0217
