# Quick Cognition v2

对**单个**具体事物建立有事实溯源的深度认知地图。

输入一个技术 / 概念 / 方法 / 协议 / 框架 / 算法，输出一份自包含的 HTML 报告：**7 维结构**（核心比喻 + 历史 / 结构 / 功能 / 本质 + 横纵交汇 + 回到本质）。正文里的每条事实挂来源编号，文末给出可逐条核对的来源台账。

> **当前状态**
> - `concept`（概念 / 技术）模式已完整可用，并通过真实 LLM 评分验证（5 个样本 × 3 次重复 = 15 次评分）。
> - `entity`（实体 / 组织）、`event`（事件 / 现象）、`abstract`（抽象概念）三个模式目前仍是**结构草案**：已定义专属骨架和领域适配重点，但尚未接入双层卡、来源台账闭合与独立静态质检。

---

## 适用场景

| 适用 | 不适用 |
|------|--------|
| 想系统搞懂一个具体技术（RAG、Transformer、TCP、Kubernetes、Redis） | 单纯查名词（"X 是什么"）——直接问即可 |
| 想理解一个可结构化的机制性对象（贝叶斯定理、梯度下降、电磁感应、商业模式、GDPR）——目前只有 software / 互联网领域经过真实验证 | A vs B 的并列竞品对比——本 skill 只支持单主体深度认知 |
| 想写文章前做系统素材准备 | 公众号体裁的散文写作 |
| 想验证一份认知报告的**事实可靠性**，而不只是看它顺不顺 | 长篇研究报告（1 万字以上的多主体调研） |

---

## 安装

本仓库是**目录式 skill**（`SKILL.md` + `modes/` + `templates/` + `tools/`），不是 Claude Code plugin 仓库（没有 `.claude-plugin/plugin.json`）。安装方式是把 skill 目录放进 Claude Code 的 skills 目录。

```bash
git clone https://github.com/Foggy-liu/quickCG.git
mkdir -p ~/.claude/skills/quick-cognition-v2
cp -r quickCG/SKILL.md quickCG/modes quickCG/templates quickCG/tools ~/.claude/skills/quick-cognition-v2/
```

Windows（PowerShell）：

```powershell
git clone https://github.com/Foggy-liu/quickCG.git
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills\quick-cognition-v2"
Copy-Item -Recurse quickCG\SKILL.md,quickCG\modes,quickCG\templates,quickCG\tools "$env:USERPROFILE\.claude\skills\quick-cognition-v2\"
```

`tools/` 下的脚本全部只用 Python 标准库（`html.parser` / `urllib` / `http.client` / `json` / `re`），零第三方依赖，装完直接能跑。只有 LLM 评分链额外需要三个环境变量，见下文「LLM 评分闭环」。

---

## 快速开始

对 Claude 说：

- 「帮我认知一下 XX」
- 「了解一下 XX」
- 「深度研究 XX」

Claude 会执行：

1. **路由**——按事物类型分发到 `modes/concept.md` / `entity.md` / `event.md` / `abstract.md`
2. **联网取证**——至少 5 次搜索，先建来源台账再写正文
3. **填双层预收集卡**——A 段是带 `[N]` 的事实地基，B 段是基于 A 段的推断
4. **生成 HTML**——按目标 mode 的强制结构产出，套用 `templates/report.html`
5. **静态质检**——跑 `tools/quality_check.py` 的 12 项检查，FAIL 就回去改
6. **交付**——用浏览器直接打开

```bash
# 在 skill 根目录（含 tools/ 的那一层）执行
python tools/quality_check.py reports/rag-v3.html --mode concept --search-count 6
```

退出码：`0` = PASS 可交付，`1` = FAIL（按 JSON 里 `results` 逐项修），`2` = 工具异常。**软检查通过但硬工具 FAIL 仍然不可交付。**

---

## 输出：报告长什么样

### 报告结构（concept 模式）

TL;DR 之外是 7 个维度：核心比喻 + 历史 / 结构 / 功能 / 本质 + 横纵交汇 + 回到本质。

