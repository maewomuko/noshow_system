"""效能分析：讀 experiments/results_exp1~3.csv 畫圖（不使用 session_state 的系統）。

所有數字都直接來自 CSV；倍數由 CSV 的值相除得到。
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import (ACCENT, CARD, LEVEL_COLOR, LINE, MUTED, ROOT, TEXT, md_inline, section, setup_page, show,  # noqa: E402
                    tech_panel)

setup_page("效能分析", "📈")
st.title("效能分析")
show('<div class="ns-lead">同一份真實資料抽 1,000／10,000／50,000／全部 106,982 筆，'
     '比較「好方法」與「對照組」的<b>比較次數、搬移次數、耗時</b>。</div>')

EXP_DIR = ROOT / "experiments"
FILES = {1: "results_exp1.csv", 2: "results_exp2.csv", 3: "results_exp3.csv"}
data = {i: pd.read_csv(EXP_DIR / f) for i, f in FILES.items() if (EXP_DIR / f).exists()}

if len(data) < 3:
    st.warning("還沒有完整的實驗結果。請在專案資料夾（README.md 所在的資料夾）執行："
               "`python -m experiments.run_all`（約需數分鐘），再重新整理這一頁。")
    if not data:
        st.stop()

LABEL = {
    "linear": "線性搜尋（陣列）", "binary": "二分搜尋（排序陣列）", "bst": "BST",
    "bst_degenerate": "退化 BST（依序插入）", "sorted_array": "排序陣列插入",
    "heap_top_k": "Heap top_k", "sorted": "sorted() 全排序", "rebuild_pop": "重建 heap 再 pop",
    "array": "陣列刪除（搬移）", "bst_linked_list": "BST + Linked List",
    "array_queue": "ArrayQueue（pop(0)）", "linked_queue": "LinkedQueue",
}
GOOD = {"bst", "binary", "heap_top_k", "bst_linked_list", "linked_queue"}
COLOR = {"bst": ACCENT, "heap_top_k": ACCENT, "bst_linked_list": ACCENT, "linked_queue": ACCENT,
         "binary": "#9C8CF0", "linear": MUTED, "sorted": MUTED, "array": MUTED, "array_queue": MUTED,
         "sorted_array": LEVEL_COLOR["黃"], "rebuild_pop": LEVEL_COLOR["黃"],
         "bst_degenerate": LEVEL_COLOR["紅"]}

METRICS = {"平均比較次數": "avg_comparisons", "平均搬移次數": "avg_moves", "平均耗時 (ms)": "avg_ms"}
log_scale = st.checkbox("數值軸取對數（差距太大時才看得出來）", value=True)

# 圖表樣式："bar" = 長條圖（數值 0 也標得出來）；改成 "line" 就換回原本的折線圖（只影響實驗二）
CHART_STYLE = "bar"
# ---- 所有圖表統一規格（實驗一～三共用，數值是像素）----
CHART_HEIGHT = 260        # 直條圖（實驗二）數值軸的高度
HBAR_WIDTH = 440          # 橫條圖（實驗一、三）數值軸的長度
# 資料柱寬度固定（像素），不隨比例尺或圖的大小縮放；三個實驗、所有圖都一樣
BAR_SIZE = 16             # 每根資料柱的寬度
BAR_STEP = 22             # 每根資料柱佔的位置 → 相鄰兩根之間固定空 BAR_STEP − BAR_SIZE = 6 像素
GROUP_GAP = 12            # 不同資料量 n 的兩組之間再多空 12 像素（組間距 = 6 + 12 = 18 像素）
AXIS_LEFT_WIDTH = 90      # 左側軸固定寬度（含刻度字與軸標題），不管標籤是「1」還是「106,982」
AXIS_BOTTOM_HEIGHT = 24   # 底部軸固定高度（只算刻度字；軸標題緊接在下面，不留大空白）
CONCAT_GAP = 40           # 圖與圖之間固定的間隔（實驗二左右排、實驗一三的格狀排版都用這個）
ZERO_BOX_WIDTH = 170      # 實驗二「全部為 0」說明框的寬度（高度同 CHART_HEIGHT）
ZERO_BOX_SMALL = (220, 110)  # 實驗一、三「全部為 0」小說明框的 (寬, 高)
AXIS_LABEL_SIZE = 12      # 刻度字大小
AXIS_TITLE_SIZE = 13      # 軸標題字大小


def _left_axis(**kw):
    """左側軸：固定寬度與字級。"""
    return alt.Axis(minExtent=AXIS_LEFT_WIDTH, maxExtent=AXIS_LEFT_WIDTH, labelFontSize=AXIS_LABEL_SIZE,
                    titleFontSize=AXIS_TITLE_SIZE, titlePadding=10, **kw)


def _bottom_axis(**kw):
    """底部軸：固定高度與字級。"""
    return alt.Axis(minExtent=AXIS_BOTTOM_HEIGHT, maxExtent=AXIS_BOTTOM_HEIGHT, labelFontSize=AXIS_LABEL_SIZE,
                    titleFontSize=AXIS_TITLE_SIZE, titlePadding=10, **kw)


def metric_split(left, right):
    """實驗一、三用：左右兩區，各放一個測項；每區由上往下：小標題＋圖例、三張橫條圖。

    left、right = (df, 小標題, hint)。
    整個區塊合成「一張」Altair 格狀圖（2 欄）：由圖表引擎排版，左右之間、上下之間都固定空
    CONCAT_GAP 像素，不會像 st.columns 那樣圖比欄寬時互相蓋到；align="each" 讓同一列（同一指標）
    左右一定在同一高度，同一欄的圖左邊對齊。
    """
    sides = (left, right)
    cells = [_title_cell(df, subtitle) for df, subtitle, _ in sides]
    notes = []
    for metric in METRICS:
        for df, subtitle, hint in sides:
            chart, zero = hbar_chart(df, f"{metric}　★ 關鍵" if metric == hint else metric, metric)
            cells.append(chart)
            if zero:
                notes.append(f"{subtitle}・{metric}：{'、'.join(zero)} 為 0（圖上標「0」的位置）")
    grid = (alt.concat(*cells, columns=2, spacing=CONCAT_GAP, align="each")
            .resolve_scale(x="independent", y="independent", color="independent")
            .configure_view(stroke=None))                  # 每組不畫外框
    st.altair_chart(grid, width="content")
    for note in notes:
        st.caption(note)


def _text_width(s, size):
    """估計文字寬度（像素）：中文字約 1 個字級寬，英數約 0.6 個字級寬。"""
    return sum(size if ord(c) > 255 else size * 0.6 for c in s)


def _title_cell(df, subtitle):
    """格狀圖最上面一列：測項小標題＋圖例（色塊＋方法名稱），畫成 Altair 圖才能和下面的圖對齊。"""
    rows, x = [], 0
    for m in df["method"].unique():
        rows.append({"x": x, "label": LABEL[m], "color": COLOR[m]})
        x += 14 + _text_width(LABEL[m], AXIS_LABEL_SIZE) + 22   # 色塊＋文字＋項目間距
    legend = pd.DataFrame(rows)
    head = alt.Chart(pd.DataFrame({"_": [0]})).mark_text(
        text=subtitle, fontSize=17, fontWeight="bold", color=TEXT, align="left", baseline="top").encode(
        x=alt.value(0), y=alt.value(0))
    squares = alt.Chart(legend).mark_square(size=110, opacity=1).encode(
        x=alt.X("x:Q", scale=None, axis=None), y=alt.value(40), color=alt.Color("color:N", scale=None))
    labels = alt.Chart(legend).mark_text(align="left", fontSize=AXIS_LABEL_SIZE, color=TEXT).encode(
        x=alt.X("x:Q", scale=None, axis=None), y=alt.value(40), text="label:N",
        xOffset=alt.value(12))
    return alt.layer(head, squares, labels).properties(width=HBAR_WIDTH, height=52)


def _header(title, orient):
    """facet 的分組標籤（資料量 n），字級與軸一致。"""
    return alt.Header(title=title, labelOrient=orient, titleOrient=orient, labelAngle=0,
                      labelFontSize=AXIS_LABEL_SIZE, titleFontSize=AXIS_TITLE_SIZE,
                      labelColor=TEXT, titleColor=MUTED, labelPadding=6,
                      **({"labelAlign": "right", "titleAngle": -90} if orient == "left"
                         else {"labelBaseline": "top"}))   # 底部標籤往下長，才不會壓到柱子


def _band_scale():
    """類別軸不留比例空白：每格剛好 BAR_STEP，柱子固定 BAR_SIZE 置中 → 相鄰間距固定。"""
    return alt.Scale(paddingInner=0, paddingOuter=0)


def _zero_bottom(d):
    """對數軸畫不出 0：柱子從一條固定底線畫起，0 的柱子長度就是 0。回傳 (底線, 數值軸 scale)。"""
    if log_scale:
        bottom = 10 ** math.floor(math.log10(d.loc[d["val"] > 0, "val"].min() / 2))
        return bottom, alt.Scale(type="log", domainMin=bottom)
    return 0, alt.Scale(type="linear")


def hbar_chart(df, title, metric):
    """橫條圖（實驗一、三）：每個資料量 n 一組（由上往下 1,000 → 全部），組內每個方法一根；橫向是數值。

    用 facet 分組、各組的方法軸獨立 → 某個 n 沒測的方法（例如退化 BST 只測到 1 萬筆）不會留空位。
    值為 0 的方法在底線旁標「0」。
    只組出圖、不直接顯示：回傳 (圖, 值為 0 的方法)，由 metric_split 排進格狀圖。
    所有方法都是 0 時（例如 Queue 的比較次數）回傳小的「全部為 0」說明框。
    """
    d = _prepare(df, metric, card=False)
    if d is None:
        return _zero_box(title, metric, *ZERO_BOX_SMALL), []
    zero = sorted(d.loc[d["val"] <= 0, "方法"].unique())
    method_labels = [LABEL[m] for m in df["method"].unique()]
    d["資料量"] = d["n"].map(lambda x: f"{int(x):,}")
    n_order = [f"{int(x):,}" for x in sorted(d["n"].unique())]
    bottom, x_scale = _zero_bottom(d)
    d["bottom"] = bottom
    d["top"] = d["val"].where(d["val"] > 0, bottom)

    base = alt.Chart().encode(
        y=alt.Y("方法:N", sort=method_labels, axis=None, scale=_band_scale()),
        color=alt.Color("方法:N", scale=_color_scale(df), legend=None),
    )
    bars = base.mark_bar(size=BAR_SIZE, cornerRadiusTopRight=2, cornerRadiusBottomRight=2).encode(
        x=alt.X("top:Q", title=metric, scale=x_scale, axis=_bottom_axis(labelFlush=True)),
        x2="bottom:Q", tooltip=_tooltip(metric))
    zeros = base.transform_filter(alt.datum.val <= 0).mark_text(
        text="0", dx=8, align="left", fontSize=12, fontWeight="bold").encode(x="bottom:Q")
    chart = (alt.layer(bars, zeros, data=d)
             .properties(width=HBAR_WIDTH, height=alt.Step(BAR_STEP))
             .facet(row=alt.Row("資料量:O", sort=n_order, header=_header("資料量 n", "left")),
                    spacing=GROUP_GAP)
             .resolve_scale(y="independent")
             .properties(title=title))
    return chart, zero


def metric_row(df, subtitle, hint=None):
    """一個測項一列：平均比較次數／平均搬移次數／平均耗時 三張圖並排，上方共用一個圖例。

    hint：這個測項主要該看哪個指標，該圖標題會加「★ 關鍵」。
    """
    show(f'<div style="font-size:1.05rem;font-weight:700;margin:.8rem 0 .1rem">{subtitle}</div>')
    methods = list(df["method"].unique())
    show('<div class="ns-bar-legend">' + "".join(
        f'<span><span style="color:{COLOR[m]}">■</span> {LABEL[m]}</span>' for m in methods) + "</div>")
    if CHART_STYLE != "bar":
        for col, metric in zip(st.columns(3), METRICS):
            with col:
                _line_chart(df, f"{metric}　★ 關鍵" if metric == hint else metric, metric)
        return

    # 三張直條圖合成「一張」Altair 圖左右排（hconcat）：由圖表引擎自己排版，
    # 圖與圖之間固定空 CONCAT_GAP 像素，不會像 st.columns 那樣圖比欄寬時互相蓋到
    charts, notes = [], []
    for metric in METRICS:
        title = f"{metric}　★ 關鍵" if metric == hint else metric
        chart, zero = bar_chart(df, title, metric)
        charts.append(chart)
        if zero:
            notes.append(f"{metric}：{'、'.join(zero)} 為 0（圖上標「0」的位置）")
    combo = (alt.hconcat(*charts, spacing=CONCAT_GAP)
             .resolve_scale(y="independent")
             .configure_view(stroke=None))                 # 每組不畫外框
    st.altair_chart(combo, width="content")
    for note in notes:
        st.caption(note)


def _prepare(df, metric, card=True):
    """共用前處理；所有方法都是 0 時回傳 None（card=True 時另外顯示 HTML 說明卡片）。"""
    d = df.copy()
    d["方法"] = d["method"].map(LABEL)
    d["val"] = d[METRICS[metric]]
    if (d["val"] <= 0).all():
        if not card:
            return None
        what = metric.replace("平均", "").replace("次數", "")
        show(f'<div class="ns-kpi" style="--accent:{MUTED};margin-top:2rem"><div class="ns-kpi-label">'
             f'{metric}</div><div class="ns-kpi-value">全部為 0</div><div class="ns-kpi-sub">'
             f'這個操作的每個方法都不需要{what}，所以沒有圖。</div></div>')
        return None
    return d


def _color_scale(df):
    methods = list(df["method"].unique())
    return alt.Scale(domain=[LABEL[m] for m in methods], range=[COLOR[m] for m in methods])


def _tooltip(metric):
    return ["方法", alt.Tooltip("n:Q", format=","), alt.Tooltip("runs:Q", title="實際重複次數"),
            alt.Tooltip("val:Q", format=",.4g", title=metric)]


def bar_chart(df, title, metric):
    """直條圖（實驗二）：每個資料量 n 一組（由左往右 1,000 → 全部），組內每個方法一根。

    和橫條圖同一套規格：柱寬 BAR_SIZE、相鄰間距、組間距都是固定像素。值為 0 的方法標「0」。
    只組出圖、不直接顯示：回傳 (圖, 值為 0 的方法)，由 metric_row 把三張圖合在一起。
    所有方法都是 0 時回傳同高度的「全部為 0」說明框，佔位置但不畫柱子。
    """
    d = _prepare(df, metric, card=False)
    if d is None:
        return _zero_box(title, metric), []
    zero = sorted(d.loc[d["val"] <= 0, "方法"].unique())
    method_labels = [LABEL[m] for m in df["method"].unique()]
    d["資料量"] = d["n"].map(lambda x: f"{int(x):,}")
    n_order = [f"{int(x):,}" for x in sorted(d["n"].unique())]
    bottom, y_scale = _zero_bottom(d)
    d["bottom"] = bottom
    d["top"] = d["val"].where(d["val"] > 0, bottom)

    base = alt.Chart().encode(
        x=alt.X("方法:N", sort=method_labels, axis=None, scale=_band_scale()),
        color=alt.Color("方法:N", scale=_color_scale(df), legend=None),
    )
    bars = base.mark_bar(size=BAR_SIZE, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        y=alt.Y("top:Q", title=metric, scale=y_scale, axis=_left_axis()), y2="bottom:Q",
        tooltip=_tooltip(metric))
    zeros = base.transform_filter(alt.datum.val <= 0).mark_text(
        text="0", dy=-8, fontSize=12, fontWeight="bold").encode(y="bottom:Q")
    chart = (alt.layer(bars, zeros, data=d)
             .properties(width=alt.Step(BAR_STEP), height=CHART_HEIGHT)
             .facet(column=alt.Column("資料量:O", sort=n_order, header=_header("資料量 n", "bottom")),
                    spacing=GROUP_GAP)
             .resolve_scale(x="independent")
             .properties(title=title))
    return chart, zero


def _zero_box(title, metric, width=ZERO_BOX_WIDTH, height=CHART_HEIGHT):
    """「全部為 0」說明框：畫成 Altair 圖，才能和其他圖一起排、間距一致。

    實驗二：跟直條圖同高（預設值）；實驗一、三：用 ZERO_BOX_SMALL 的小尺寸，
    同一列的高度由旁邊那張圖決定，列與列之間仍固定 CONCAT_GAP。
    """
    what = metric.replace("平均", "").replace("次數", "")
    w, h = width, height
    cx, cy = w / 2, h / 2
    base = alt.Chart(pd.DataFrame({"_": [0]}))
    box = base.mark_rect(fill=CARD, stroke=LINE, cornerRadius=8).encode(
        x=alt.value(0), x2=alt.value(w), y=alt.value(0), y2=alt.value(h))
    big = base.mark_text(text="全部為 0", fontSize=20, fontWeight="bold", color=TEXT).encode(
        x=alt.value(cx), y=alt.value(cy - 14))
    sub = base.mark_text(text=["這個操作的每個方法", f"都不需要{what}"], fontSize=12, color=MUTED,
                         lineHeight=18).encode(x=alt.value(cx), y=alt.value(cy + 18))
    return alt.layer(box, big, sub).properties(width=w, height=h,
                                                title=alt.TitleParams(title, anchor="start"))


def _line_chart(df, title, metric):
    """x = 資料量 n（對數軸），每個方法一條線；數值為 0 時對數軸畫不出來，另外註明。"""
    d = _prepare(df, metric)
    if d is None:
        return
    zero = sorted(d.loc[d["val"] <= 0, "方法"].unique())
    if log_scale:
        d = d[d["val"] > 0]
    chart = alt.Chart(d).mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2.5).encode(
        x=alt.X("n:Q", scale=alt.Scale(type="log", domain=[800, 135000], nice=False),
                title="資料量 n（對數軸）",
                axis=_bottom_axis(values=[1000, 10000, 50000, 106982], format=",", labelFlush=True)),
        y=alt.Y("val:Q", title=metric, scale=alt.Scale(type="log" if log_scale else "linear"),
                axis=_left_axis()),
        color=alt.Color("方法:N", scale=_color_scale(df), legend=None),
        tooltip=_tooltip(metric),
    ).properties(title=title, height=CHART_HEIGHT)
    st.altair_chart(chart, width="stretch")
    if zero:
        st.caption(f"{'、'.join(zero)} 為 0，對數軸上不畫出。")


def ratio_rows(df, pairs):
    """全部資料（最大 n）時，對照組 ÷ 好方法 的倍數。pairs = [(說明, 好方法, 對照組)]。"""
    full = df[df.n == df.n.max()].set_index("method")
    rows = []
    for label, good, base in pairs:
        if good in full.index and base in full.index:
            g, b = full.loc[good], full.loc[base]
            rows.append({
                "比較": label,
                "好方法 耗時 ms": g.avg_ms, "對照組 耗時 ms": b.avg_ms,
                "耗時倍數": b.avg_ms / g.avg_ms if g.avg_ms else None,
                "好方法 比較": g.avg_comparisons, "對照組 比較": b.avg_comparisons,
                "好方法 搬移": g.avg_moves, "對照組 搬移": b.avg_moves,
                "對照組 runs": int(b.runs),
            })
    return pd.DataFrame(rows)


def show_ratio(df, pairs):
    table = ratio_rows(df, pairs)
    if table.empty:
        return
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "耗時倍數": st.column_config.NumberColumn(format="%.0f 倍"),
        "好方法 耗時 ms": st.column_config.NumberColumn(format="%.4f"),
        "對照組 耗時 ms": st.column_config.NumberColumn(format="%.4f"),
        "好方法 比較": st.column_config.NumberColumn(format="localized"),
        "對照組 比較": st.column_config.NumberColumn(format="localized"),
        "好方法 搬移": st.column_config.NumberColumn(format="localized"),
        "對照組 搬移": st.column_config.NumberColumn(format="localized"),
    })


def raw_table(df):
    """原始數字；runs < 1000 代表該組超過 3 秒提早停止。"""
    with st.expander("看原始數字（含實際重複次數 runs）"):
        d = df.copy()
        d["方法"] = d["method"].map(LABEL)
        d["提早停止"] = d["runs"].map(lambda x: "是（3 秒上限）" if x < 1000 else "")
        st.dataframe(d[["方法", "n", "k", "runs", "提早停止", "avg_ms", "avg_comparisons", "avg_moves"]],
                     hide_index=True, width="stretch")


def theory_vs_measured(theory, measured):
    """理論與實測分兩欄，避免混在一起。"""
    a, b = st.columns(2)
    with a:
        show('<div class="ns-section">理論時間複雜度</div>')
        show("<ul>" + "".join(f"<li>{md_inline(t)}</li>" for t in theory) + "</ul>")
    with b:
        show('<div class="ns-section">實測觀察（CSV）</div>')
        show("<ul>" + "".join(f"<li>{md_inline(t)}</li>" for t in measured) + "</ul>")


def exp1():
    """實驗一：搜尋＋插入（左右兩區，橫條圖）"""
    st.header("實驗一：搜尋＋插入", divider="gray")
    if 1 not in data:
        st.info("這個實驗還沒有結果 CSV。")
        return
    df = data[1]
    metric_split((df[df.experiment == "search"], "搜尋一筆", "平均比較次數"),
                 (df[df.experiment == "insert"], "插入一筆", "平均搬移次數"))
    section("全部 106,982 筆時")
    show_ratio(df[df.experiment == "search"], [("搜尋：BST vs 線性", "bst", "linear"),
                                                ("搜尋：二分 vs 線性", "binary", "linear")])
    show_ratio(df[df.experiment == "insert"], [("插入：BST vs 排序陣列", "bst", "sorted_array")])
    theory_vs_measured(
        ["線性搜尋 O(n)；二分搜尋、BST O(log n)", "排序陣列插入：二分找位置 O(log n)＋搬移 O(n)",
         "BST 插入 O(log n)，不搬移", "退化 BST（依序插入）樹高 = n，搜尋 O(n)"],
        ["線性搜尋的比較次數隨 n 直線上升，BST、二分幾乎是平的",
         "二分搜尋查得跟 BST 一樣快，但**排序陣列插入要大量搬移**，BST 不用 → 常新增、取消的系統選 BST",
         "退化 BST 只測到 1 萬筆（建樹是 O(n²)）；比較次數接近線性搜尋 → 載入前一定要先打亂"])
    raw_table(df)


def exp2():
    """實驗二：Top-K（三張直條圖並排）"""
    st.header("實驗二：Top-K（取前 K 名高風險）", divider="gray")
    if 2 not in data:
        st.info("這個實驗還沒有結果 CSV。")
        return
    df = data[2]
    ks = sorted(int(x) for x in df.k.dropna().unique())
    k = st.select_slider("K", options=ks, value=ks[0])
    metric_row(df[df.k == k], f"取前 {k} 名", hint="平均比較次數")
    section("全部 106,982 筆時")
    show_ratio(df[df.k == k], [("Top-K：heap vs sorted()", "heap_top_k", "sorted"),
                               ("Top-K：heap vs 重建 heap", "heap_top_k", "rebuild_pop")])

    # 不符合直覺的結果：直接從 CSV 找出 sorted() 比 heap 快的組合
    piv = df.pivot_table(index=["n", "k"], columns="method", values=["avg_ms", "avg_comparisons"])
    faster = []
    for (n_, k_), row in piv.iterrows():
        h_ms, s_ms = row[("avg_ms", "heap_top_k")], row[("avg_ms", "sorted")]
        if s_ms < h_ms:
            h_c, s_c = row[("avg_comparisons", "heap_top_k")], row[("avg_comparisons", "sorted")]
            cmp_note = "比較次數也是 sorted() 較少" if s_c < h_c else "但比較次數仍是 heap 較少"
            faster.append(f"<li>n = {int(n_):,}、K = {int(k_):,}：sorted() {s_ms:.3f} ms ＜ heap {h_ms:.3f} ms"
                          f"（比較 {s_c:,.0f} vs {h_c:,.0f}，{cmp_note}）</li>")
    if faster:
        show('<div class="ns-callout"><b>不符合預期的結果（照實呈現）</b><ul style="margin:.3rem 0 .2rem">'
             + "".join(faster) + "</ul>K 接近 n 時，<code>top_k</code> 幾乎要展開整棵 heap，"
             "而 <code>sorted()</code> 是 C 實作、常數很小。Top-K 適合 K 遠小於 n 的情況；"
             "護理站只看前 10 名，正好符合。</div>")
    theory_vs_measured(
        ["Heap `top_k`：O(K log K)，與 n 幾乎無關", "`sorted()` 全排序：O(n log n)",
         "每次重建 heap 再 pop K 次：O(n + K log n)"],
        ["K = 10 時，heap 的比較次數在各種 n 都維持在 50 多次",
         "`sorted()` 的比較次數隨 n 成長（n log n）",
         "小資料、大 K 時 `sorted()` 可能較快（見上方黃框）"])
    raw_table(df)


def exp3():
    """實驗三：刪除＋Queue（左右兩區，橫條圖）"""
    st.header("實驗三：刪除＋Queue", divider="gray")
    if 3 not in data:
        st.info("這個實驗還沒有結果 CSV。")
        return
    df = data[3]
    metric_split((df[df.experiment == "delete"], "刪除一筆預約", "平均搬移次數"),
                 (df[df.experiment == "queue"], "Queue dequeue 一次", "平均搬移次數"))
    section("全部 106,982 筆時")
    show_ratio(df[df.experiment == "delete"], [("刪除：BST+Linked List vs 陣列", "bst_linked_list", "array")])
    show_ratio(df[df.experiment == "queue"], [("出隊：LinkedQueue vs ArrayQueue", "linked_queue", "array_queue")])
    theory_vs_measured(
        ["陣列刪除：找位置 O(n)＋搬移 O(n)", "BST 找節點 O(log n)＋Linked List 拆鏈 O(1)",
         "ArrayQueue `pop(0)`：O(n)；LinkedQueue：O(1)"],
        ["陣列刪除平均搬移約一半的元素；鏈結結構只改指標，搬移 0 次",
         "`pop(0)` 的搬移由 C 語言的記憶體複製完成，所以耗時差距比搬移次數小很多",
         "搬移次數不受電腦快慢影響，最能看出 O(n) 與 O(1) 的差別"])
    raw_table(df)


# 三個實驗分開顯示，用按鈕切換（required=True：一定有一個被選，不會整頁空白）
EXPERIMENTS = {"實驗一：搜尋＋插入": exp1, "實驗二：Top-K": exp2, "實驗三：刪除＋Queue": exp3}
choice = st.segmented_control("選擇實驗", list(EXPERIMENTS), default="實驗一：搜尋＋插入",
                              required=True, key="exp_choice")
EXPERIMENTS[choice]()

tech_panel(
    ["資料：從原始 106,982 筆**真實資料**隨機抽樣（固定 seed），沒有任何生成或放大的資料。",
     "每組最多重複 1,000 次取平均；很慢的方法超過 3 秒就提早停止（至少 5 次），實際次數記在 `runs`。",
     "計時只算操作本身（`time.perf_counter()`），不算建立結構。",
     "實驗用自己建立的新結構，不使用網頁上正在操作的系統；只讀原始 CSV。"],
    measured=[("可重現", "比較次數、搬移次數"), ("每次略有不同", "耗時 ms"), ("硬體環境", "CSV 未記錄")],
    theory=[("看演算法本身", "比較／搬移次數"), ("看實際體感", "耗時 ms")],
    title="實驗方法與測量條件",
)
