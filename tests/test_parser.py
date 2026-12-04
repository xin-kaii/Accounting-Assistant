"""B 的 parser / classifier 验收（第 5-6 天）。

原则：不花钱、不碰网络。
- 字段清洗（_normalize_record）是纯函数，直接测
- 真模型路径用 monkeypatch 换掉 client.chat_json
- 降级路径用 monkeypatch 让 client.chat_json 抛 LLMError

运行：
    pytest tests/test_parser.py -v
"""

from __future__ import annotations

from app import config
from app.llm import classifier, client, parser


# ---------- _normalize_record：把模型返回清洗成 9 个字段 ----------

def test_normalize_keeps_valid_record():
    raw = {
        "amount": 25.5,
        "direction": "income",
        "category": "餐饮",
        "subcategory": None,
        "merchant": None,
        "note": None,
        "occurred_at": "2026-11-20 12:00:00",
        "confidence": 0.9,
        "missing_fields": [],
    }
    out = parser._normalize_record(raw)
    assert out["amount"] == 25.5
    assert out["direction"] == "income"
    assert out["category"] == "餐饮"
    assert out["confidence"] == 0.9
    assert out["missing_fields"] == []


def test_normalize_string_amount_and_negative():
    # 模型可能返回字符串金额、或把退款写成负数，这里统一成正值数字
    out = parser._normalize_record({"amount": "-30.5", "direction": "expense"})
    assert out["amount"] == 30.5


def test_normalize_bad_direction_and_category():
    # 非法方向按支出、非法类别按“其他”
    out = parser._normalize_record({"amount": 30, "direction": "退款", "category": "乱写"})
    assert out["direction"] == "expense"
    assert out["category"] == "其他"


def test_normalize_missing_amount_adds_missing_field():
    out = parser._normalize_record({"amount": "abc"})
    assert out["amount"] is None
    assert "amount" in out["missing_fields"]


def test_normalize_clamps_confidence():
    out = parser._normalize_record({"amount": 10, "confidence": 5})
    assert out["confidence"] == 1.0
    out2 = parser._normalize_record({"amount": 10, "confidence": "abc"})
    assert out2["confidence"] == 0.5


# ---------- parse_record：真模型路径 + 降级 ----------

def test_parse_record_real_path_normalizes(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(
        client,
        "chat_json",
        lambda system, user: {
            "amount": "25",
            "direction": "expense",
            "category": "餐饮",
            "confidence": "0.9",
            "missing_fields": [],
        },
    )
    out = parser.parse_record("午饭25")
    assert out["amount"] == 25.0
    assert out["category"] == "餐饮"
    assert out["direction"] == "expense"


def test_parse_record_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)

    def boom(system, user):
        raise client.LLMError("网络挂了")

    monkeypatch.setattr(client, "chat_json", boom)
    out = parser.parse_record("午饭25")
    # 真模型失败后降级到 mock，金额/类别仍对
    assert out["amount"] == 25.0
    assert out["category"] == "餐饮"


def test_parse_record_mock_path_when_not_ready(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: False)
    out = parser.parse_record("工资5000")
    assert out["amount"] == 5000.0
    assert out["direction"] == "income"


# ---------- 规则兜底：模型不遵守 prompt 时，日期/优惠由离线规则强制纠偏 ----------

def _stub_model(monkeypatch, raw: dict):
    """模拟一个返回指定（可能是错的）结果的真模型。"""
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(client, "chat_json", lambda system, user: dict(raw))


def test_rule_guarantee_fixes_iso_date_model_missed(monkeypatch):
    # 队长报的 bug：模型把 2026-11-25 漏解析成今天，规则必须强制改回
    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "餐饮",
        "occurred_at": "2026-11-29 00:00:00", "missing_fields": [],
    })
    out = parser.parse_record("2026-11-25 午饭25")
    assert out["occurred_at"].startswith("2026-11-25")
    assert out["amount"] == 25.0


def test_rule_guarantee_fixes_chinese_and_short_date(monkeypatch):
    _stub_model(monkeypatch, {
        "amount": 50, "direction": "expense", "category": "通讯",
        "occurred_at": "2026-11-29 00:00:00", "missing_fields": [],
    })
    out = parser.parse_record("11月20号充话费50")
    assert out["occurred_at"].startswith("2026-11-20")

    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "餐饮",
        "occurred_at": "2026-11-29 00:00:00", "missing_fields": [],
    })
    out2 = parser.parse_record("11/20 午饭25")
    assert out2["occurred_at"].startswith("2026-11-20")


def test_rule_guarantee_fixes_coupon_original_price(monkeypatch):
    # 队长报的 bug：模型只记原价 15，规则必须改成实付 12 并留痕
    _stub_model(monkeypatch, {
        "amount": 15, "direction": "expense", "category": "餐饮",
        "note": None, "missing_fields": [],
    })
    out = parser.parse_record("奶茶15，用券减3")
    assert out["amount"] == 12.0
    assert "减3" in (out["note"] or "")
    assert "amount" not in out["missing_fields"]