| 板块 | 必启 | 参考区间 | 必填元素 |
|------|------|---------|---------|
| TL;DR | 是 | 30-50 字 | 一句话总结 |
| 核心比喻 | 自适应 | 0 / 50-80 / 300-500 字 | 分级必填元素、自评不外露 |
| 历史维度 | 可豁免 | 800-1500 字 | 可点击时间轴（5-7 节点）+ 100-200 字综合总结 |
| 结构维度 | 可豁免 | 1200-1800 字 | ASCII 架构图 + 组件清单 + 组织逻辑 |
| 功能维度 | 可豁免 | 1200-1800 字 | 3 张场景卡 + 能力边界 + 有效原因 |
| 本质维度 | 是 | 800-1500 字 | 1 句定义 + 边界表 + 核心原理 |
| 横纵交汇洞察 | 是 | 600-1000 字 | 4 个引导问题 + 3 个新判断 + 1 个反直觉判断 |
| 回到本质 | 是 | 300-700 字 | 收束回定义 |

### 报告尾部顺序（硬性）

```
内容 → AI 生成免责声明 → 信息来源台账 → 质检报告 → 导出按钮
```

### 来源台账格式（取自实际报告 `reports/rag-v3.html`）

每条来源强制包含四要素：**编号 + URL + 访问时间 + 关键事实**。

```html
<ul class="sources-list">
  <li>
    <strong>[1]</strong> Lewis, P., et al. (2020). "Retrieval-Augmented Generation for
    Knowledge-Intensive NLP Tasks". arXiv:2005.11401。<br>
    <a href="https://arxiv.org/abs/2005.11401" target="_blank">https://arxiv.org/abs/2005.11401</a><br>
    访问时间：2026-07-15 · 关键事实：RAG 原始论文的端到端架构（BART + DPR + 维基百科向量索引）、
    RAG-Sequence/RAG-Token 两种变体定义、Natural Questions 基准成绩
  </li>
</ul>
```

正文里的 `[N]` 与台账编号必须**双向闭合**——正文引用了台账没有的编号，或者台账有编号正文从未引用，都会被质检拦下。

生成的报告落在 `reports/` 目录，该目录在 `.gitignore` 内（产物不入库）；仓库里能直接看的是模板 `templates/report.html`。

---

## 核心机制

### 双层预收集卡

写报告前先填两张卡，防止 AI "凭印象写"：

```markdown
### A. 事实地基（必须可追溯，标 [N]）
| # | 类型 | 拟用事实 | 来源 [N] | 可信度 |
|---|------|---------|---------|--------|
| 1 | 数字 | 28.4 BLEU | [1] | [✓ 可靠] |
| 2 | 日期 | 2017-06-12 论文提交 | [1] | [✓ 可靠] |

### B. 推断上层（基于 A 段，正文标 [△ 推断]）
| # | 拟写推断 | 引用的事实 |
|---|---------|-----------|
| 1 | "Transformer 是范式重构而非更好的模型" | 引用 A-#1 + A-#2 |
```

- A 段事实必须有 `[N]`；不确定就标 `[? 未知]`
- B 段推断必须引用 A 段事实，不能含具体数字 / 日期 / 人名
- B 段占总字数 ≤ 50%
- 正文里 `[△ 推断]` 标签后**不能**再出现 `A-#X / B-#X` 这类预收集卡内部编号——A/B 分段是写作脚手架，读者看不到
- 正文可信度标签只有三种：`[✓ 可靠][N]`、`[△ 推断]`、`[? 未知]`，可靠与推断不能混用

### 领域适配（domain）

进入 concept 模式后先选领域，决定每个维度"问什么"：
`computing` / `mathematics` / `science` / `medical` / `business` / `law` / `general`。

每个领域有各自的维度提问重点（例如 medical 侧重生理过程 / 干预环节 / 机制与证据边界，law 侧重条款 / 主体 / 程序 / 权利义务 / 规范适用范围）。

**已验证领域只有 computing**（软件 / 互联网）。其余 6 个领域是适配规划，还没有对应的真实验证报告。

---

## 质量保障

静态质检只回答"机械规则过没过"，不回答"内容好不好"。这套评测用真实 LLM 评审补上后半段。

| 轨道 | 工具 | 回答的问题 | 可复现性 |
|------|------|-----------|---------|
| 静态 | `tools/quality_check.py` | 来源台账闭合吗？引用编号对得上吗？AI 味词超标吗？ | 完全确定性 |
| 主观 | `tools/run_llm_score.py` | 比喻贴切吗？结构讲清了吗？事实经得起抽查吗？ | 有 ±5 分抖动 |

