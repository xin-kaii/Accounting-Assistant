"""对话页纯函数测试（Owner: B）

streamlit 的气泡/输入框没有无头测试环境，页面只留薄层，
可测的回复决策（正常问答 / 没听懂 / 数据库异常）都收口在 _reply。
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app import config
from app.services.ledger import add_transaction
from app.ui import page_chat


@pytest.fixture(autouse=True)
def _force_mock_path(monkeypatch):
    """问账意图解析强制离线，测试不花钱不碰网络。"""
    monkeypatch.setattr(config, "llm_ready", lambda: False)


def _expense(date_str: str, amount: float, category: str) -> None:
    add_transaction(
        {
            "occurred_at": f"{date_str} 12:00:00",
            "amount": amount,
            "direction": "expense",
            "category": category,
        }
    )


def test_reply_正常问账回复真实数字(db):
    day = min(8, datetime.now().day)
    today = datetime.now().date().strftime(f"%Y-%m-{day:02d}")
    _expense(today, 25.0, "餐饮")

    reply = page_chat._reply("吃饭花了多少")

    assert "¥25" in reply and "1 笔" in reply


def test_reply_没听懂给友好提示不抛异常(db):
    reply = page_chat._reply("你好呀")
    assert reply == page_chat._FALLBACK_HINT


def test_reply_数据库未初始化给中文指引(db, monkeypatch):
    def _boom(_question):
        raise Exception("no such table: transactions")

    monkeypatch.setattr(page_chat, "answer_query", _boom)
    reply = page_chat._reply("吃饭花了多少")
    assert "数据库还没初始化" in reply


def test_reply_其他异常不崩页面(db, monkeypatch):
    def _boom(_question):
        raise RuntimeError("磁盘满了")

    monkeypatch.setattr(page_chat, "answer_query", _boom)
    reply = page_chat._reply("吃饭花了多少")
    assert "RuntimeError" in reply
