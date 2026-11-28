# literature-kg-builder — 可复核的文献知识图谱构建 Skill

面向科研文献的知识图谱构建 Skill，交付**带来源、可回查**的节点/边/对齐/查询结果。
重点改善实体抽取准确、关系有据、跨篇对齐正确、可查询可回查。允许聚焦单一方向，
本实现选择**实体识别 + 关系抽取 + 实体对齐 + 来源绑定 + 图谱查询**的轻量工作流。

## 目录结构

```
SKILL.md                        # Skill 本体：工作流、输入输出契约、异常处理
README.md                       # 本文档
scripts/kg_pipeline.py          # 确定性脚本（仅标准库）
templates/graph_schema.json     # 默认 result.json / graph schema
references/entity_relation_types.md # 实体与关系类型定义
references/alignment_rules.md   # 篇内/跨篇对齐与冲突处置
references/query_templates.md   # ≥3 个查询模板
examples/minimal_example.md     # 最小调用示例（示意输出）
```

## 依赖与运行环境

- 脚本仅依赖 Python 3 标准库，无第三方包。
- 输入为 JATS/JSON 已解析正文（`corpus-manifest.json`、`material.json`、
  `primary-material.json`、`secondary-material.json`、`secondary-publisher.xml`），无需 PDF 工具。

## 输入

- `/input/case.json`、`/input/task.md`、上述五个材料文件。
- 位置定位用 **JATS `paragraph_id`**，本题无 PDF 页码。
- 根 DOI/标题/作者属于第一篇；两篇为独立论文，需分别用 `source_id` 区分。

## 输出（写入 /app/output/）

| 文件 | 内容 |
|-|-|
| `result.json` | 主结果（case_id + corpus + graph + alignment + queries + 状态/不确定性） |
| `graph.json` | 节点与边（每条带 source_id/paragraph_id/quote） |
| `alignment.json` | 合并组与冲突组 |
| `queries.json` | ≥3 个查询、结果与证据 |
| `graph_report.md` | 可读图谱报告 |
| `source_profile.json` | 输入读取统计 |

## 完整调用步骤（脚本子命令）

```bash
# 1. 读取并校验输入
python3 scripts/kg_pipeline.py read-input --dir /input

# 2. 模型抽取实体与关系 → 写成 /app/work/nodes.json、/app/work/edges.json
# 3. 模型做篇内/跨篇对齐 → 写成 /app/work/alignment.json
# 4. 结构校验
python3 scripts/kg_pipeline.py validate-graph --nodes /app/work/nodes.json --edges /app/work/edges.json

# 5. 结构化查询
python3 scripts/kg_pipeline.py query --nodes /app/work/nodes.json --edges /app/work/edges.json

# 6. 组装输出
python3 scripts/kg_pipeline.py assemble --case-id CASE_ID \
  --nodes /app/work/nodes.json --edges /app/work/edges.json \
  --alignment /app/work/alignment.json --queries /app/work/queries.json \
  --corpus /app/work/corpus.json --out /app/output
```

## 关键方法

1. **实体识别**：只抽取真实出现的科研对象，区分自述与转述（抽得准）。
2. **关系抽取**：只建有证据的边，共现/转述/推测不建 `direct` 边（连得对）。
3. **实体对齐**：有依据才合并，同名不同对象/不同论文样品与条件不合并（对得齐）。
4. **来源绑定**：每个节点/边带 source_id + paragraph_id + 原文短引（回得去）。
5. **图谱查询**：≥3 个真实查询，输出子图与证据（查得到）。

## 适用场景与限制

- 适用：多篇论文的实体关系抽取、跨篇对齐、证据绑定与图谱查询、增量更新。
- 限制：不推断图像/附件/底层数据中的数值；公式上下标被线性化时以 `secondary-publisher.xml` 核对；
  抽取与对齐质量上限受所加载模型能力约束。

## 失败处理与自查

- 输入文件缺失 → `read-input` 明确报告，`status: partial`。
- 关系证据不足 → 不建边，入 `uncertainty`。
- 同名无法判断 → 不强行合并，入 `conflicts`。
- 任何脚本报错 → 打印真实错误；可退化为手工步骤并记入 `change_log`，否则如实标 `failed`。
