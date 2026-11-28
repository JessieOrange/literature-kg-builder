---
name: literature-kg-builder
description: >-
  面向科研文献的可复核知识图谱构建 Skill。从一篇或多篇论文文本（JATS/JSON 已解析正文）中
  抽取实体与关系、绑定原文证据、做跨篇实体对齐，并输出可查询、可回查的知识图谱。
  重点解决图谱构建的四个高频问题：抽得准（实体真实出现在论文中，不靠常识补全）、
  连得对（关系类型/方向/适用条件与原文一致，不把共现或转述当直接证据）、
  对得齐（别名/缩写/同名冲突正确处理，不重复节点也不错误合并）、
  查得到回得去（每个节点与边能回到论文的 source_id、paragraph_id 与原文短引）。
  触发场景：构建文献知识图谱、实体关系抽取、实体对齐/别名归一、来源绑定、图谱查询、
  文献增量更新；或在 /input/ 出现 case.json、corpus-manifest.json、material.json 时启用。
---

# literature-kg-builder — 可复核的文献知识图谱构建

从科研论文文本抽取实体与关系、绑定证据、对齐实体并支持查询，交付**带来源、可回查**的知识图谱。
本 Skill 定位为**实体识别 + 关系抽取 + 实体对齐 + 来源绑定 + 图谱查询**的轻量工作流，
允许聚焦一个明确方向，但要求每个节点、每条边、每次合并都有原文依据。

## 核心原则（贯穿全程）

1. **先读输入，再抽取**：实体必须真实出现在论文文本中，不依据文件名/领域标签臆测，不靠常识补全。
2. **关系要有证据**：关系类型、方向、适用条件与原文一致；共现、综述转述、推测不算直接证据。
3. **对齐不强行**：别名/缩写/大小写能合并才合并并给依据；同名不同对象、不同论文的样品/模型/数据集/条件不合并；
   不把不同论文的条件、样本与数值结果合成一个结论。
4. **位置用 JATS 段落 ID**：每个实质节点/边带独立论文 `source_id`、`paragraph_id` 与原文短引；本题无 PDF 页码，
   不得把自建"页面 1"称为原 PDF 页。
5. **不推断、不装懂**：不推断图像像素/补充附件/底层数据中的数值；未报告与源内冲突显式保留。

## 输入约定

- `/input/case.json`：案例定义（含 `case_id`；字段名可能不同，先打印键后自适应）。
- `/input/task.md`：任务说明。
- `corpus-manifest.json`：列出各论文的 DOI、作者、来源哈希与许可证，用于确定每篇的 `source_id`。
- `material.json`：两篇正文段落的汇总索引；`primary-material.json`（第一篇）、`secondary-material.json`（第二篇）为正文。
- `secondary-publisher.xml`：正文行内公式/上下标被线性化后，留供核对的原始 XML。
- 根 DOI/title/authors 属于**第一篇**，不得套用到第二篇；两篇是独立论文，同篇多种文件格式不算跨篇证据。
- 若环境存在 `environment/resources.yaml` 与 `execution-contract`/`interface-example`，先读它们；
  其中的 `output_contract` 优先于本 Skill 的默认 schema（见 `templates/graph_schema.json`）。
- 工作目录 `/app/work`，最终结果与可编辑产物写入 `/app/output`。

## 工作流

### Phase 0 — 读题与输入识别（1–2 次模型调用）

1. 读 `/input/case.json` 与 `/input/task.md`，确定 `case_id`、任务范围与输出要求。
2. 读 `corpus-manifest.json`，为每篇论文确定 `source_id`（如 `primary` / `secondary`），记录 DOI、标题、作者、许可证。
3. 读 `material.json`、`primary-material.json`、`secondary-material.json`，确认段落结构；公式/上下标线性化时以 `secondary-publisher.xml` 核对。
4. 用 `scripts/kg_pipeline.py read-input` 做机械校验，打印各文件是否存在、段落数、字段结构。

### Phase 1 — 实体识别（抽得准）

从两篇论文正文抽取实体，类型限定：`researcher / material / method / task / metric / conclusion`（可据任务扩展）。
每条实体：

```json
{"node_id":"n001","name":"原文表述","canonical_name":"规范名","type":"material",
 "source_id":"primary","paragraph_id":"<JATS段ID>","quote":"原文短引","evidence_strength":"direct|reported|inferred"}
```

规则：实体必须真实出现；区分作者自述与他人转述（在 `quote` 或备注中说明）；不加模型凭空补的概念。

### Phase 2 — 关系抽取（连得对）

