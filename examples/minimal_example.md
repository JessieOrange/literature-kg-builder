# 最小调用示例（示意，非正式案例答案）

> 说明：以下输入输出为**示意**，用于说明接口与完整流程，不冒充任何正式测试案例结果。

## 输入（示意）

- `corpus-manifest.json`：`[{"source_id":"primary","doi":"10.0000/aaa","title":"Paper A","license":"CC-BY"},{"source_id":"secondary","doi":"10.0000/bbb","title":"Paper B","license":"CC-BY"}]`
- `primary-material.json`、`secondary-material.json`：JATS 正文段落。
- `/input/case.json`：`{"case_id":"demo-kg-001"}`

## 调用方式

```bash
python3 scripts/kg_pipeline.py read-input --dir /input
# 模型抽取实体/关系/对齐，写入 nodes.json / edges.json / alignment.json
python3 scripts/kg_pipeline.py validate-graph --nodes nodes.json --edges edges.json
python3 scripts/kg_pipeline.py query --nodes nodes.json --edges edges.json
python3 scripts/kg_pipeline.py assemble --case-id demo-kg-001 \
  --nodes nodes.json --edges edges.json --alignment alignment.json \
  --queries queries.json --corpus corpus.json --out /app/output
```

## 示意输出（节选）

`/app/output/graph.json`：

```json
{
  "nodes": [
    {"node_id":"n001","name":"LiFePO4","canonical_name":"LiFePO4","type":"material",
     "source_id":"primary","paragraph_id":"p1-3","quote":"LiFePO4 was used as the cathode",
     "evidence_strength":"direct"},
    {"node_id":"n002","name":"lithium iron phosphate","canonical_name":"LiFePO4","type":"material",
     "source_id":"secondary","paragraph_id":"p2-5","quote":"lithium iron phosphate (LiFePO4)",
     "evidence_strength":"direct"}
  ],
  "edges": [
    {"edge_id":"e001","source_node":"n001","target_node":"n003","relation":"uses",
     "direction":"n001 -> n003","source_id":"primary","paragraph_id":"p1-3",
     "quote":"LiFePO4 was used as the cathode","evidence_strength":"direct"}
  ]
}
```

`/app/output/alignment.json`（示意）：

```json
{
  "merged": [{"merged_into":"n001","merged_node_ids":["n001","n002"],
              "basis":"全称/缩写同指 LiFePO4","justification":"两篇均写作 LiFePO4（原文短引见证据）"}],
  "conflicts": []
}
```

`/app/output/queries.json`（示意，节选）：

```json
[{"query":"两篇论文分别研究了哪些材料？","result_nodes":["n001"],
  "evidence":[{"source_id":"primary","paragraph_id":"p1-3","quote":"LiFePO4 was used as the cathode"}]}]
```
