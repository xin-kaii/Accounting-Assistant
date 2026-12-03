"""示例数据生成器的测试（Owner: C）

tests/README.md 里写的要求：**CSV 列对、日期在最近 3 个月、可重复执行**。
这里再补两条最容易被改坏、坏了自己发现不了的：

1. 本月餐饮必须正好是预算的 115%（预算页演示靠它）
2. 日期必须是"相对基准日的偏移"，不能写死（写死了过几个月数据全过期）
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from scripts.generate_sample_data import (
    CSV_FIELDS,
    FOOD_BUDGET_YUAN,
    OVERSPEND_RATIO,
    generate,
)

ANCHOR = date(2026, 12, 2)


def test_列名和顺序固定():
    assert CSV_FIELDS == (
        "seed_key", "occurred_at", "amount", "direction", "category",
        "subcategory", "merchant", "note", "source",
    )
    # 生成器产出的每条记录都要包含这些列
    row = generate(anchor=ANCHOR, rows=20)[0]
    assert set(row) == set(CSV_FIELDS)


def test_条数准确():
    assert len(generate(anchor=ANCHOR, rows=20)) == 20
    assert len(generate(anchor=ANCHOR, rows=120)) == 120


def test_日期都在最近三个月且不晚于基准日():
    rows = generate(anchor=ANCHOR, rows=120)
    earliest = ANCHOR.replace(day=1)
    # 往前推两个月
    for _ in range(2):
        earliest = (earliest - timedelta(days=1)).replace(day=1)
    for row in rows:
        day = date.fromisoformat(row["occurred_at"][:10])
        assert earliest <= day <= ANCHOR, f"{day} 超出范围"


def test_可重复执行_同一天结果完全一致():
    a = generate(anchor=ANCHOR, rows=30)
    b = generate(anchor=ANCHOR, rows=30)
    assert a == b


def test_seed_key_唯一():
    rows = generate(anchor=ANCHOR, rows=120)
    keys = [r["seed_key"] for r in rows]
    assert len(keys) == len(set(keys))


def test_本月餐饮正好是预算的115个百分点():
    """预算页演示的核心：本月餐饮 = 800 × 115% = 920。"""
    rows = generate(anchor=ANCHOR, rows=120)
    month = ANCHOR.strftime("%Y-%m")
    food = sum(
        r["amount"] for r in rows
        if r["category"] == "餐饮" and r["occurred_at"][:7] == month
    )
    assert food == pytest.approx(FOOD_BUDGET_YUAN * OVERSPEND_RATIO, abs=0.01)


def test_收支都有_且以支出为主():
    rows = generate(anchor=ANCHOR, rows=120)
    expense = sum(r["direction"] == "expense" for r in rows)
    income = sum(r["direction"] == "income" for r in rows)
    assert expense > income > 0


def test_金额都是正数且两位小数以内():
    for row in generate(anchor=ANCHOR, rows=120):
        assert row["amount"] > 0
        assert round(row["amount"], 2) == row["amount"]