### 静态质检：12 项确定性检查

| 编号 | 检查项 | 类型 |
|------|--------|------|
| C1 | 联网搜索次数 ≥ 5 | 调用参数 |
| C2 | 正文内 ≥ 1 个 `[? 未知]` 标签 | DOM 扫描 |
| C3 | AI 味词命中数 ≤ 3 | 词表扫描 |
| C4 | 来源台账 ≥ 3 个 HTTP/HTTPS URL | DOM 扫描 |
| C5 | 存在质检报告节点 | DOM 扫描 |
| C6 | 正文 `[N]` 引用与来源台账双向闭合 | DOM 扫描 |
| C7 | 每条来源必须有 编号 + URL + 访问时间 + 关键事实 | DOM 扫描 |
| C8 | 尾部顺序：内容 → 免责声明 → 来源 → 质检 → 导出 | DOM 顺序 |
| C9 | 核心结构（TL;DR / 维度 / 架构图 / 场景卡 / 导出函数） | DOM 扫描 |
| C10 | 内部自检短语不泄漏到正文 | 短语表 |
| C11 | 可靠标签带来源编号、可靠与推断不混用 | DOM 扫描 |
| C12 | 质检自报数值不作为扫描依据 | 工具契约 |

**明确不做**：不判断 URL 内容是否真的支持某句话，不判断事实是否真实，不判断比喻是否深刻——这些交给 LLM 评审或人工。

### LLM 评分闭环

10 个维度加权（满分 100）：

| 维度 | 含义 | 权重 |
|------|------|-----|
| D1 | 结构完整性 | 12 |
| D2 | 核心比喻 | 8 |
| D3 | 历史与演化 | 7 |
| D4 | 结构与机制 | 12 |
| D5 | 功能与场景 | 7 |
| D6 | 本质与边界 | 12 |
| D7 | 横纵交汇洞察 | 8 |
| D8 | 事实可靠性 | 20 |
| D9 | 推断合规性 | 7 |
| D10 | 新手可读性与视觉质量 | 7 |

硬门槛（`tools/scorecard_template.json` 的 `global_rules`）：

- **一票否决，任一触发即 `FAIL`**：静态质检 verdict 不是 `PASS`、D8（事实可靠性）< 3、任一维度 < 3、总分 < 70
- `PASS`：总分 ≥ 80 且无 `major_errors`
- `REVIEW`：总分 ≥ 70 但 < 80，**或者**总分 ≥ 80 但评审填了 `major_errors`

注意 D8 和"最低维度"是**两个独立门槛**：D8 ≤ 2 会同时把这两个都拖下来，所以单降 `fact_minimum` 没有任何效果（见下文实测结论）。

评分 prompt 会带上**来源台账原文摘录**（`tools/fetch_sources.py` 抓取）——不给原文，评审只能把无法回忆的事实一律标 `unverifiable`，D8 会被系统性压低。

复现命令（都在 skill 根目录执行）：

```bash
# 1. 抓来源原文
python tools/fetch_sources.py --report reports/rag-v3.html --out run/source_evidence/rag-v3.json

# 2. 生成评分 prompt（静态结果为 ERROR 时会直接拒绝生成）
python tools/prepare_llm_score.py --report reports/rag-v3.html \
    --static-result run/static/rag-v3.json \
    --template tools/scorecard_template.json \
    --source-evidence run/source_evidence/rag-v3.json \
    --out run/llm_tasks/rag-v3.json --prompt-out run/llm_prompts/rag-v3.md

# 3. 调用 Anthropic 兼容端点评分
#    --batch 指向含 llm_prompts/ 的那一层目录
python tools/run_llm_score.py --batch run --out-dir run/llm_scores_rep1 \
    --temperature 0 --max-tokens 8192

# 4. 汇总 + 重复评分稳定性分析
python tools/aggregate_scores.py --scores-dir run/llm_scores_rep1 \
    --template tools/scorecard_template.json --static-dir run/static --out run/summary.json
python tools/analyze_stability.py --runs run/llm_scores_rep1 run/llm_scores_rep2 run/llm_scores_rep3 \
    --template tools/scorecard_template.json --static-dir run/static --out run/stability.json
```

评分需要环境变量 `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN` / `ANTHROPIC_MODEL`。

### 评测集配置

`benchmarks/concept/` 里放的是**配置**，不是数据：

