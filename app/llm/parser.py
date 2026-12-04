"""记账解析：一句话 -> 一笔账（Owner: B｜第 5-6 天完成）

这是 B 对外最重要的一个函数，C 的记账页都调它。
"""

from __future__ import annotations

from datetime import datetime

from app import config
from app.constants import (
    CATEGORIES,
    DEFAULT_CATEGORY,
    DIRECTION_EXPENSE,
    DIRECTION_INCOME,
    DIRECTIONS,
)
from app.llm import client, mock_llm, prompts


def _normalize_record(raw: dict) -> dict:
    """把模型返回的 dict 规整成 9 个字段，缺什么补什么。

    模型可能返回：字符串金额、负数、非法类别、缺失字段；
    这里统一清洗，保证页面拿到的结构永远一致。
    """
    now_str = datetime.now().strftime("%Y-%m-%d 00:00:00")

    # amount：只认数字；非数字或空 -> None；负数取绝对值（方向由 direction 表达）
    amount_raw = raw.get("amount")
    amount = None
    if amount_raw is not None and str(amount_raw).strip() != "":
        try:
            amount = round(float(amount_raw), 2)
            if amount < 0:
                amount = abs(amount)
        except (TypeError, ValueError):
            amount = None

    # direction：只认 income/expense，其他一律按支出
    direction = raw.get("direction")
    direction = direction if direction in DIRECTIONS else DIRECTION_EXPENSE

    # category：必须属于 10 类，否则兜底
    category = raw.get("category")
    category = category if category in CATEGORIES else DEFAULT_CATEGORY

    def _str_or_none(value):
        if value is None:
            return None
        text = str(value).strip()
        return text if text else None

    subcategory = _str_or_none(raw.get("subcategory"))
    merchant = _str_or_none(raw.get("merchant"))
    note = _str_or_none(raw.get("note"))
    occurred_at = _str_or_none(raw.get("occurred_at")) or now_str

    # confidence：0-1 小数，非法值给 0.5
    try:
        confidence = float(raw.get("confidence"))
    except (TypeError, ValueError):
        confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))

    # missing_fields：必须是字符串列表；金额缺失时补 amount
    missing = raw.get("missing_fields")
    if not isinstance(missing, list):
        missing = []
    missing = [str(x) for x in missing if isinstance(x, str)]
    if amount is None and "amount" not in missing:
        missing.append("amount")

    return {
        "amount": amount,
        "direction": direction,
        "category": category,
        "subcategory": subcategory,
        "merchant": merchant,
        "note": note,
        "occurred_at": occurred_at,
        "confidence": confidence,
        "missing_fields": missing,
    }


def _has_rule_date_cue(text: str) -> bool:
    """原文里有没有离线规则能 100% 确定的日期线索。

    没有线索时（如"周五聚餐"）不动模型结果，规则只在自己看得懂的句子上发言。
    """
    return bool(
        mock_llm.ISO_DATE_RE.search(text)
        or mock_llm.CN_DATE_RE.search(text)
        or mock_llm.SHORT_NUM_DATE_RE.search(text)
        or "昨天" in text
        or "前天" in text
        or "今天" in text
    )


