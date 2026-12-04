"""用户修正记录（"越记越准"）—— Owner: C｜2026-12-03 新增

为什么要有它：
    AI 解析错了，用户在确认卡片上改掉——这一次修改是很值钱的训练信号。
    把它存下来（原话/原文 + 错的值 + 对的值），以后 B 可以把最近的修正
    当作 few-shot 例子塞进 prompt，同类错误就会越来越少。

职责划分（12/4 调整）：
    写库只有一处 —— `app/services/ledger.record_correction()`（A 的数据层，
    带 5 个单测）。这个模块只做"业务判断"：先比较哪些字段真的变了，
    没变就不写、没有原话也不写，然后把变了的子集交给数据层。
    C 的页面调 `record()` 即可，不用关心判重和落库。

只记**真正变了的字段**：用户只是点开卡片看一眼再确认，不该产生一条"修正"。
"""

from __future__ import annotations

from app.db.conn import tx
from app.services.ledger import list_corrections, record_correction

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
    """记一次修正，返回新 id。

    三种情况都不写库、返回 None：
        - 字段一个都没变（用户只是点开卡片看一眼又确认）
        - 没有原话（raw_input 空白；few-shot 例子必须有原话才有用）
        - 变了的字段都取不到值（防御一下，正常走不到）
    其它情况交给 ledger.record_correction() 落库，写库只有那一个入口。
    """
    changed = diff_fields(wrong, correct)
    if not changed:
        return None

    text = str(raw_input or "").strip()
    if not text:
        return None

    wrong_part = {f: before for f, (before, _) in changed.items()}
    correct_part = {f: after for f, (_, after) in changed.items()}
    if not correct_part:
        return None

    return record_correction(text, wrong_part, correct_part)


def count() -> int:
    """一共记了多少条修正（页面上显示一个数字，证明它真的在工作）。"""
    with tx() as conn:
        row = conn.execute("SELECT COUNT(*) FROM corrections").fetchone()
    return int(row[0]) if row else 0


def recent(limit: int = 10) -> list[dict]:
    """最近几条修正，新的在前。B 接 few-shot 时直接用这个。

    直接复用 ledger.list_corrections()：返回的 wrong / correct 已经是 dict，
    不是 JSON 字符串，B 拿到就能塞进 prompt，不用再解析一遍。
    """
    return list_corrections(limit)
