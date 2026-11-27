# Quick Cognition v2

> ⚠️ **半成品**——核心机制已可用，报告质量仍在迭代中。欢迎 Issue 讨论。

对具体技术/概念建立有事实溯源的认知地图。

输入一个具体技术/概念/工具/方法/算法/协议/框架/模型，输出一份 HTML 报告，包含 **7 维结构**（核心比喻 + 历史/结构/功能/本质 + 横纵交汇 + 回到本质）。

## 🎯 适用场景

| ✅ 适用 | ❌ 不适用 |
|--------|----------|
| 想深入了解一个具体技术（如 Docker、Transformer、RAG、Agent）| 简单查询（"X 是什么"）→ 直接问 |
| 想深入理解一个抽象概念（如 自由、爱、熵、正义、美）|  |

> 💡 本 skill 的目标是**能认识任何事物**——具体技术用 7 维结构（已验证 RAG、Agent 两个案例），抽象概念路由到 essay 模式（roadmap 中）。各 mode 内置"同类对比"维度，但**不**支持 A vs B 形式的多事物并列对比。

## 🚀 快速开始

### 触发词

对 Claude 说：
- 「帮我认知一下 XX」（XX 是具体技术）
- 「了解一下 XX」
- 「深度研究 XX」

### 示例

> 「帮我认知一下 RAG」

Claude 会自动：
1. 识别为概念/技术模式 → 加载 `modes/concept.md`
2. 联网搜索 5+ 次
3. 填双层预收集卡（A 段事实 + B 段推断）
4. 按 7 维度（核心比喻 + 4 维 + 横纵交汇 + 回到本质）生成 HTML 报告
5. 调用 `tools/quality_check.py` 跑 12 项工具化静态质检
6. 通过后用浏览器自动打开

## 📦 安装

### 方式 1：从 GitHub 安装（推荐）

```bash
claude plugin install https://github.com/Foggy-liu/quickCG
```

### 方式 2：从 .skill 包安装