| 文件 | 作用 |
|------|------|
| `manifest.json` | 本仓库自测用的评测集定义：5 个样本、domain、报告路径、搜索次数 |
| `manifest.example.json` | 单样本写法模板，复制它改成自己的报告路径 |
| `baseline.example.json` | 基线门槛：总分下限 80、最低维度 3、D8 下限 3、最大允许掉分 10 |

**注意**：`manifest.json` 里的 `report_path` 指向 `reports/`，而 `reports/` 是 gitignore 的（生成产物不入库）。所以新 clone 的仓库里**没有这些报告**，直接跑批量质检会得到 5/5 ERROR（`report file not found`）。要跑得先按上面的流程生成对应报告。

上手用模板：

```bash
cp benchmarks/concept/manifest.example.json benchmarks/concept/my-manifest.json
# 改 my-manifest.json 里的 report_path，指向你自己生成的报告
python tools/batch_quality_check.py --manifest benchmarks/concept/my-manifest.json --out-dir run/static_batch
```

`batch_quality_check.py` 输出**一份**汇总的 `batch_report.json`；而 `aggregate_scores.py --static-dir` 需要的是**每个样本一份**的静态质检结果（`run/static/<样本 id>.json`），用 `quality_check.py` 逐个报告跑出来。

### 实测结果

评测集：5 个 computing 样本（RAG、Transformer、TCP、Redis、Kubernetes），每个重复评 3 次，共 15 次真实 LLM 评分。

**稳定性**（同 prompt、同模型、`temperature=0`）：

| 指标 | 结果 |
|------|------|
| verdict 一致率 | 5/5（15 次评分无一例翻转） |
| D8 事实可靠性 | 完全稳定（3 次全部同分，抖动 0） |
| 总分落在 ±5 分内 | 4/5（最大抖动 6.4 分） |
| 单维度最大抖动 | 1 分（集中在 D2/D3/D5/D9 等主观维度；D1/D7/D8 抖动为 0） |

**修复前后对比**（补上来源原文 + 修掉 prompt 污染之后）：

| 样本 | 修复前 | 修复后 | D8 |
|------|-------|-------|-----|
| rag-v3 | 96.0 PASS | 89.2 REVIEW | 4 → 3 |
| transformer-v1 | 84.4 REVIEW | 94.6 PASS | 3 → 4 |
| tcp-v1 | 76.6 FAIL | 85.4 REVIEW | 2 → 3 |
| redis-v1 | 68.2 FAIL | 84.0 REVIEW | 2 → 3 |
| kubernetes-v1 | 66.8 FAIL | 85.4 REVIEW | 2 → 3 |
| 整体 verdict | FAIL | REVIEW | |

两个结论：

1. **D8 偏低是"证据缺失"，不是"门槛过严"。** 把 `fact_minimum` 从 3 降到 2 对 verdict 零影响——D8 ≤ 2 会同时拖垮 `minimum_dimension`，两个门槛一起挂。修证据比调门槛有效。
2. **rag-v3 反而降了 6.8 分**——拿到 arXiv 原文后评审发现了报告里的过度声明。这是评测变严的证据，不是评分变差的证据。

**评分模型兼容性（实测）**：评分任务要求模型能完整输出 JSON。

| 模型 | stop_reason | thinking token | 正文 | 可用 |
|------|-------------|---------------|------|------|
| MiniMax-M3 | end_turn | 0 | 完整 JSON | 可用 |
| MiniMax-M2.5 | max_tokens | 2745 | 被截断 | 需更大 max_tokens |
| MiniMax-M2.7 | max_tokens | 4095 | 空 | 不可用 |
| MiniMax-M3.1-Flash | max_tokens | 4095 | 空 | 不可用 |

M3.1-Flash 与 M2.7 把整个 token 预算耗在 adaptive thinking 上、不产出正文（`thinking.type=disabled` 被 provider 拒绝）。**换评审模型必须先做任务分解**（按维度拆多次调用）。

---

## 项目结构