def test_rule_guarantee_idempotent_when_model_already_correct(monkeypatch):
    # 模型已经算对实付 12，规则再算一遍也是 12，不能二次扣减
    _stub_model(monkeypatch, {
        "amount": 12, "direction": "expense", "category": "餐饮",
        "note": "券后价", "missing_fields": [],
    })
    out = parser.parse_record("奶茶15，用券减3")
    assert out["amount"] == 12.0


def test_rule_guarantee_manjian_without_base_forces_none(monkeypatch):
    # 满减无主价：模型若错给 100，规则置 None 走人工，不静默记错
    _stub_model(monkeypatch, {
        "amount": 100, "direction": "expense", "category": "餐饮",
        "missing_fields": [],
    })
    out = parser.parse_record("满100减20")
    assert out["amount"] is None
    assert "amount" in out["missing_fields"]


def test_rule_guarantee_keeps_model_date_without_cue(monkeypatch):
    # 规则看不懂的"周五"，保留模型给的日期，不覆盖成今天
    _stub_model(monkeypatch, {
        "amount": 30, "direction": "expense", "category": "餐饮",
        "occurred_at": "2026-11-27 19:00:00", "missing_fields": [],
    })
    out = parser.parse_record("周五聚餐30")
    assert out["occurred_at"].startswith("2026-11-27")


def test_rule_guarantee_skips_discount_for_income(monkeypatch):
    # 收入句子里的"减"不是打折，不能拿模型的金额再减一遍
    _stub_model(monkeypatch, {
        "amount": 4500, "direction": "income", "category": "其他",
        "missing_fields": [],
    })
    out = parser.parse_record("工资减了500，发4500")
    assert out["amount"] == 4500.0
    assert out["direction"] == "income"


def test_rule_guarantee_paid_cue_not_subtracted(monkeypatch):
    # 已有"实付"字样时模型给的就是实付，规则不做减法
    _stub_model(monkeypatch, {
        "amount": 12, "direction": "expense", "category": "餐饮",
        "missing_fields": [],
    })
    out = parser.parse_record("用券减3，实付12")
    assert out["amount"] == 12.0


def test_rule_guarantee_fixes_tip_ignored_by_model(monkeypatch):
    # 队长报的 bug：模型只记原价 25，忽略 3 元小费，规则必须加成到 28 并留痕
    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "交通",
        "note": None, "missing_fields": [],
    })
    out = parser.parse_record("25元打车，给3元小费")
    assert out["amount"] == 28.0
    assert "小费" in (out["note"] or "")


def test_rule_guarantee_tip_idempotent_when_model_correct(monkeypatch):
    # 模型已经算对 28，规则再算一遍也是 28，不能重复加
    _stub_model(monkeypatch, {
        "amount": 28, "direction": "expense", "category": "交通",
        "note": "含小费", "missing_fields": [],
    })
    out = parser.parse_record("25元打车，给3元小费")
    assert out["amount"] == 28.0


def test_rule_guarantee_skips_tip_for_income(monkeypatch):
    # 收入方向不做小费加成
    _stub_model(monkeypatch, {
        "amount": 500, "direction": "income", "category": "其他",
        "missing_fields": [],
    })
    out = parser.parse_record("收到小费500")
    assert out["amount"] == 500.0
    assert out["direction"] == "income"


def test_rule_guarantee_multi_tip_keeps_base_amount(monkeypatch):
    # 两处小费：规则不猜加成，但主价格 25 必须保住，不能被小费数字顶替
    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "交通",
        "missing_fields": [],
    })
    out = parser.parse_record("打车25，小费3元，又给2元小费")
    assert out["amount"] == 25.0
    assert "小费" not in (out["note"] or "")


def test_rule_guarantee_percent_tip_not_treated_as_yuan(monkeypatch):
    # 百分比小费不支持：不能把 10% 当 10 元加成，保留模型给的主价格
    _stub_model(monkeypatch, {
        "amount": 200, "direction": "expense", "category": "居住",
        "missing_fields": [],
    })
    out = parser.parse_record("房费200，小费10%")
    assert out["amount"] == 200.0
    assert "小费" not in (out["note"] or "")


def test_rule_guarantee_flips_expense_to_income_for_salary_deduction(monkeypatch):
    # 模型把「工资减了500，发4500」误判成支出并准备做减法时，规则层必须翻回收入、保住 4500
    _stub_model(monkeypatch, {
        "amount": 4500, "direction": "expense", "category": "其他",
        "missing_fields": [],
    })
    out = parser.parse_record("工资减了500，发4500")
    assert out["direction"] == "income"
    assert out["amount"] == 4500.0
    assert "减" not in (out["note"] or "")


def test_rule_guarantee_keeps_expense_when_two_independent_amounts(monkeypatch):
    # 守卫：两笔交易句（5000 是独立可用金额）规则不翻转，咖啡 25 仍是支出
    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "餐饮",
        "missing_fields": [],
    })
    out = parser.parse_record("工资5000，买咖啡25")
    assert out["direction"] == "expense"
    assert out["amount"] == 25.0