1. 下载最新 [Release](https://github.com/Foggy-liu/quickCG/releases) 的 `.skill` 文件
2. 解压到 Claude Code skills 目录：

```bash
# Windows 全局
Expand-Archive -Path "quick-cognition-v2.skill" -DestinationPath "C:\Users\Liu\.claude\skills\quick-cognition-v2" -Force

# Mac/Linux 全局
mkdir -p ~/.claude/skills/quick-cognition-v2
unzip quick-cognition-v2.skill -d ~/.claude/skills/quick-cognition-v2
```

## 🏗️ 项目结构

```
quickCG/
├── SKILL.md            # 路由器（Claude 加载入口）
├── README.md           # 本文件（GitHub 主页）
├── DEVELOPER.md        # 开发者文档（迭代历史、设计原则）
├── LICENSE             # MIT 许可证
├── modes/              # 4 个模式文件
│   ├── concept.md      # 默认模式（技术/科学/数学/商业/法律/医学等可结构化知识对象）
│   ├── entity.md       # 实体/组织（人物/公司/项目/学派；规划中）
│   ├── event.md        # 事件/现象（规划中）
│   └── abstract.md     # 抽象概念引导（roadmap）
├── tools/
│   ├── quality_check.py         # 12 项静态质检工具（v2.5 新增）
│   ├── fetch_sources.py         # 抓取来源原文作为事实核查证据（v2.5.3）
│   ├── prepare_llm_score.py     # 生成 LLM 评分 prompt
│   ├── run_llm_score.py         # 调用 Anthropic 兼容端点评分
│   ├── aggregate_scores.py      # 校验 + 加权 + 硬门槛
│   ├── analyze_stability.py     # 重复评分稳定性分析（v2.5.3）
│   └── threshold_sensitivity.py # 门槛变更影响分析（v2.5.3）
├── benchmarks/        # 评测集（manifest + 运行结果）
└── templates/
    └── report.html     # HTML 报告模板
```

## 🎨 核心机制：双层预收集卡

为防止 AI "凭印象写"导致事实错误，**写报告前必须先填双层卡**：

```markdown
### A. 事实地基（必须可追溯，标 [N]）
| # | 类型 | 拟用事实 | 来源 [N] | 可信度 |
|---|------|---------|---------|--------|
| 1 | 数字 | 28.4 BLEU | [1] | [✓ 可靠] |
| 2 | 日期 | 2017-06-12 论文提交 | [1] | [✓ 可靠] |

### B. 推断上层（基于 A 段，标"推断"无需 [N]）
| # | 拟写推断 | 引用的事实（来自 A 段）|
|---|---------|---------------------|
| 1 | "Transformer 是范式重构而非更好模型" | 引用 A-#1 + A-#2 |
```

**规则**：
- A 段事实必须有 `[N]` 来源；不确定的标 `[? 未知]`
- B 段推断必须引用 A 段事实编号；不能含具体数字/日期/人名
- B 段占总字数 ≤ 50%
- **正文 `[△ 推断]` 标签后不得使用 `A-#X / B-#X` 等预收集卡内部编号**（v2.5.2 新增）——A/B 段分类是写作过程的脚手架，读者看不到预收集卡。推断后只能跟台账 `[N]` 编号或直接省略

详见 `SKILL.md` 第二步.5。

## 📊 质检（12 项工具化静态质检，v2.5 新增）

报告生成后**必须**通过 `tools/quality_check.py` 的 12 项检查（任意一项 FAIL 即视为报告未通过，需修复后重跑）：

| 编号 | 检查项 | 来源 |
|------|--------|------|
| C1 | 联网搜索次数 ≥ 5 | 调用方显式传入 |
| C2 | 正文 `.content` 内 ≥ 1 个 `.tag-unknown` | DOM 扫描 |
| C3 | AI 味词命中数 ≤ 3 | `concept.md:510-520` 词表 |
| C4 | 来源台账 ≥ 3 个 HTTP/HTTPS URL | DOM 扫描 |
| C5 | 存在 `.quality-check` 节点 | DOM 扫描 |
| C6 | 正文 `[N]` 引用必须与来源台账编号双向闭合 | DOM 扫描 |
| C7 | 每条来源必须有 编号 + URL + 访问时间 + 关键事实 | DOM 扫描 |
| C8 | 报告尾部顺序：内容 → 免责声明 → 来源 → 质检 → 导出 | DOM 顺序检查 |
| C9 | 报告核心结构（TL;DR/维度/架构图/场景卡/导出函数） | DOM 扫描 |
| C10 | 内部自检短语不泄漏到正文 | 短语表（6 词）|
| C11 | 可靠标签带来源编号、可靠/推断不混用 | DOM 扫描 |
| C12 | 质检自报数值不作为扫描依据（DOM 独立判断） | 工具契约 |

**运行命令**：

```bash
python tools/quality_check.py <报告.html> --mode concept --search-count <实际搜索次数>
```

**退出码**：`0` PASS / `1` FAIL / `2` 工具异常。JSON 输出到 stdout，由调用方决定是否修复。

详见 `DEVELOPER.md` v2.5 改进 7。

## 🧪 质量评测（v2.5.3 新增）

静态质检只回答"机械规则过没过"，不回答"内容好不好"。这套评测用**真实 LLM 评审**补上后半段。

### 双轨评测

| 轨道 | 工具 | 回答的问题 | 是否可复现 |
|------|------|-----------|-----------|
| 静态 | `tools/quality_check.py` | 来源台账闭合？引用编号对得上？AI 味词超标？ | ✅ 完全确定性 |
| 主观 | `tools/run_llm_score.py` | 比喻是否贴切？结构是否讲清？事实是否经得起抽查？ | ⚠️ 有 ±5 分抖动 |

主观轨的输入是**报告 + 来源台账原文抓取**（`tools/fetch_sources.py`）——不给原文，评审只能把无法回忆的事实一律标 `unverifiable`，D8 会被系统性压低。

### 实测结果（5 主题 × 3 重复 = 15 次真实评分）

**稳定性**（同 prompt、同模型、`temperature=0`、重复 3 次）：

| 指标 | 结果 |
|------|------|
| verdict 一致率 | **5/5**（15 次评分无一例翻转） |
| D8 事实可靠性 | **完全稳定**（3 次全部同分，抖动 0） |
| 总分落在 ±5 分内 | **4/5**（最大抖动 6.4 分） |
| 单维度最大抖动 | 1 分（集中在 D2/D3/D5/D9 等主观维度；D1/D7/D8 抖动为 0） |

**修 bug 前后对比**（`concept-baseline-01` vs `concept-stability-01`）：

| 样本 | baseline（无来源原文） | 修复后（有来源原文） | D8 |
|------|---------------------|-------------------|-----|
| rag-v3 | 96.0 PASS | 89.2 REVIEW | 4 → 3 |
| transformer-v1 | 84.4 REVIEW | 94.6 **PASS** | 3 → 4 |
| tcp-v1 | 76.6 FAIL | 85.4 REVIEW | 2 → 3 |
| redis-v1 | 68.2 FAIL | 84.0 REVIEW | 2 → 3 |
| kubernetes-v1 | 66.8 FAIL | 85.4 REVIEW | 2 → 3 |
| **整体 verdict** | **FAIL** | **REVIEW** | |

两个关键结论：

1. **D8 偏低是"证据缺失"，不是"门槛过严"**。给评审原文后，5 个样本的 D8 全部上升，整体 verdict 从 FAIL 翻到 REVIEW。`threshold_sensitivity.py` 实测：把 `fact_minimum` 从 3 降到 2，**verdict 一个都不变**——因为 D8 ≤ 2 会同时拖垮 `minimum_dimension`，单降 fact_min 是无效操作。修证据比调门槛有效。
2. **rag-v3 反而降了 6.8 分**——拿到 arXiv 原文后，评审发现报告存在过度声明。**这是评测变严的证据，不是评分变差的证据。**

### provider 模型兼容性（实测）

评分任务对模型有特殊要求——**必须能完整输出 JSON**：

| 模型 | stop_reason | thinking token | 正文 | 可用 |
|------|-------------|----------------|------|------|
| **MiniMax-M3** | end_turn | 0 | 完整 JSON | ✅ |
| MiniMax-M2.5 | max_tokens | 2745 | 被截断 | ⚠️ 需更大 max_tokens |
| MiniMax-M2.7 | max_tokens | 4095 | 空 | ❌ |
| MiniMax-M3.1-Flash | max_tokens | 4095 | 空 | ❌ |

M3.1-Flash / M2.7 强制 adaptive thinking 且 `thinking.type=disabled` 被拒，把整个 token 预算耗在思考上、**不产出正文**。

```bash
# 复现完整评测
python tools/fetch_sources.py --report reports/<主题>.html --out source_evidence/<主题>.json
python tools/prepare_llm_score.py --report reports/<主题>.html --static-result static/<主题>.json \
    --template tools/scorecard_template.json --source-evidence source_evidence/<主题>.json \
    --out llm_tasks/<主题>.json --prompt-out llm_prompts/<主题>.md
python tools/run_llm_score.py --batch <run_dir> --out-dir <run_dir>/llm_scores_rep1 --temperature 0 --max-tokens 8192
python tools/analyze_stability.py --runs <rep1> <rep2> <rep3> --template tools/scorecard_template.json \
    --static-dir <run_dir>/static --out stability.json
```

## 📝 v2.4.3 起：AI 生成免责声明

每份报告自动包含：
> 📝 本报告由 AI 辅助生成，**仅供参考**。涉及具体事实、数字、版本号、日期等信息，请以原始来源为准。

## 🤝 贡献

欢迎 Issue 和 PR！这是个人项目但希望保持开放讨论。

主要讨论方向：
- 报告质量的评估标准
- 新模式（如企业架构、开源项目评估）
- 双层卡机制的改进

## 📜 许可证

MIT — 详见 [LICENSE](LICENSE) 文件。

## 🙏 灵感来源

本 skill 在设计时参考了以下项目，**感谢老师的启发**。本 skill 与它们**没有代码层面的依赖关系**，是独立的完整 skill：

- **[quick-cognition（v1，原版）](https://github.com/)** — 单 SKILL.md 版本，本 skill 是其模块化重构（按事物类型分发到专属 mode）
- **[hv-analysis](https://github.com/)** — 多事物对比研究思路，启发了本 skill 内的"同类对比"维度
- **[khazix-writer](https://github.com/)** — 散文写作风格，启发了本 skill 抽象概念 essay 模式的设计思路（roadmap 中）

## 🆚 与这些 skill 的区别

| 维度 | 本 skill (quick-cognition-v2) | hv-analysis | khazix-writer |
|------|------------------------------|-------------|---------------|
| **核心目的** | 对**单个事物**建立深度认知地图 | 对**多个事物**做横向 + 纵向对比研究 | 用卡兹克风格写公众号长文 |
| **输入** | 1 个事物（具体技术/抽象概念等）| 1 个事物 + 多个同类/竞品 | 选题 + 素材 |
| **输出** | 结构化 HTML 认知报告（4 维 + 横纵交汇） | 横纵交汇 PDF 研究报告 | 公众号长文 |
| **风格** | 认知地图，结构化呈现 | 研究报告，叙事 + 对标 | 散文风格，"有见识的普通人在认真聊" |
| **适用场景** | 想深入了解一个技术/概念 | 想做竞品分析 / 深度研究 | 想写公众号文章 |
| **本 skill 不做的事** | A vs B 并列对比 / 公众号写作 | 单一事物深度认知 | 认知地图生成 |

> 💡 **如果你的需求是多事物对比** → 用 hv-analysis
> **如果你的需求是公众号长文** → 用 khazix-writer
> **如果你的需求是深度认识一个具体事物** → 用本 skill