def _apply_rule_guarantees(text: str, record: dict) -> dict:
    """真模型返回后，用离线规则对"确定性强的字段"做兜底纠偏。

    背景：prompt 写了规则，但模型不保证遵守——实测会把"2026-11-25"漏成今天、
    把"用券减3"只记原价。这两类场景离线规则可以精确计算，因此规则结论优先；
    规则看不懂的句子仍保留模型结果，不做覆盖。

    1. 日期：原文出现 ISO/中文月日/短数字/昨天/前天/今天线索 -> 规则重算 occurred_at
    2. 方向：离线规则明确命中收入词时，把模型误判的支出翻回收入
       （"工资减了500，发4500"是同一笔工资，不能当打折减法处理）
    3. 金额（仅支出）：优惠做减法、小费做加法，都按原文精确重算；
       收入方向不做（"工资减了500"不是打折、"收到小费500"不是加成）；
       算不出实付就置 None 走人工；原文没有金额线索的普通句子不覆盖模型结果
    """
    # ① 日期纠偏（mock 路径已用同一函数，保证两条链路结论一致）
    if _has_rule_date_cue(text):
        day = mock_llm._resolve_date(text, datetime.now())
        record["occurred_at"] = day.strftime("%Y-%m-%d 00:00:00")

    # ② 方向兜底：模型把"同一笔收入的调整说明"误判成支出时，规则层翻回收入。
    #    只在离线规则能明确命中收入词时才发言（hit=True），看不懂的句子保留模型结论。
    if record.get("direction") != DIRECTION_INCOME:
        pick_text = mock_llm._mask_tip_fragments(text)
        base_amount, base_start, base_end = mock_llm._pick_amount(pick_text)
        rule_direction, income_hit = mock_llm._detect_direction(
            text, base_amount, base_start, base_end
        )
        if income_hit and rule_direction == DIRECTION_INCOME:
            record["direction"] = DIRECTION_INCOME

    # ③ 金额纠偏（仅支出）：唯一优惠数字（且无"实付/券后"等词）或唯一小费数字时才介入
    if record.get("direction") != DIRECTION_INCOME:
        tip, tip_match = mock_llm._find_tip(text)
        discount_hits = list(mock_llm.DISCOUNT_RE.finditer(text))
        has_discount_rule = len(discount_hits) == 1 and not any(
            cue in text for cue in mock_llm.PAID_AMOUNT_CUES
        )
        if has_discount_rule or tip_match is not None:
            # 先屏蔽所有小费片段再选主价格，防止小费数字带单位时被选成主价格
            pick_text = mock_llm._mask_tip_fragments(text)
            base_amount, _, _ = mock_llm._pick_amount(pick_text)
            net, discount_note = mock_llm._apply_discount(text, base_amount)
            net, tip_note = mock_llm._apply_tip(text, net, tip)
            amount_notes = [note for note in (discount_note, tip_note) if note]
            record["amount"] = net
            if net is None:
                if "amount" not in record["missing_fields"]:
                    record["missing_fields"].append("amount")
            else:
                record["missing_fields"] = [f for f in record["missing_fields"] if f != "amount"]
                if amount_notes:
                    merged = "；".join(amount_notes)
                    existing = record.get("note")
                    record["note"] = f"{existing}；{merged}" if existing else merged

    return record


def parse_record(text: str) -> dict:
    """把用户一句话解析成标准账单数据。

    返回（任何情况下都返回这个结构，字段一个不少）：
    {
        "amount": 25.0 或 None,          # 单位：元（如"午饭 25"就是 25.0，不是 2500）
        "direction": "expense",
        "category": "餐饮",
        "subcategory": None,
        "merchant": None,
        "note": "和同事 AA",
        "occurred_at": "2026-11-20 12:00:00",
        "confidence": 0.93,
        "missing_fields": [],        # 非空时 C 的页面要显示追问
    }

    两条路径，B 必须都实现：
    1. config.llm_ready() 为 True  -> 调 client.chat_json(prompts.SYSTEM_PARSE_RECORD, text)
    2. 否则或抛出 LLMError        -> 退回 mock_llm.parse_record(text)

    ⚠️ 无论走哪条路，返回结构必须完全一样。页面只认这一套字段。

    实现见下方。
    """
    if config.llm_ready():
        try:
            # 加分项「越记越准」：把用户以前的修正拼成 few-shot 追加在后面。
            # 没有修正记录时 fewshot_block() 返回空串，prompt 与原来完全一致。
            raw = client.chat_json(
                prompts.SYSTEM_PARSE_RECORD + prompts.fewshot_block(), text
            )
            record = _normalize_record(raw)
            # 模型不保证遵守 prompt：日期/优惠这两类可精确计算的字段由规则强制兜底
            return _apply_rule_guarantees(text, record)
        except client.LLMError:
            # 真模型不可用（没网/超时/解析失败）就退回离线规则，保证演示不翻车
            return mock_llm.parse_record(text)
    return mock_llm.parse_record(text)


def parse_multiple(text: str) -> list[dict]:
    """一条消息里有多笔账时用（例："打车32，午饭25"）。

    **未接入，仅作接口占位。** 本次只做单笔：一句话里有多笔时，
    离线规则返回 amount=None 让用户手填，真模型也只解析第一笔。
    多笔拆单要处理"哪几个数字属于哪一笔"的切分，收益低于成本，明确不做。
    见 README「已知问题与未完成」。现在没有任何调用方。

    返回 list[dict]，每项结构和 parse_record 一样。
    """
    raise NotImplementedError("未接入：本次只做单笔，见 README 未完成部分")