抽取有证据的关系，类型限定：`uses / compares / outperforms / supports / contradicts / applies_to / reports / evaluates`（可扩展）。
每条关系：

```json
{"edge_id":"e001","source_node":"n001","target_node":"n002","relation":"uses",
 "direction":"n001 -> n002","conditions":"适用条件或限定（可空）",
 "source_id":"primary","paragraph_id":"<JATS段ID>","quote":"原文短引","evidence_strength":"direct"}
```

规则：只保留直接证据；共现、综述转述、推测不建边；关系方向与限定条件不丢不改。

### Phase 3 — 实体对齐（对得齐）

1. **篇内**：合并同篇中的别名、缩写、大小写、全称/简称，记录合并依据。
2. **跨篇**：候选同一概念只有在有明确依据时合并，记录依据与原文证据；否则保持独立节点。
3. **不得合并**：同名不同对象、不同论文的物理样品/模型实例/数据集/实验条件；记录为冲突条目。
4. 输出对齐清单与冲突清单，见 `references/alignment_rules.md`。

### Phase 4 — 图谱构建

1. 为所有节点/边分配稳定 ID（`n001…`、`e001…`），保证唯一。
2. 每个节点/边都带 `source_id`、`paragraph_id`、`quote`；证据强度如实标注。
3. 用 `scripts/kg_pipeline.py validate-graph` 做结构校验（字段齐备、ID 唯一、边指向存在的节点）。

### Phase 5 — 图谱查询（≥3 个真实查询）

至少执行 3 个真实查询并输出结果与证据，模板见 `references/query_templates.md`，例如：

1. "两篇论文分别研究了哪些材料/样品？"（返回 material 节点 + 证据）
2. "哪些方法被使用/比较？作用对象与方向是什么？"（返回 method 节点 + uses/compares 边）
3. "跨篇对齐后指向同一概念的实体有哪些？合并依据是什么？"（返回对齐组 + 依据）
4. "报告了哪些指标与数值？"（返回 metric 节点 + 原文短引）

结构性查询用脚本执行，语义查询由模型在图谱上执行；每个查询给 `query / result_nodes / result_edges / evidence`。

### Phase 6 — 输出（脚本组装，可编辑产物落盘）

写入 `/app/output/`：

1. `result.json` — 主结果（结构见 `templates/graph_schema.json`），必含 `case_id` 与执行契约要求的字段。
2. `graph.json` — 节点与边（每条带 source_id/paragraph_id/quote）。
3. `alignment.json` — 对齐与冲突清单。
4. `queries.json` — 查询与结果、证据。
5. `graph_report.md` — 可读图谱报告（节点/边/查询/不确定项）。
6. `source_profile.json` — 输入读取统计（文件、段落数、来源哈希与许可证）。

`status` 诚实标注：`success / partial / failed`；未报告、无法判断、源内冲突分别单列，不得混入主结果。

## 输出契约（默认；执行契约优先）

见 `templates/graph_schema.json`。核心字段：

- `case_id`（必填）、`status`、`task_type`、`corpus`（各论文 source_id/DOI/标题/作者/许可证）。
- `graph`（`nodes` + `edges`，每条带 provenance）、`alignment`（合并组 + 冲突组）、`queries`。
- `uncertainty`、`change_log`。

## 异常处理（遇到就处理，不要装成功）

| 情形 | 处置 |
|-|-|
| 输入文件缺失 | `read-input` 明确报告缺哪个文件，`status: partial` 并说明可完成部分 |
| 公式/上下标线性化 | 以 `secondary-publisher.xml` 核对，无法还原处标 `flagged` |
| 实体同名/别名无法判断 | 不强行合并，记为冲突/待确认，给依据 |
| 关系证据不足（共现/转述/推测） | 不建边，列入 `uncertainty` |
| 查询无结果 | 如实报告"无匹配"，不编造节点 |
| 数值在图像/附件中 | 不推断，标 `unreported` |
| 任何脚本报错 | 打印真实错误；可退化为手工步骤并在 `change_log` 记录，否则如实标 `failed` |

## 资源清单（相对本 Skill 根目录）

- `scripts/kg_pipeline.py`：read-input / validate-graph / query / assemble（仅标准库）。
- `templates/graph_schema.json`：默认 result.json 与 graph 的 schema。
- `references/entity_relation_types.md`：实体与关系类型定义。
- `references/alignment_rules.md`：篇内/跨篇对齐与冲突处置规则。
- `references/query_templates.md`：≥3 个查询模板与结果结构。
- `examples/minimal_example.md`：最小调用示例（示意输出，非正式案例答案）。

脚本用法见 `README.md`；仅依赖 Python 标准库，`python3` 即可运行。
