"""账单列表页（Owner: C｜第 5-6 天，12/3 补改/删与来源筛选）

直接调 A 的 list_transactions / update_transaction / delete_transaction。

五件事：
    1. 筛选：时间范围（本月 / 上月 / 近 3 个月 / 自定义）、类别、收支、来源
    2. 按天分组，每天显示小计
    3. 顶部汇总：笔数 / 支出合计 / 收入合计
    4. 空数据时给一句"去记账页试试"，不要白屏
    5. 改一笔 / 删一笔（A 的 update / delete 已接通）

⚠️ 表格用 Markdown 手写，不用 st.dataframe：
   st.dataframe 要 import pandas，而这台机器上 numpy.random 的 DLL 被应用控制策略拦了，
   pandas 一 import 就崩（详见 docs/03 问题 9）。等环境修好再换回 st.dataframe。
"""

from __future__ import annotations

import calendar
from datetime import date, datetime

import streamlit as st

from app.constants import CATEGORIES, DEFAULT_CATEGORY, DIRECTION_EXPENSE, DIRECTION_INCOME
from app.db.conn import DATETIME_FMT

try:  # A 的查询与改删
    from app.services.ledger import delete_transaction as _delete_from_a
    from app.services.ledger import list_transactions as _list_transactions_from_a
    from app.services.ledger import update_transaction as _update_from_a
except Exception:  # pragma: no cover
    _list_transactions_from_a = None
    _update_from_a = None
    _delete_from_a = None

try:  # C 的修正记录（"越记越准"）
    from app.services.corrections import count as _corrections_count
except Exception:  # pragma: no cover
    _corrections_count = None

_DIRECTION_LABELS = {DIRECTION_EXPENSE: "支出", DIRECTION_INCOME: "收入"}
_SOURCE_LABELS = {"text": "文字", "receipt": "小票", "manual": "手动"}
_SOURCE_CHOICES = {"文字": "text", "小票": "receipt", "手动": "manual"}
_ALL = "全部"


def _shift_month(day: date, months: int) -> date:
    year, month = day.year, day.month + months
    while month <= 0:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return date(year, month, 1)


def _month_bounds(day: date) -> tuple[str, str]:
    """这个月 1 号到月底，返回 'YYYY-MM-DD'。"""
    start = day.replace(day=1)
    end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return start.isoformat(), end.isoformat()


def _range_for(picked: str, today: date,
               custom_start: date | None = None, custom_end: date | None = None) -> tuple[str, str]:
    """把下拉选的时间范围转成 A 要的 start/end（闭区间）。"""
    if picked == "本月":
        return _month_bounds(today)
    if picked == "上月":
        # 注意：_shift_month 返回的是那个月的 1 号，直接取它的月底才是"上月"
        return _month_bounds(_shift_month(today, -1))
    if picked == "近3个月":
        return _shift_month(today, -2).isoformat(), today.isoformat()
    start = custom_start or _shift_month(today, -1)
    end = custom_end or today
    if start > end:   # 用户把日期点反了，别让查询返回空
        start, end = end, start
    return start.isoformat(), end.isoformat()


def _fetch(start: str, end: str, category: str | None, direction: str | None) -> list[dict]:
    """调 A 的查询。返回 [] 表示没数据，抛异常由调用方处理。"""
    if _list_transactions_from_a is None:
        raise NotImplementedError
    return _list_transactions_from_a(
        start=start, end=end, category=category, direction=direction, limit=500
    )


def _group_by_day(rows: list[dict]) -> dict[str, list[dict]]:
    """按 occurred_at 的日期分组，保持"最新的在前"的顺序。"""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        day = str(row.get("occurred_at") or "")[:10]
        groups.setdefault(day, []).append(row)
    return groups


def _total(rows: list[dict], direction: str) -> float:
    return sum(float(r.get("amount") or 0) for r in rows if r.get("direction") == direction)


def _filter_by_source(rows: list[dict], source_label: str) -> list[dict]:
    """按来源筛选。

    A 的 list_transactions 没有 source 参数（他的契约里没这一项），
    所以在页面侧过滤——数据量是几百条，够用。
    """
    if source_label == _ALL:
        return rows
    wanted = _SOURCE_CHOICES.get(source_label)
    return [r for r in rows if (r.get("source") or "") == wanted]


