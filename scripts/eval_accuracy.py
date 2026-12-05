"""20 条评测集：跑一遍解析，按 金额 / 类别 / 收支 / 日期 四个维度打分。

用法：
    python scripts/eval_accuracy.py                 # 离线规则（不联网、不花钱）
    python scripts/eval_accuracy.py --live          # 真模型（需要 .env 里有 Key）
    python scripts/eval_accuracy.py --out report.md # 报告写到文件

设计原则：
- 不挑好过的句子。10 条常规 + 4 条相对日期 + 6 条已知边界，边界那条本来就
  不指望全过，如实统计——只挑能过的句子刷到 20/20 没有意义。
- 日期用「相对今天第几天」比对，不写死绝对日期，避免换一天跑就全错。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CASES = ROOT / "tests" / "eval_cases.json"
DIMS = ("amount", "category", "direction", "date")


def _load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))


def _check(got: dict, exp: dict) -> dict[str, bool | None]:
    """逐维度比对。expect 里没写的维度记为 None（不参与统计）。"""
    res: dict[str, bool | None] = {}

    if "amount" in exp:
        g, e = got.get("amount"), exp["amount"]
        if e is None:
            res["amount"] = g is None
        elif g is None:
            res["amount"] = False
        else:
            res["amount"] = abs(float(g) - float(e)) < 0.005
    else:
        res["amount"] = None

    for dim in ("category", "direction"):
        if dim in exp:
            res[dim] = got.get(dim) == exp[dim]
        else:
            res[dim] = None

    if "day_offset" in exp:
        at = got.get("occurred_at") or ""
        want = date.today() + timedelta(days=exp["day_offset"])
        try:
            res["date"] = datetime.fromisoformat(str(at)).date() == want
        except ValueError:
            res["date"] = False
    else:
        res["date"] = None

    return res


def _mark(ok: bool | None) -> str:
    return "—" if ok is None else ("✅" if ok else "❌")


def main() -> int:
    ap = argparse.ArgumentParser(description="跑 20 条评测集，输出准确率表")
    ap.add_argument("--live", action="store_true", help="用真模型（需要 .env 里的 Key）")
    ap.add_argument("--out", default="", help="把 Markdown 报告写到这个文件")
    args = ap.parse_args()

    if not args.live:
        # 离线：强制走规则，绝不联网
        os.environ["USE_MOCK_LLM"] = "true"
        os.environ["LLM_API_KEY"] = ""
        os.environ["VLM_API_KEY"] = ""

    from app.config import llm_ready
    from app.llm.parser import parse_record

    mode = "真模型" if (args.live and llm_ready()) else "离线规则"
    if args.live and not llm_ready():
        print("⚠️ --live 但没配 Key，自动按离线规则跑\n")

    cases = _load_cases()
    rows: list[tuple[dict, dict, dict]] = []
    for c in cases:
        got = parse_record(c["text"])
        rows.append((c, got, _check(got, c["expect"])))

    # ---- 汇总 ----
    by_kind: dict[str, list[dict[str, bool | None]]] = {}
    dim_pass = {d: 0 for d in DIMS}
    dim_total = {d: 0 for d in DIMS}
    all_pass = 0
    scored = 0

    for c, _got, res in rows:
        by_kind.setdefault(c["kind"], []).append(res)
        counted = [v for v in res.values() if v is not None]
        if counted:
            scored += 1
            if all(counted):
                all_pass += 1
        for d in DIMS:
            if res[d] is not None:
                dim_total[d] += 1
                if res[d]:
                    dim_pass[d] += 1

    # ---- 输出 ----
    out: list[str] = []
    out.append(f"## 20 条评测集 · {mode}\n")
    out.append(f"**整体：{all_pass}/{scored} 条全对**（{all_pass / scored:.0%}）\n")
    out.append("\n按维度：\n\n| 维度 | 通过 | 准确率 |\n|---|---|---|\n")
    labels = {"amount": "金额", "category": "类别", "direction": "收支", "date": "日期"}
    for d in DIMS:
        if dim_total[d]:
            out.append(f"| {labels[d]} | {dim_pass[d]}/{dim_total[d]} | {dim_pass[d] / dim_total[d]:.0%} |\n")
    out.append("\n按类型：\n\n| 类型 | 条数 | 全对 |\n|---|---|---|\n")
    kinds = {"basic": "常规单笔", "time": "相对日期", "edge": "已知边界"}
    for k, lst in by_kind.items():
        ok = sum(1 for r in lst if all(v for v in r.values() if v is not None))
        out.append(f"| {kinds.get(k, k)} | {len(lst)} | {ok} |\n")

    out.append("\n明细：\n\n| # | 原话 | 金额 | 类别 | 收支 | 日期 | 解析结果 |\n|---|---|---|---|---|---|---|\n")
    for c, got, res in rows:
        amt = "空" if got.get("amount") is None else f"{float(got['amount']):g}"
        at = str(got.get("occurred_at") or "")[:10]
        out.append(
            f"| {c['id']} | {c['text']} | {_mark(res['amount'])} | {_mark(res['category'])} "
            f"| {_mark(res['direction'])} | {_mark(res['date'])} | {amt} / {got.get('category') or '-'} / {at} |\n"
        )

    fails = [(c, got) for c, got, res in rows if any(v is False for v in res.values())]
    if fails:
        out.append("\n没过的几条（如实记录）：\n\n")
        for c, got in fails:
            note = c.get("note", "")
            out.append(f"- `{c['text']}` → 金额 {got.get('amount')}、类别 {got.get('category')}、"
                       f"日期 {str(got.get('occurred_at') or '')[:10]}"
                       + (f"（{note}）" if note else "") + "\n")

    report = "".join(out)
    print(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"\n报告已写入 {args.out}")
    return 0 if all_pass == scored else 0


if __name__ == "__main__":
    raise SystemExit(main())
