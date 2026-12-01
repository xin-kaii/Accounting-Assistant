"""B 第 3 天验收：mock_llm.parse_record（pytest 版）

三层验收，共 50 句：
1. 基础 10 句：金额 + 类别都对（任务板原验收线 8/10，现在要求全过）
2. 金额边界 24 句：日期/订单号/优惠券/多金额/数量的干扰，不能误抓
3. 方向 16 句：工资/报销/退款等收入判断，以及「退款失败，午饭25」这类反向用例

运行（仓库根目录、venv 下）：
    python -m pytest tests/test_mock_parse.py -v

函数名统一用 test_ 前缀，pytest 才会收集。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.llm.mock_llm import parse_record

_TODAY = datetime.now()
_THIS_YEAR = _TODAY.strftime("%Y")
_TODAY_STR = _TODAY.strftime("%Y-%m-%d")
_YESTERDAY_STR = (_TODAY - timedelta(days=1)).strftime("%Y-%m-%d")

# 返回结构必须齐全的 9 个字段（和 B 的 parse_record、C 的 extract_receipt 对齐）
FIELDS = (
    "amount",
    "direction",
    "category",
    "subcategory",
    "merchant",
    "note",
    "occurred_at",
    "confidence",
    "missing_fields",
)

BASIC_CASES = [
    ("午饭25", 25.0, "餐饮", "最基础：金额+餐饮"),
    ("昨天打车32", 32.0, "交通", "相对时间：昨天"),
    ("前天超市买东西88", 88.0, "购物", "相对时间：前天"),
    ("晚饭花了30块", 30.0, "餐饮", "带“块”单位的金额"),
    ("地铁3号线花了4块", 4.0, "交通", "先抓“4块”，不能把“3号线”当金额"),
    ("房租2500", 2500.0, "居住", "大额、无单位"),
    ("看电影45", 45.0, "娱乐", "娱乐类"),
    ("买药36.5", 36.5, "医疗", "小数金额"),
    ("话费充值100", 100.0, "通讯", "通讯类"),
    ("星巴克三十多", None, "餐饮", "模糊金额：必须给 None，不能猜 30"),
]

AMOUNT_CASES = [
    ("11月20号充话费50", 50.0, "日期数字不能当金额"),
    ("2026年11月20号充话费50", 50.0, "年月日都要屏蔽"),
    ("2026-11-25 12:30 午饭25", 25.0, "日期时间都要屏蔽"),
    ("11/20 午饭25", 25.0, "短日期要屏蔽"),
    ("我住3楼，房租2500", 2500.0, "楼层不能当金额"),
    ("30分钟停车费5元", 5.0, "时长不能当金额"),
    ("3.5公里打车20", 20.0, "距离不能当金额"),
    ("2人餐199", 199.0, "人数不能当金额"),
    ("第3次消费25", 25.0, "序数不能当金额"),
    ("手机13800138000，话费50", 50.0, "手机号不能当金额"),
    ("电话138-0013-8000，话费50", 50.0, "带横线手机号不能当金额"),
    ("订单号202611250001，金额50", 50.0, "订单号不能当金额"),
    ("房间1203，房租2500", 2500.0, "房间号不能当金额"),
    ("1,000元房租", 1000.0, "千分位"),
    ("1.5万", 15000.0, "万单位"),
    ("25元×2", 50.0, "数量乘单价"),
    ("3元优惠券后实付25元", 25.0, "优惠券不能当实付"),
    ("原价100，打折后80", 80.0, "原价不能当实付"),
    ("满100减20，实付80", 80.0, "满减条件不能当实付"),
    ("满100减20", None, "没有实付就返回 None"),
    ("奶茶15，用券减3", 12.0, "主价格+优惠要减成实付"),
    ("午饭25，省了5块", 20.0, "省了多少钱也要从主价格里减"),
    ("25元打车，给3元小费", 28.0, "小费是加成：25+3=28，不能静默少记"),
    ("午饭25，打车30", None, "一条消息多笔返回 None"),
    ("午饭25，打车30，一共55", 55.0, "有“一共”就取总额"),
    ("星巴克三十多", None, "中文模糊金额不猜"),
]

DIRECTION_CASES = [
    ("工资5000", 5000.0, "income", "工资是收入"),
    ("本月工资到账5000", 5000.0, "income", "工资到账"),
    ("收入5000", 5000.0, "income", "收入"),
    ("报销200", 200.0, "income", "报销"),
    ("退款30", 30.0, "income", "退款"),
    ("退回押金200", 200.0, "income", "退回押金是收入"),
    ("奖金1000", 1000.0, "income", "奖金"),
    ("利息20", 20.0, "income", "利息"),
    ("收到红包200", 200.0, "income", "收到红包"),
    ("发红包200", 200.0, "expense", "发红包是支出"),
    ("午饭25", 25.0, "expense", "默认支出"),
    ("退款失败，午饭25", 25.0, "expense", "退款失败不能当收入"),
    ("工资条打印，午饭25", 25.0, "expense", "工资条不是一笔收入"),
    ("报销流程说明，午饭25", 25.0, "expense", "报销流程不是一笔收入"),
    ("收到红包200，买咖啡25", 25.0, "expense", "方向跟着选中的金额，不跟全句关键词"),
    ("工资5000，买咖啡25", 25.0, "expense", "有工资也有支出，选中的是咖啡"),
    ("工资减了500，发4500", 4500.0, "income", "工资少发是同一笔收入的调整，不是打折支出"),
    ("工资减了500发4500", 4500.0, "income", "没有逗号分隔时，修饰数字+收入词同样认收入"),
]


def test_salary_deduction_is_income_not_discount():
    """「工资减了500，发4500」：实发 4500 一分不能减，也不能留优惠备注。"""
    record = parse_record("工资减了500，发4500")
    assert record["direction"] == "income"
    assert record["amount"] == 4500.0
    assert not (record["note"] and "减" in record["note"]), "收入调整不能写成优惠减法备注"
    assert record["missing_fields"] == []


def test_modifier_amount_without_income_keyword_stays_expense():
    """守卫：同样是『主金额+修饰数字』，没有收入词时仍是支出，优惠减法照做。"""
    record = parse_record("午饭25，省了5块")
    assert record["direction"] == "expense"
    assert record["amount"] == 20.0


@pytest.mark.parametrize("text,expected_amount,expected_category,note", BASIC_CASES)
def test_basic(text, expected_amount, expected_category, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"
    assert record["category"] == expected_category, (
        f"{note}：期望 {expected_category}，实际 {record['category']}"
    )


@pytest.mark.parametrize("text,expected_amount,note", AMOUNT_CASES)
def test_amount_edge(text, expected_amount, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"


@pytest.mark.parametrize("text,expected_amount,expected_direction,note", DIRECTION_CASES)
def test_direction(text, expected_amount, expected_direction, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"
    assert record["direction"] == expected_direction, (
        f"{note}：期望 {expected_direction}，实际 {record['direction']}"
    )


@pytest.mark.parametrize("text", ["午饭25", "发工资8000", "星巴克三十多"])
def test_return_structure(text):
    """不管走哪条路，9 个字段一个都不能少——页面只认这一套。"""
    record = parse_record(text)
    missing = [f for f in FIELDS if f not in record]
    assert not missing, f"{text} 缺字段：{missing}"


def test_missing_amount_recorded():
    """金额抓不到时，必须写进 missing_fields，页面据此让用户补。"""
    record = parse_record("星巴克三十多")
    assert record["amount"] is None
    assert "amount" in record["missing_fields"]


# 日期解析：(输入, 期望 occurred_at 的日期部分, 期望金额, 说明)
DATE_CASES = [
    ("2026-11-25 午饭25", "2026-11-25", 25.0, "完整数字日期（横杠）"),
    ("2026/11/25 午饭25", "2026-11-25", 25.0, "完整数字日期（斜杠）"),
    ("2026.11.25 午饭25", "2026-11-25", 25.0, "完整数字日期（点号）"),
    ("11-25 午饭25", f"{_THIS_YEAR}-11-25", 25.0, "短数字日期，年份取今年"),
    ("11/25 午饭25", f"{_THIS_YEAR}-11-25", 25.0, "短数字日期（斜杠）"),
    ("11月20号充话费50", f"{_THIS_YEAR}-11-20", 50.0, "中文日期回归保护"),
    ("2026-11-25 12:30 午饭25", "2026-11-25", 25.0, "带时间的数字日期，金额不被误抓"),
    ("2026-13-40 午饭25", _TODAY_STR, 25.0, "非法数字日期回退今天"),
    ("昨天打车32", _YESTERDAY_STR, 32.0, "相对日期回归保护"),
    ("电话138-0013-8000，话费50", _TODAY_STR, 50.0, "带横线手机号不能误判成日期"),
]


@pytest.mark.parametrize("text,expected_date,expected_amount,note", DATE_CASES)
def test_date_parsing(text, expected_date, expected_amount, note):
    record = parse_record(text)
    assert record["occurred_at"].startswith(expected_date + " "), (
        f"{note}：期望日期 {expected_date}，实际 {record['occurred_at']}"
    )
    assert record["amount"] == expected_amount, f"{note}：金额期望 {expected_amount}，实际 {record['amount']}"


# 优惠处理：(输入, 期望金额, 期望 note 是否留痕, 是否进 missing_fields)
DISCOUNT_CASES = [
    ("奶茶15，用券减3", 12.0, True, False, "用券减3：15-3=12 并留痕"),
    ("午饭25，省了5块", 20.0, True, False, "省了5块：25-5=20"),
    ("满100减20", None, False, True, "只有满减门槛没有实付：None 走人工确认"),
    ("满100减20，实付80", 80.0, False, False, "有实付线索：以实付为准不做减法"),
    ("3元优惠券后实付25元", 25.0, False, False, "券面额+实付回归保护"),
    ("25元打车，给3元小费", 28.0, True, False, "小费是加成：25+3=28 并留痕"),
    ("原价100，打折后80", 80.0, False, False, "打折后金额就是实付"),
    ("午饭10，立减10", None, False, True, "实付<=0 不猜，置 None 走人工确认"),
]


@pytest.mark.parametrize("text,expected_amount,expect_note,expect_missing,note", DISCOUNT_CASES)
def test_discount_handling(text, expected_amount, expect_note, expect_missing, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"
    if expect_note:
        assert record["note"], f"{note}：优惠应在 note 留痕"
    if expect_missing:
        assert "amount" in record["missing_fields"], f"{note}：应进 missing_fields 提示人工确认"


# 小费/加成处理：(输入, 期望金额, 说明)。优惠是减法、小费是加法，两个方向都不能静默记错
TIP_CASES = [
    ("25元打车，给3元小费", 28.0, "『给N元小费』后置写法：25+3"),
    ("打车25，小费3元", 28.0, "『小费N元』前置写法：25+3"),
    ("25元打车，给3块钱小费", 28.0, "块钱单位也要认"),
    ("酒店房费300，给20元小费", 320.0, "大额主价+小费：300+20"),
]


@pytest.mark.parametrize("text,expected_amount,note", TIP_CASES)
def test_tip_handling(text, expected_amount, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"
    assert record["note"] and "小费" in record["note"], f"{note}：小费必须在 note 留痕"
    assert "amount" not in record["missing_fields"]


def test_tip_and_discount_chain():
    """优惠与小费同时出现：先减后加，备注两段都留痕。"""
    record = parse_record("奶茶15，用券减3，给2元小费")
    assert record["amount"] == 14.0  # 15 - 3 + 2
    assert record["note"] and "减3" in record["note"] and "小费" in record["note"]


# 小费歧义边界：拿不准就只记主价格，绝不能静默记错
TIP_EDGE_CASES = [
    ("打车25，小费3元，又给2元小费", 25.0, "两处小费不猜加成，主价格 25 不能被小费数字顶替"),
    ("房费200，小费10%", 200.0, "百分比小费不支持：不能把 10% 当成 10 元加成"),
    ("房费100，小费10%", 100.0, "百分比数值巧合等于金额时也不许加成"),
]


@pytest.mark.parametrize("text,expected_amount,note", TIP_EDGE_CASES)
def test_tip_ambiguous_not_silently_wrong(text, expected_amount, note):
    record = parse_record(text)
    assert record["amount"] == expected_amount, f"{note}：期望 {expected_amount}，实际 {record['amount']}"
    assert not (record["note"] and "小费" in record["note"]), "未采用的小费线索不能写进备注伪造留痕"


def test_income_direction_skips_tip_and_discount():
    """收入方向不做优惠减法/小费加法，与 parser 规则兜底层口径一致。"""
    tip_income = parse_record("兼职工资500，小费200")
    assert tip_income["direction"] == "income"
    assert tip_income["amount"] == 500.0, "收入里的小费不能加成"
    assert not (tip_income["note"] and "小费" in tip_income["note"])

    refund = parse_record("退款100，减了10块手续费")
    assert refund["direction"] == "income"
    assert refund["amount"] == 100.0, "收入里的『减』不是打折，不能做减法"
    assert not (refund["note"] and "减" in (refund["note"] or ""))
