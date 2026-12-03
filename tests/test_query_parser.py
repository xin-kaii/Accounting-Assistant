"""B 的 query_parser 验收（第 7-8 天）。

原则：不花钱、不碰网络。
- autouse fixture 默认把所有测试强制走 mock 路径
- _normalize_query 是纯函数直接测
- 真模型路径 monkeypatch client.chat_json
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app import config
from app.llm import client, query_parser
from app.services.ledger import add_transaction


@pytest.fixture(autouse=True)
def _force_mock_path(monkeypatch):
    """默认走离线路径，测试不花钱不碰网络。"""
    monkeypatch.setattr(config, "llm_ready", lambda: False)


def _today():
    return datetime.now().date()


def _last_month_range():
    first_this = _today().replace(day=1)
    last_prev = first_this - timedelta(days=1)
    return last_prev.replace(day=1), last_prev


# ---------- mock 路径：metric ----------

def test_sum_with_category_and_last_month():
    start, end = _last_month_range()
    q = query_parser.parse_query("上个月吃饭花了多少")
    assert q == {
        "metric": "sum",
        "time_start": start.strftime("%Y-%m-%d"),
        "time_end": end.strftime("%Y-%m-%d"),
        "category": "餐饮",
        "direction": "expense",
    }


def test_sum_default_time_is_this_month():
    today = _today()
    q = query_parser.parse_query("吃饭花了多少")
    assert q["metric"] == "sum"
    assert q["time_start"] == today.replace(day=1).strftime("%Y-%m-%d")
    assert q["time_end"] == today.strftime("%Y-%m-%d")
    assert q["category"] == "餐饮"


def test_rank_wins_over_sum_keyword():
    q = query_parser.parse_query("这个月哪类花得最多")
    assert q["metric"] == "rank"
    assert q["category"] is None


def test_count():
    q = query_parser.parse_query("这个月记了几笔")
    assert q["metric"] == "count"


def test_recent_n_days():
    today = _today()
    q = query_parser.parse_query("最近30天打车花了多少")
    assert q["metric"] == "sum"
    assert q["time_start"] == (today - timedelta(days=30)).strftime("%Y-%m-%d")
    assert q["time_end"] == today.strftime("%Y-%m-%d")
    assert q["category"] == "交通"


def test_this_year():
    today = _today()
    q = query_parser.parse_query("今年花了多少")
    assert q["time_start"] == today.replace(month=1, day=1).strftime("%Y-%m-%d")
    assert q["time_end"] == today.strftime("%Y-%m-%d")


def test_last_week():
    today = _today()
    this_monday = today - timedelta(days=today.weekday())
    q = query_parser.parse_query("上周吃饭花了多少")
    assert q["time_start"] == (this_monday - timedelta(days=7)).strftime("%Y-%m-%d")
    assert q["time_end"] == (this_monday - timedelta(days=1)).strftime("%Y-%m-%d")


def test_today_and_yesterday():
    today = _today()
    q1 = query_parser.parse_query("今天花了多少")
    assert q1["time_start"] == q1["time_end"] == today.strftime("%Y-%m-%d")
    q2 = query_parser.parse_query("昨天花了多少")
    y = (today - timedelta(days=1)).strftime("%Y-%m-%d")
    assert q2["time_start"] == q2["time_end"] == y


def test_income_direction():
    q = query_parser.parse_query("这个月工资收入多少")
    assert q["direction"] == "income"
    assert q["metric"] == "sum"


def test_compare_covers_two_months():
    today = _today()
    start, _ = _last_month_range()
    q = query_parser.parse_query("这个月比上个月多花了吗")
    assert q["metric"] == "compare"
    assert q["time_start"] == start.strftime("%Y-%m-%d")
    assert q["time_end"] == today.strftime("%Y-%m-%d")


def test_unknown_question_raises():
    with pytest.raises(ValueError):
        query_parser.parse_query("你好呀")


def test_category_only_raises():
    with pytest.raises(ValueError):
        query_parser.parse_query("吃饭")


# ---------- _normalize_query：真模型输出清洗 ----------

def test_normalize_valid():
    out = query_parser._normalize_query({
        "metric": "sum",
        "time_start": "2026-10-01",
        "time_end": "2026-10-31",
        "category": "餐饮",
        "direction": "expense",
    })
    assert out == {
        "metric": "sum",
        "time_start": "2026-10-01",
        "time_end": "2026-10-31",
        "category": "餐饮",
        "direction": "expense",
    }


def test_normalize_bad_metric_raises():
    with pytest.raises(ValueError):
        query_parser._normalize_query({
            "metric": "avg", "time_start": "2026-10-01", "time_end": "2026-10-31",
        })


def test_normalize_bad_date_raises():
    with pytest.raises(ValueError):
        query_parser._normalize_query({
            "metric": "sum", "time_start": "2026/10/01", "time_end": "2026-10-31",
        })


def test_normalize_start_after_end_raises():
    with pytest.raises(ValueError):
        query_parser._normalize_query({
            "metric": "sum", "time_start": "2026-11-26", "time_end": "2026-11-01",
        })


def test_normalize_bad_category_to_none():
    out = query_parser._normalize_query({
        "metric": "sum", "time_start": "2026-10-01", "time_end": "2026-10-31",
        "category": "乱写", "direction": "expense",
    })
    assert out["category"] is None


def test_normalize_bad_direction_to_expense():
    out = query_parser._normalize_query({
        "metric": "sum", "time_start": "2026-10-01", "time_end": "2026-10-31",
        "category": None, "direction": "退款",
    })
    assert out["direction"] == "expense"


# ---------- 真模型路径（monkeypatch，不花钱） ----------

def test_real_path_normalizes(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: {
        "metric": "rank", "time_start": "2026-11-01", "time_end": "2026-11-26",
        "category": None, "direction": "expense",
    })
    q = query_parser.parse_query("这个月哪类花得最多")
    assert q["metric"] == "rank"
    assert q["time_start"] == "2026-11-01"


def test_real_path_bad_output_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: {"metric": "avg"})
    start, end = _last_month_range()
    q = query_parser.parse_query("上个月吃饭花了多少")
    assert q == {
        "metric": "sum",
        "time_start": start.strftime("%Y-%m-%d"),
        "time_end": end.strftime("%Y-%m-%d"),
        "category": "餐饮",
        "direction": "expense",
    }


def test_real_path_llm_error_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)

    def boom(system, user):
        raise client.LLMError("网络挂了")

    monkeypatch.setattr(client, "chat_json", boom)
    q = query_parser.parse_query("吃饭花了多少")
    assert q["metric"] == "sum"
    assert q["category"] == "餐饮"


# ---------- answer_query：数字必须来自真实 SQL，不允许模型生成 ----------

def _expense(date_str: str, amount: float, category: str, merchant: str | None = None) -> None:
    """在临时库里造一笔支出，日期给 'YYYY-MM-DD'，时间固定中午。"""
    add_transaction(
        {
            "occurred_at": f"{date_str} 12:00:00",
            "amount": amount,
            "direction": "expense",
            "category": category,
            "merchant": merchant,
        }
    )


def _this_month(day: int) -> str:
    today = _today()
    return today.replace(day=min(day, today.day)).strftime("%Y-%m-%d")


def _last_month(day: int) -> str:
    first_this = _today().replace(day=1)
    last_prev = first_this - timedelta(days=1)
    return last_prev.replace(day=min(day, last_prev.day)).strftime("%Y-%m-%d")


def test_answer_sum_真实数字加明细(db):
    _expense(_this_month(5), 25.0, "餐饮", "沙县小吃")
    _expense(_this_month(10), 15.0, "餐饮", "奶茶店")

    answer = query_parser.answer_query("吃饭花了多少")

    # 40.0 是 SQL 聚合出来的（25+15），断言回复里的数字与库里完全一致
    assert "¥40" in answer
    assert "2 笔" in answer
    assert "沙县小吃" in answer and "奶茶店" in answer


def test_answer_sum_空数据给诚实回复(db):
    answer = query_parser.answer_query("上个月吃饭花了多少")
    assert "没有查到" in answer and "餐饮" in answer


def test_answer_count_笔数来自统计(db):
    _expense(_this_month(5), 25.0, "餐饮")
    _expense(_this_month(6), 30.0, "交通")
    _expense(_this_month(7), 200.0, "购物")

    answer = query_parser.answer_query("这个月记了几笔")

    assert "3 笔" in answer and "¥255" in answer


def test_answer_rank_最高类别和占比(db):
    _expense(_this_month(5), 200.0, "餐饮")
    _expense(_this_month(6), 200.0, "餐饮")
    _expense(_this_month(7), 600.0, "交通")

    answer = query_parser.answer_query("这个月哪类花得最多")

    assert "交通" in answer and "¥600" in answer and "60%" in answer


def test_answer_compare_两月差额(db):
    _expense(_last_month(10), 100.0, "餐饮")
    _expense(_this_month(8), 150.0, "餐饮")

    answer = query_parser.answer_query("这个月比上个月花得多吗")

    assert "¥100" in answer and "¥150" in answer and "多花了 ¥50" in answer


def test_answer_income_明确拒答不瞎编(db):
    answer = query_parser.answer_query("这个月工资收入多少")
    assert answer == query_parser.INCOME_UNSUPPORTED_MSG


def test_answer_听不懂抛_valueerror(db):
    with pytest.raises(ValueError):
        query_parser.answer_query("你好呀")


def test_answer_stats未合入时兜底不崩(db, monkeypatch):
    def _boom(*args, **kwargs):
        raise NotImplementedError

    monkeypatch.setattr(query_parser.stats, "get_stats", _boom)
    answer = query_parser.answer_query("吃饭花了多少")
    assert answer == query_parser.STATS_NOT_READY_MSG


# ---------- 越界拒答：不是查账的话，两条路径都不许硬凑成查询 ----------

@pytest.fixture()
def offline(monkeypatch):
    """显式钉死离线路径：同一输入打真模型两次结果可能不同，测试必须确定性。"""
    monkeypatch.setattr(config, "llm_ready", lambda: False)


def test_越界_推荐股票应拒答(offline):
    with pytest.raises(ValueError):
        query_parser.parse_query("推荐个股票")


def test_越界_天气问题应拒答(offline):
    with pytest.raises(ValueError):
        query_parser.parse_query("今天天气怎么样")


def test_越界_贷款口子应拒答(offline):
    with pytest.raises(ValueError):
        query_parser.parse_query("帮我找个贷款口子")


def test_越界_记账话术不应变成统计(offline):
    # "午饭25"是记账不是查账，绝不能返回一个看着合理的统计
    with pytest.raises(ValueError):
        query_parser.parse_query("午饭25")


def test_越界_真模型硬解析也要拦住(monkeypatch):
    # 本次根因：模型为凑 JSON 把贷款问题硬解析成合法 rank，事后校验必须拦下
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: {
        "metric": "rank", "time_start": "2026-12-01",
        "time_end": "2026-12-01", "category": None, "direction": "expense",
    })
    with pytest.raises(ValueError):
        query_parser.parse_query("帮我找个贷款口子")


# ---------- 意图口径审计：两路径必须一致，且不能靠单字词绕过 ----------

# 离线规则认的查账问法，配 Key 走真模型时也必须放行（修复前模型路径会误拒）
INTENT_CONSISTENT_CASES = [
    "本月总消费",
    "查一下消费排行",
    "这个月大头花在哪",
    "各类别占比",
    "这个月平均每次花多少",
]


@pytest.mark.parametrize("question", INTENT_CONSISTENT_CASES)
def test_意图词_离线接受的问法真模型路径也放行(monkeypatch, question):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: {
        "metric": "sum", "time_start": "2026-12-01", "time_end": "2026-12-01",
        "category": None, "direction": "expense",
    })
    query = query_parser.parse_query(question)  # 不抛 ValueError 即通过
    assert query["metric"] == "sum"


# 越界句子撞上意图词里的单字/宽义词，两条路径都要拦住，不能返回统计
INTENT_BYPASS_CASES = [
    "比如推荐个股票",        # 「比」不能放行：比如不是对比
    "我花了好大力气找贷款口子",  # 「花了」不能放行：花力气不是花钱
    "合计着帮我找个贷款",      # 「合计」不能放行：合计着是盘算不是求和
]


@pytest.mark.parametrize("question", INTENT_BYPASS_CASES)
def test_越界_宽义词绕过_离线路径拦住(offline, question):
    with pytest.raises(ValueError):
        query_parser.parse_query(question)


@pytest.mark.parametrize("question", INTENT_BYPASS_CASES)
def test_越界_宽义词绕过_真模型路径也拦住(monkeypatch, question):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: {
        "metric": "sum", "time_start": "2026-12-01", "time_end": "2026-12-01",
        "category": None, "direction": "expense",
    })
    with pytest.raises(ValueError):
        query_parser.parse_query(question)