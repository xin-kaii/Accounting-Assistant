"""用户修正记录（"越记越准"）—— Owner: C｜2026-12-03 新增

为什么要有它：
    AI 解析错了，用户在确认卡片上改掉——这一次修改是很值钱的训练信号。
    把它存下来（原话/原文 + 错的值 + 对的值），以后 B 可以把最近的修正
    当作 few-shot 例子塞进 prompt，同类错误就会越来越少。

和 A 的 ledger.record_correction 的关系：
    A 那边留的是一个 TODO 桩（他按计划砍了这个加分项）。页面要调用它就会报
    NotImplementedError，所以这里单独实现，用的是同一张 corrections 表、同一套列，
    A 以后想合并进 ledger 也不会冲突。

只记**真正变了的字段**：用户只是点开卡片看一眼再确认，不该产生一条"修正"。
"""

from __future__ import annotations

import json

from app.db.conn import now_str, tx

# 参与比较的字段：卡片上能改的那些
_DIFF_FIELDS = ("amount", "category", "merchant", "occurred_at", "direction")


def _normalize(value):
    """把 25 和 25.0 当成同一个值，避免浮点把"没改"判成"改了"。"""
    if value is None:
        return None
    if isinstance(value, float):
        return round(value, 2)
    return value


def diff_fields(wrong: dict, correct: dict) -> dict[str, tuple]:
    """返回 {字段: (原值, 新值)}，只包含真的变了的字段。"""
    changed: dict[str, tuple] = {}
    for field in _DIFF_FIELDS:
        before = _normalize((wrong or {}).get(field))
        after = _normalize((correct or {}).get(field))
        if before != after:
            changed[field] = ((wrong or {}).get(field), (correct or {}).get(field))
    return changed


def record(raw_input: str, wrong: dict, correct: dict) -> int | None:
    """记一次修正，返回新 id；字段没变化就不写库，返回 None。"""
    changed = diff_fields(wrong, correct)
    if not changed:
        return None

    wrong_json = {f: before for f, (before, _) in changed.items()}
    correct_json = {f: after for f, (_, after) in changed.items()}

    with tx() as conn:
        cursor = conn.execute(
            "INSERT INTO corrections (raw_input, wrong_json, correct_json, created_at)"
            " VALUES (?, ?, ?, ?)",
            (
                raw_input or "",
                json.dumps(wrong_json, ensure_ascii=False),
                json.dumps(correct_json, ensure_ascii=False),
                now_str(),
            ),
        )
        return int(cursor.lastrowid)


def count() -> int:
    """一共记了多少条修正（页面上显示一个数字，证明它真的在工作）。"""
    with tx() as conn:
        row = conn.execute("SELECT COUNT(*) FROM corrections").fetchone()
    return int(row[0]) if row else 0


def recent(limit: int = 10) -> list[dict]:
    """最近几条修正，按时间倒序。B 接 few-shot 时直接用这个。"""
    with tx() as conn:
        rows = conn.execute(
            "SELECT id, raw_input, wrong_json, correct_json, created_at"
            " FROM corrections ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [dict(row) for row in rows]
