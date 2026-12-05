"""修正记录（越记越准）的测试 —— Owner: C"""

from __future__ import annotations

from app.services.corrections import count, diff_fields, recent, record


def test_没改动就不记():
    draft = {"amount": 25.0, "category": "餐饮", "merchant": None,
             "occurred_at": "2026-12-03 12:00:00", "direction": "expense"}
    assert diff_fields(draft, dict(draft)) == {}


def test_浮点等价不算改动():
    """25 和 25.0 是同一个数，不能因为类型不同就记一条修正。"""
    assert diff_fields({"amount": 25}, {"amount": 25.0}) == {}


def test_只记录真的变了的字段():
    draft = {"amount": 25.0, "category": "餐饮", "merchant": None,
             "occurred_at": "2026-12-03 12:00:00", "direction": "expense"}
    final = dict(draft, amount=30.0, merchant="沙县小吃")
    changed = diff_fields(draft, final)
    assert set(changed) == {"amount", "merchant"}
    assert changed["amount"] == (25.0, 30.0)


def test_record_写入数据库(db):
    draft = {"amount": 25.0, "category": "餐饮", "merchant": None,
             "occurred_at": "2026-12-03 12:00:00", "direction": "expense"}
    final = dict(draft, category="其他")

    assert record("午饭 25", draft, final) is not None
    assert count() == 1

    row = recent()[0]
    assert row["raw_input"] == "午饭 25"
    # recent() 复用 ledger.list_corrections()，wrong / correct 已经是 dict，不是 JSON 字符串
    assert row["wrong"] == {"category": "餐饮"}
    assert row["correct"] == {"category": "其他"}


def test_record_没变化_不写库_返回None(db):
    draft = {"amount": 25.0, "category": "餐饮"}
    assert record("午饭 25", draft, dict(draft)) is None
    assert count() == 0


def test_record_多条_按时间倒序(db):
    base = {"amount": 10.0, "category": "餐饮"}
    record("第一句", base, dict(base, amount=11.0))
    record("第二句", base, dict(base, amount=12.0))
    rows = recent()
    assert len(rows) == 2
    assert rows[0]["raw_input"] == "第二句"