def test_rule_guarantee_keeps_expense_when_income_word_unrelated(monkeypatch):
    # 守卫：收入词说的是工资条、句中再无其他数字时，不能翻成收入
    _stub_model(monkeypatch, {
        "amount": 25, "direction": "expense", "category": "餐饮",
        "missing_fields": [],
    })
    out = parser.parse_record("工资条打印，午饭25")
    assert out["direction"] == "expense"
    assert out["amount"] == 25.0


# ---------- classifier：真模型路径 + 降级 ----------

def test_classify_mock_path(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: False)
    assert classifier.classify("星巴克") == ("餐饮", 0.7)
    assert classifier.classify("打车") == ("交通", 0.7)
    assert classifier.classify("不知道") == ("其他", 0.3)


def test_classify_real_path(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(
        client,
        "chat_json",
        lambda system, user: {"category": "购物", "confidence": 0.95},
    )
    assert classifier.classify("优衣库") == ("购物", 0.95)


def test_classify_real_path_bad_category(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)
    monkeypatch.setattr(
        client,
        "chat_json",
        lambda system, user: {"category": "乱写", "confidence": 0.9},
    )
    cat, _ = classifier.classify("x")
    assert cat == "其他"


def test_classify_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(config, "llm_ready", lambda: True)

    def boom(system, user):
        raise client.LLMError("挂了")

    monkeypatch.setattr(client, "chat_json", boom)
    assert classifier.classify("打车") == ("交通", 0.7)


# ---------- 加分项「越记越准」：修正记录拼成 few-shot ----------

def test_fewshot_空表返回空串(db):
    from app.llm import prompts
    assert prompts.fewshot_block() == ""


def test_fewshot_有修正时拼进原话和字段(db):
    from app.llm import prompts
    from app.services.ledger import record_correction

    record_correction("塔斯汀25", {"category": "其他"}, {"category": "餐饮"})

    block = prompts.fewshot_block()
    assert "塔斯汀25" in block
    assert "其他" in block and "餐饮" in block
    # 中文不转义，prompt 里直接是中文
    assert "\\u" not in block


def test_fewshot_最多取5条(db):
    from app.llm import prompts
    from app.services.ledger import record_correction

    for i in range(8):
        record_correction(f"第{i}句", {"category": "其他"}, {"category": "餐饮"})

    block = prompts.fewshot_block()
    assert block.count("用户：") == 5


def test_fewshot_取不到数据时降级成空串(monkeypatch):
    """库没初始化 / 查询报错都不能让主链路挂掉，只能少了个例子。"""
    from app.llm import prompts

    def boom(limit):
        raise RuntimeError("库没建好")

    monkeypatch.setattr("app.services.ledger.list_corrections", boom)
    assert prompts.fewshot_block() == ""


def test_parse_record_把fewshot拼到system_prompt后面(monkeypatch, db):
    """真模型路径：确认拼接真的发生在调用处，而不是只写了个函数没人用。"""
    from app.llm import prompts
    from app.services.ledger import record_correction

    record_correction("塔斯汀25", {"category": "其他"}, {"category": "餐饮"})
    monkeypatch.setattr(config, "llm_ready", lambda: True)

    seen = {}

    def fake_chat_json(system, user, **kwargs):
        seen["system"] = system
        seen["user"] = user
        return {
            "amount": 25.0, "direction": "expense", "category": "餐饮",
            "subcategory": "快餐", "merchant": "塔斯汀", "note": None,
            "occurred_at": "2026-11-20 12:00:00", "confidence": 0.95,
            "missing_fields": [],
        }

    monkeypatch.setattr(client, "chat_json", fake_chat_json)
    parser.parse_record("塔斯汀25")

    assert seen["user"] == "塔斯汀25"
    assert seen["system"].startswith(prompts.SYSTEM_PARSE_RECORD)
    assert "塔斯汀25" in seen["system"]          # 例子确实拼进去了
    assert "用户以前改对过的例子" in seen["system"]


def test_parse_record_没有修正时prompt与原来完全一致(monkeypatch, db):
    """空表时 prompt 必须一个字符都不变，否则等于偷偷改了线上行为。"""
    from app.llm import prompts

    monkeypatch.setattr(config, "llm_ready", lambda: True)
    seen = {}

    def fake_chat_json(system, user, **kwargs):
        seen["system"] = system
        return {
            "amount": 25.0, "direction": "expense", "category": "餐饮",
            "subcategory": None, "merchant": None, "note": None,
            "occurred_at": "2026-11-20 12:00:00", "confidence": 0.9,
            "missing_fields": [],
        }

    monkeypatch.setattr(client, "chat_json", fake_chat_json)
    parser.parse_record("午饭 25")

    assert seen["system"] == prompts.SYSTEM_PARSE_RECORD
