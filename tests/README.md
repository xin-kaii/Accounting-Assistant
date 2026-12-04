# 测试目录（谁写哪块）

**规则：文件名前缀写模块名，谁的模块谁写，不要改别人的测试文件。**

| 文件 | 谁写 | 测什么 |
|---|---|---|
| `test_ledger.py` | **A** | `add_transaction` 字段校验、查询时间区间、改删、修正记录落库 |
| `test_stats.py` | **A** | 分类聚合、月度趋势、两个月对比、空数据不崩 |
| `test_budget.py` | **A** | 超支边界：99% / **刚好 100%**（算黄灯）/ 100.01% |
| `test_api.py` | **A** | 12 个 REST 端点：参数转发、错误码、预算 0 元的 inf → null |
| `test_parser.py` | **B** | `parse_record` 字段清洗、真模型路径拼接、降级路径、修正记录 few-shot |
| `test_query_parser.py` | **B** | 「上个月 / 这个月 / 今年 / 最近 30 天」解析、四种指标、越界拒答 |
| `test_mock_parse.py` | **B** | 离线规则：金额抽取、优惠/小费、收入方向、日期解析 |
| `test_page_chat.py` | **B** | 对话页：回复内容、没听懂给提示、库没初始化给中文指引、异常不崩 |
| `test_page_record.py` | **C** | 记账页：确认卡片字段、缺字段强制核对、入库只传契约字段 |
| `test_bills.py` | **C** | 账单页：时间范围、按天分组、合计口径、来源筛选、表格转义 |
| `test_receipt.py` | **C** | 小票识别：字段校验、低置信度判定、非账单图片报错 |
| `test_sample_data.py` | **C** | 示例数据：列顺序、条数、日期在最近 3 个月、可重复生成、seed_key 唯一 |
| `test_corrections.py` | **C** | 修正记录：只记变了的字段、浮点等价、没变化不写库 |

## 三条原则

1. **不测网络、不花钱**：调模型的测试全部走 `mock_llm`，或者用 `monkeypatch` 换掉 `client.chat_json`。
2. **不碰演示数据**：`conftest.py` 的 `db` fixture 每次用 `tempfile.mkdtemp()` 建一个新库，测试结束删掉，`data/app.db` 不会被写。
3. **每个测试独立可跑**：单独跑某一个用例也能过，不依赖执行顺序。

## 怎么跑

```bash
pytest -v                      # 全部（291 个用例）
pytest tests/test_budget.py    # 只跑预算
pytest -k "100"                # 只跑名字里带 100 的
```

## 为什么没有 UI 冒烟测试

原计划里有一个 `test_ui_smoke.py`（D 负责，只验证 5 个页面能 import），最后没写。
替代方案是 `scripts/check_e2e.py`：用 Streamlit 的 `AppTest` 无头跑一遍主链路
（输入 → 解析 → 确认 → 入库 → 账单可见，13 项检查），比纯 import 更能说明问题。

```bash
python scripts/check_e2e.py
```
