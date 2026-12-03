"""查账意图解析（Owner: B｜第 7-8 天完成）

这是 MVP 第 3 项的核心，也是答辩最容易加分的地方。

⭐ 关键设计（答辩必讲）：
   模型**只输出查询条件，不输出数字**。金额由 A 的 SQL 去数据库里算。
   题目原文要求"需要真正解析时间范围与类别，而不是把问题原样丢给模型自由回答"，
   指的就是这个做法。

   反过来做（让模型看着账单列表自己算）会犯两个错：
   1. 数字会错（模型不擅长算术）
   2. 账单有 100 多条时根本塞不进 prompt
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app import config
from app.constants import CATEGORIES, DIRECTION_EXPENSE, DIRECTION_INCOME, DIRECTIONS
from app.llm import client, mock_llm, prompts
from app.services import ledger, stats

QUERY_METRICS = ("sum", "rank", "count", "compare")

# get_stats 尚未合入时的诚实兜底（演示不崩，状态不造假）
STATS_NOT_READY_MSG = "统计模块还没合入，问账功能等数据层就绪后开放，现在可以先用账单页筛选查看。"
# get_stats 只统计支出，收入类问题没有数据口径可答
INCOME_UNSUPPORTED_MSG = "目前查账只支持支出统计，收入类问题暂时答不了，换个支出相关的问法试试。"
# 明细最多展示几笔，再多让用户去账单页看
DETAIL_LIMIT = 5

# 查账意图门禁复用离线规则的唯一口径（mock_llm.has_query_intent），
# 保证同一句话配不配 Key、走哪条路径，拒答/放行结论完全一致。
INTENT_REJECT_MSG = mock_llm.QUERY_INTENT_REJECT_MSG


def _has_query_intent(text: str) -> bool:
    """原文里有没有查账意图；薄封装，实际判断在 mock_llm.QUERY_INTENT_RE。"""
    return mock_llm.has_query_intent(text)


def _normalize_query(raw: dict) -> dict:
    """把模型返回的查询条件清洗/校验成 5 个字段。

    不合法就抛 ValueError，parse_query 会降级到 mock
    （mock 的日期由代码精确算，比模型更可靠）。
    """
    metric = raw.get("metric")
    if metric not in QUERY_METRICS:
        raise ValueError(f"非法 metric：{metric!r}")

    # 时间必须是 YYYY-MM-DD 且 start 不晚于 end
    try:
        start = datetime.strptime(str(raw.get("time_start")), "%Y-%m-%d").date()
        end = datetime.strptime(str(raw.get("time_end")), "%Y-%m-%d").date()
    except (TypeError, ValueError) as exc:
        raise ValueError("时间必须是 YYYY-MM-DD") from exc
    if start > end:
        raise ValueError("time_start 不能晚于 time_end")

    # 类别不在 10 类里就放空（不瞎编），方向非法按支出
    category = raw.get("category")
    category = category if category in CATEGORIES else None
    direction = raw.get("direction")
    direction = direction if direction in DIRECTIONS else DIRECTION_EXPENSE

    return {
        "metric": metric,
        "time_start": start.strftime("%Y-%m-%d"),
        "time_end": end.strftime("%Y-%m-%d"),
        "category": category,
        "direction": direction,
    }


def parse_query(text: str) -> dict:
    """把一句话问句解析成查询条件（不含任何计算结果）。

    返回：
    {
        "metric": "sum" | "rank" | "count" | "compare",
        "time_start": "2026-10-01",
        "time_end": "2026-10-31",
        "category": "餐饮" 或 None,
        "direction": "expense",
    }

    raise ValueError：完全听不懂时抛这个，让 B 的对话页提示
                     "没听懂这个问题，试试『上个月吃饭花了多少』"

    两条路径：
    1. config.llm_ready() -> client.chat_json(SYSTEM_PARSE_QUERY) -> _normalize_query
    2. 真模型失败或输出不合法 -> mock_llm.parse_query（日期代码精确算）
    """
    if config.llm_ready():
        try:
            raw = client.chat_json(prompts.SYSTEM_PARSE_QUERY, text)
            query = _normalize_query(raw)
        except (client.LLMError, ValueError):
            # 真模型不可用或输出不合法：降级离线规则（离线自己会拒答越界问句）
            return mock_llm.parse_query(text)
        # 事后意图校验：模型可能把非查账的话硬解析成"合法"查询（实测
        # 「帮我找个贷款口子」-> rank、「午饭25」-> sum），没有查账意图词一律拒答，
        # 抛 ValueError 走对话页拒答话术，绝不让看着合理的统计答非所问
        if not _has_query_intent(text):
            raise ValueError(INTENT_REJECT_MSG)
        return query
    return mock_llm.parse_query(text)


def _money(value: float) -> str:
    """元金额格式化：12.0 -> '12'，12.5 -> '12.5'，不制造无意义的尾零。"""
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return text


def _range_label(start: str, end: str) -> str:
    """把查询区间说成中文：同月 -> '2026年11月'；跨月 -> '10月1日至11月29日'。"""
    s = datetime.strptime(start, "%Y-%m-%d")
    e = datetime.strptime(end, "%Y-%m-%d")
    if s.year == e.year and s.month == e.month:
        return f"{s.year}年{s.month}月"
    if s.year == e.year:
        return f"{s.month}月{s.day}日至{e.month}月{e.day}日"
    return f"{s.year}年{s.month}月{s.day}日至{e.year}年{e.month}月{e.day}日"


def _category_label(category: str | None) -> str:
    return f"{category}" if category else "全部类别"


def _empty_message(query: dict) -> str:
    return f"{_range_label(query['time_start'], query['time_end'])}没有查到{_category_label(query['category'])}的支出记录。"


def _month_segments(start: str, end: str) -> list[tuple[str, str, str]]:
    """把区间按月切成 (YYYY-MM, 段起, 段止)，compare 按月各查一次 get_stats。"""
    s = datetime.strptime(start, "%Y-%m-%d")
    e = datetime.strptime(end, "%Y-%m-%d")
    segments: list[tuple[str, str, str]] = []
    cur = s.replace(day=1)
    while cur <= e:
        next_first = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        seg_end = min(e, next_first - timedelta(days=1))
        segments.append((
            cur.strftime("%Y-%m"),
            max(s, cur).strftime("%Y-%m-%d"),
            seg_end.strftime("%Y-%m-%d"),
        ))
        cur = next_first
    return segments


def _answer_sum(query: dict) -> str:
    data = stats.get_stats(query["time_start"], query["time_end"], query["category"])
    if data["count"] == 0:
        return _empty_message(query)
    head = (
        f"{_range_label(query['time_start'], query['time_end'])}"
        f"{_category_label(query['category'])}共支出 ¥{_money(data['total'])}，"
        f"共 {data['count']} 笔，单笔平均 ¥{_money(data['avg'])}。"
    )
    # 明细走同条件 list_transactions（倒序前 5 笔），数字与统计页同一套 SQL 口径
    details = ledger.list_transactions(
        query["time_start"],
        query["time_end"],
        category=query["category"],
        direction=DIRECTION_EXPENSE,
        limit=DETAIL_LIMIT,
    )
    if not details:
        return head
    lines = [head, "最近几笔："]
    for tx in details:
        title = tx["merchant"] or tx["category"]
        lines.append(f"· {tx['occurred_at'][:10]} {title} ¥{_money(tx['amount'])}")
    return "\n".join(lines)


def _answer_count(query: dict) -> str:
    data = stats.get_stats(query["time_start"], query["time_end"], query["category"])
    if data["count"] == 0:
        return _empty_message(query)
    return (
        f"{_range_label(query['time_start'], query['time_end'])}"
        f"{_category_label(query['category'])}一共记了 {data['count']} 笔支出，"
        f"合计 ¥{_money(data['total'])}。"
    )


def _answer_rank(query: dict) -> str:
    # 排行不做类别筛选，否则 by_category 只有一类没有"最高"可言
    data = stats.get_stats(query["time_start"], query["time_end"])
    if not data["by_category"]:
        return _empty_message({**query, "category": None})
    top = data["by_category"][0]
    percent = round(top["ratio"] * 100)
    return (
        f"{_range_label(query['time_start'], query['time_end'])}花费最高的是{top['category']}，"
        f"共 ¥{_money(top['amount'])}，占总支出的 {percent}%（{top['count']} 笔）。"
    )


def _answer_compare(query: dict) -> str:
    segments = _month_segments(query["time_start"], query["time_end"])
    if len(segments) < 2:
        # 同月没法对比，降级成单月汇总答
        return _answer_sum(query)
    monthly = []
    for month, seg_start, seg_end in segments[:2]:
        data = stats.get_stats(seg_start, seg_end)
        monthly.append((month, data))
    (month_b, data_b), (month_a, data_a) = monthly[0], monthly[1]
    label_b = f"{int(month_b.split('-')[1])}月"
    label_a = f"{int(month_a.split('-')[1])}月"
    diff = round(data_a["total"] - data_b["total"], 2)
    if diff > 0:
        trend = f"多花了 ¥{_money(diff)}"
    elif diff < 0:
        trend = f"少花了 ¥{_money(abs(diff))}"
    else:
        trend = "持平"
    return (
        f"{label_b}支出 ¥{_money(data_b['total'])}（{data_b['count']} 笔），"
        f"{label_a}至今支出 ¥{_money(data_a['total'])}（{data_a['count']} 笔），{trend}。"
    )


def answer_query(text: str) -> str:
    """把一句查账问句组织成中文回复。

    流程：parse_query(text) 取查询条件 -> A 的 get_stats()/list_transactions() 取真实数字
    -> 拼成人话。回复里出现的每个金额/笔数都来自 SQL 聚合结果，模型不生成任何数字。

    - parse_query 听不懂时抛 ValueError（中文提示），由对话页直接展示
    - get_stats 尚未合入（NotImplementedError）时返回 STATS_NOT_READY_MSG，不崩不造假
    - 收入类问题：get_stats 只统计支出，明确回复暂不支持
    """
    query = parse_query(text)
    if query["direction"] == DIRECTION_INCOME:
        return INCOME_UNSUPPORTED_MSG
    try:
        if query["metric"] == "sum":
            return _answer_sum(query)
        if query["metric"] == "count":
            return _answer_count(query)
        if query["metric"] == "rank":
            return _answer_rank(query)
        return _answer_compare(query)
    except NotImplementedError:
        return STATS_NOT_READY_MSG