def _rows_table(rows: list[dict]) -> str:
    """手写 Markdown 表格（不用 pandas）。"""
    lines = ["| 时间 | 金额 | 类别 | 商户 | 备注 | 来源 |", "| --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        amount = float(row.get("amount") or 0)
        sign = "+" if row.get("direction") == DIRECTION_INCOME else "-"
        lines.append(
            "| {time} | {sign}¥{amount:.2f} | {category} | {merchant} | {note} | {source} |".format(
                time=str(row.get("occurred_at") or "")[11:16],
                sign=sign,
                amount=amount,
                category=row.get("category") or "-",
                merchant=row.get("merchant") or "-",
                note=(row.get("note") or "-").replace("|", "｜"),
                source=_SOURCE_LABELS.get(row.get("source") or "", row.get("source") or "-"),
            )
        )
    return "\n".join(lines)


def render() -> None:
    """渲染账单列表。"""
    st.subheader("账单列表")
    today = date.today()

    col_range, col_category, col_direction = st.columns([2, 2, 2])
    with col_range:
        picked = st.radio("时间范围", ["本月", "上月", "近3个月", "自定义"],
                          horizontal=True, key="bills_range")
    with col_category:
        category = st.selectbox("类别", [_ALL, *CATEGORIES], key="bills_category")
    with col_direction:
        direction_label = st.radio("收支", [_ALL, "支出", "收入"],
                                   horizontal=True, key="bills_direction")

    source_label = st.radio("来源", [_ALL, "文字", "小票", "手动"],
                            horizontal=True, key="bills_source")

    custom_start = custom_end = None
    if picked == "自定义":
        c1, c2 = st.columns(2)
        custom_start = c1.date_input("开始日期", value=_shift_month(today, -1), key="bills_start")
        custom_end = c2.date_input("结束日期", value=today, key="bills_end")

    start, end = _range_for(picked, today, custom_start, custom_end)
    category_value = None if category == _ALL else category
    direction_value = {"支出": DIRECTION_EXPENSE, "收入": DIRECTION_INCOME}.get(direction_label)

    try:
        rows = _fetch(start, end, category_value, direction_value)
    except NotImplementedError:
        st.warning("A 的 `list_transactions()` 还没接通，账单页暂时查不到数据。"
                   "等他那边合并之后，这里会自动有数据，不用改页面。")
        st.caption(f"当前查询区间：{start} ~ {end}")
        return
    except Exception as exc:  # noqa: BLE001 - 数据库坏了也不能让页面崩
        if "no such table" in str(exc):
            st.error("数据库还没初始化：先在项目根目录跑 "
                     "`python -c \"from app.db.conn import init_db; init_db()\"`")
        else:
            st.error(f"查询失败（{type(exc).__name__}: {exc}）")
        return

    rows = _filter_by_source(rows, source_label)
    st.caption(f"查询区间：{start} ~ {end} ｜ 来源：{source_label} ｜ 共 {len(rows)} 笔")

    if not rows:
        st.info("这个条件下还没有账单。去 **✍️ 记账** 页记一笔试试。")
        return

    expense, income = _total(rows, DIRECTION_EXPENSE), _total(rows, DIRECTION_INCOME)
    m1, m2, m3 = st.columns(3)
    m1.metric("笔数", len(rows))
    m2.metric("支出合计", f"¥{expense:.2f}")
    m3.metric("收入合计", f"¥{income:.2f}")

    st.divider()

    with st.expander("✏️ 改一笔 / 删一笔", expanded=False):
        if _update_from_a is None or _delete_from_a is None:
            st.warning("A 的 update / delete 还没接通，这里暂时不能改删。")
        else:
            labels = [
                f"#{r['id']} · {str(r.get('occurred_at'))[:16]} · "
                f"{r.get('category') or '-'} · ¥{float(r.get('amount') or 0):.2f}"
                for r in rows
            ]
            picked_label = st.selectbox("选择要操作的账单", labels, key="bills_edit_pick")
            row = rows[labels.index(picked_label)]
            rid = int(row["id"])

            # 换了一笔才重新灌初值；同一笔重跑不能覆盖用户正在改的内容
            if st.session_state.get("bills_edit_id") != rid:
                st.session_state["bills_edit_id"] = rid
                st.session_state[f"bills_e_{rid}_amount"] = float(row.get("amount") or 0)
                st.session_state[f"bills_e_{rid}_category"] = (
                    row.get("category") if row.get("category") in CATEGORIES else DEFAULT_CATEGORY
                )
                st.session_state[f"bills_e_{rid}_direction"] = (
                    row.get("direction")
                    if row.get("direction") in (DIRECTION_EXPENSE, DIRECTION_INCOME)
                    else DIRECTION_EXPENSE
                )
                moment = datetime.strptime(str(row.get("occurred_at")), DATETIME_FMT)
                st.session_state[f"bills_e_{rid}_date"] = moment.date()
                st.session_state[f"bills_e_{rid}_time"] = moment.time()
                st.session_state[f"bills_e_{rid}_merchant"] = row.get("merchant") or ""
                st.session_state[f"bills_e_{rid}_note"] = row.get("note") or ""

            e1, e2, e3 = st.columns(3)
            amount = e1.number_input(
                "金额（元）", min_value=0.01, step=1.0, format="%.2f",
                key=f"bills_e_{rid}_amount",
            )
            category = e2.selectbox("类别", list(CATEGORIES), key=f"bills_e_{rid}_category")
            direction = e3.radio(
                "收支", [DIRECTION_EXPENSE, DIRECTION_INCOME],
                format_func=lambda d: _DIRECTION_LABELS[d],
                horizontal=True, key=f"bills_e_{rid}_direction",
            )

            e4, e5, e6 = st.columns(3)
            day = e4.date_input("日期", key=f"bills_e_{rid}_date")
            clock = e5.time_input("时间", step=60, key=f"bills_e_{rid}_time")
            merchant = e6.text_input("商户（可空）", key=f"bills_e_{rid}_merchant")
            note = st.text_input("备注（可空）", key=f"bills_e_{rid}_note")

            confirm = st.checkbox("我确认要删除这笔（不可恢复）", key=f"bills_e_{rid}_confirm")
            b1, b2, _ = st.columns([1, 1, 2])
            if b1.button("💾 保存修改", type="primary", key=f"bills_e_{rid}_save"):
                try:
                    saved = _update_from_a(
                        rid,
                        amount=amount,
                        category=category,
                        direction=direction,
                        occurred_at=f"{day.isoformat()} {clock.strftime('%H:%M:%S')}",
                        merchant=(merchant or "").strip() or None,
                        note=(note or "").strip() or None,
                    )
                except ValueError as exc:
                    st.error(f"保存失败：{exc}")
                else:
                    st.success(f"已保存 #{rid}" if saved else f"#{rid} 不存在（可能已被删）")
                    st.session_state.pop("bills_edit_id", None)
                    st.rerun()

            if b2.button("🗑 删除", disabled=not confirm, key=f"bills_e_{rid}_delete"):
                removed = _delete_from_a(rid)
                st.success(f"已删除 #{rid}" if removed else f"#{rid} 不存在")
                st.session_state.pop("bills_edit_id", None)
                st.rerun()

    for day, day_rows in _group_by_day(rows).items():
        day_expense, day_income = _total(day_rows, DIRECTION_EXPENSE), _total(day_rows, DIRECTION_INCOME)
        subtitle = f"支出 ¥{day_expense:.2f}"
        if day_income:
            subtitle += f" · 收入 ¥{day_income:.2f}"
        st.markdown(f"**{day}**　{subtitle}　（{len(day_rows)} 笔）")
        st.markdown(_rows_table(day_rows))
        st.write("")

    st.caption("改 / 删：展开上面的「✏️ 改一笔 / 删一笔」。删除不可恢复，所以要先勾确认。")

    # 让"越记越准"看得见：你在记账页改过几次 AI 的结果，这里就有几个数字
    if _corrections_count is not None:
        try:
            saved_corrections = _corrections_count()
        except Exception:  # pragma: no cover
            saved_corrections = 0
        if saved_corrections:
            st.caption(f"已记录 {saved_corrections} 条人工修正（AI 改错的地方，留着给解析器当例子）")