```
quickCG/
├── SKILL.md                    # 入口：路由器 + 交付流程
├── DEVELOPER.md                # 设计原则、修订历史、已知不同步问题
├── LICENSE                     # MIT
├── README.md
├── modes/
│   ├── concept.md              # 概念/技术模式（默认，已验证）
│   ├── entity.md               # 实体/组织模式（结构草案）
│   ├── event.md                # 事件/现象模式（结构草案）
│   └── abstract.md             # 抽象概念模式（roadmap 占位）
├── templates/
│   └── report.html             # 共享 HTML 模板（含交互式时间轴样式）
├── tools/                      # 零第三方依赖，Python 标准库
│   ├── quality_check.py        # 12 项静态质检（C1-C12）
│   ├── batch_quality_check.py  # manifest 驱动的批量静态质检
│   ├── fetch_sources.py        # 抓来源原文（重定向 / RFC .txt / PDF 文本层）
│   ├── prepare_llm_score.py    # 生成评分 prompt（静态 ERROR 时拒绝生成）
│   ├── run_llm_score.py        # 调用 Anthropic 兼容端点评分
│   ├── aggregate_scores.py     # 校验 + 加权 + 硬门槛
│   ├── attach_scoring_meta.py  # 汇总 provider/model/延迟到 summary
│   ├── analyze_stability.py    # 重复评分稳定性分析
│   ├── threshold_sensitivity.py# 门槛变更的 verdict 影响分析
│   ├── probe_models.py         # provider 模型可用性探针
│   └── scorecard_template.json # 评分卡 schema（维度 / 权重 / 门槛）
├── benchmarks/
│   ├── concept/                # 评测集配置：manifest + 示例模板
│   └── runs/                   # 运行结果（gitignore）
├── reports/                    # 生成的报告（gitignore）
└── task/                       # 本地任务笔记（gitignore）
```

测试：

```bash
python -m unittest discover -s tools -p "test_*.py"    # 33 tests
```

---

## 灵感来源

本 skill 的横纵分析法设计思路参考了 [hv-analysis（横纵分析法）](https://github.com/KKKKhazix/khazix-skills)——"纵向追时间深度，横向追同期广度，最终交汇出判断"。感谢作者的公开分享。

两个 skill **没有代码层面的依赖关系**，只是设计思路上的参考。

### 与 hv-analysis 的区别

| 维度 | quick-cognition-v2 | hv-analysis |
|------|-------------------|-------------|
| 研究对象 | **单个**事物，明确不支持 A vs B 并列对比 | 单个对象 + 同期竞品（横向竞品矩阵是必做部分） |
| "横向"的含义 | 横纵交汇 = 历史 × 结构 / 功能 / 本质 的交叉推导 | 横向 = 当期主要竞品逐一对比 |
| 报告篇幅 | 参考区间 6,500-8,500 字 | 10,000-30,000 字 |
| 默认交付 | 单文件 HTML，自包含，浏览器直接打开 | PDF + Markdown 源稿，PDF 走 weasyprint + markdown 工具链 |
| 报告结构 | 4 套模式按事物类型路由（concept / entity / event / abstract） | 固定的横纵三段式 |
| 事实溯源粒度 | 来源台账强制「编号 + URL + 访问时间 + 关键事实」，正文 `[N]` 与台账双向闭合 | 编号引用 + 一手 / 二手 / 当事方分类 |
| 推断处理 | 事实标 `[N]`、推断标 `[△ 推断]` 分层，推断层 ≤ 50% 字数 | 公开描述中未见独立的推断标注分层机制 |
| 质量校验 | 12 项确定性静态质检 + LLM 评分闭环 + 稳定性 / 门槛敏感性分析 | SKILL.md 规则 + `references/schema.json` + PDF 生成脚本 |
| 运行依赖 | Python 标准库，零第三方依赖 | PDF 打包需要 weasyprint + markdown |

### 选型建议

- 要**竞品 / 多主体横向对比**，或者要一份 1 万字以上的深度调研报告 → 用 hv-analysis。
- 要**单个对象**的认知地图，篇幅中等偏短，希望直接拿到一份能交互浏览的 HTML，并且要能验证报告里的事实是否站得住 → 用本 skill。

---

## 许可证

MIT，详见 [LICENSE](LICENSE) 文件。Copyright (c) 2026 Foggy-liu。

---

## 贡献

欢迎 Issue 和 PR，尤其欢迎讨论：

- 报告质量的评估标准怎么定才不流于自说自话
- 新模式（企业架构、开源项目评估）的结构设计
- 双层预收集卡机制的改进
- 评测集扩充（当前只有 5 个 computing 样本，数学 / 科学 / 医学 / 商业 / 法律 domain 还没有对应样本）
