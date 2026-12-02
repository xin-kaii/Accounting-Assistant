"""对话页 / 自然语言查账（Owner: B｜第 9-10 天｜数据对接：B）

分工边界：
    - 消息气泡、输入框、历史记录 = B
    - 问题怎么解析成查询条件、结果怎么组织成一句话 = B（answer_query）
    - 数字本身来自 A 的 SQL（get_stats / list_transactions），不许由模型生成
      这一点答辩会问，answer_query 的单测已锁死数字来源

页面保持薄层：只负责收发消息和兜底提示，业务判断全在 query_parser。
"""

from __future__ import annotations

import streamlit as st

from app.llm.query_parser import answer_query

# 演示友好：评审现场可以直接点的示例问题
_EXAMPLE_QUESTIONS = [
    "上个月吃饭花了多少",
    "这个月哪类花得最多",
    "这个月记了几笔",
]
_HISTORY_KEY = "chat_msgs"
# parse_query 听不懂时抛 ValueError，页面统一给这句，不把异常甩给用户
_FALLBACK_HINT = "没太听懂这个问法，试试『上个月吃饭花了多少』『这个月哪类花得最多』『这个月记了几笔』。"


def _reply(question: str) -> str:
    """纯函数：一句问题 -> 回复文本。异常兜底也收口在这里，方便单测。"""
    try:
        return answer_query(question)
    except ValueError:
        # 问句不在支持范围：给提示，不崩
        return _FALLBACK_HINT
    except Exception as exc:  # noqa: BLE001 - 数据库没初始化等环境问题，页面不能崩
        if "no such table" in str(exc):
            return "数据库还没初始化：刷新一下页面让系统自动建表，或在项目根目录跑 init_db。"
        return f"查询出了点问题（{type(exc).__name__}），换个问法或稍后再试。"


def _ask(question: str) -> None:
    """跑一轮问答并写进历史。

    session_state 里只存问答文本，账单数据一律落库、不进 session_state。

    加 loading 提示的原因：answer_query 走真模型时是 3-7 秒（parse_query 要
    调一次 chat_json），这段时间 Streamlit 整页静止，用户会以为点击没生效。
    """
    history = st.session_state.setdefault(_HISTORY_KEY, [])
    history.append({"role": "user", "content": question})
    with st.spinner("正在查账…（走真模型约 3-7 秒，离线规则基本瞬间）"):
        reply = _reply(question)
    history.append({"role": "assistant", "content": reply})


def render() -> None:
    """渲染对话页：示例按钮 + 历史气泡 + 底部输入框。"""
    st.subheader("用一句话问账")
    st.caption("支持花了多少 / 哪类最多 / 记了几笔 / 环比对比；回复里的金额都来自账单统计，不由模型生成。")

    st.session_state.setdefault(_HISTORY_KEY, [])

    # 示例问题按钮：点击等价于手动提问
    cols = st.columns(len(_EXAMPLE_QUESTIONS))
    for col, question in zip(cols, _EXAMPLE_QUESTIONS):
        if col.button(question, key=f"example_{question}", use_container_width=True):
            _ask(question)

    # 历史消息（answer_query 的多行回复用 markdown 硬换行保留排版）
    for msg in st.session_state[_HISTORY_KEY]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"].replace("\n", "  \n"))

    # 底部输入框；空字符串/纯空白不发请求
    question = st.chat_input("例如：上个月吃饭花了多少")
    if question and question.strip():
        _ask(question.strip())
        # 历史气泡在 _ask 之前就画完了，不 rerun 的话这一轮问答要等下次交互才出现，
        # 用户看起来就是"点了没反应"。
        st.rerun()
