"""預約查詢：可切換「掛號編號」（當日 BST）或「病患編號」（病患 BST，全部歷史），
並和陣列線性搜尋比較。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import (ACCENT, MUTED, bst_path_chain, day_chips, fmt, get_system, ideal_height,  # noqa: E402
                    kpi_cards, level_label, record_card, section, setup_page, show,
                    tech_panel)

setup_page("預約查詢", "🔍")
st.title("預約查詢")
show('<div class="ns-lead">選擇用<b>掛號編號</b>或<b>病患編號</b>查詢，各自用一棵 <b>BST</b> 找；同時用陣列從頭找一次，看兩者差多少。</div>')
system = get_system()
day_chips(system)

if len(system.roster) == 0:
    st.warning("今日名單是空的，請到首頁重新載入。")
    st.stop()

roster = system.roster.to_list()

# 換了日期／區域就把預設編號換成新名單中間那筆；快速帶入的病患挑「歷史預約最多」的 5 位
if st.session_state.get("search_day") != (system.day, system.neighbourhood):
    st.session_state.search_day = (system.day, system.neighbourhood)
    st.session_state.default_id = roster[len(roster) // 2].appointment_id
    counts = {r.patient_id: len(system.patient_history(r.patient_id)[0] or []) for r in roster}
    st.session_state.pick_pids = sorted(counts, key=lambda pid: (-counts[pid], pid))[:5]
    st.session_state.default_pid = st.session_state.pick_pids[0]
    st.session_state.search_id = st.session_state.default_id
    st.session_state.search_pid = st.session_state.default_pid

# 切換查詢方式時，沒顯示的輸入框會被 Streamlit 清掉，回來時補上預設值
st.session_state.setdefault("search_id", st.session_state.default_id)
st.session_state.setdefault("search_pid", st.session_state.default_pid)


def pick(key, value):
    st.session_state[key] = value


def compare_bars(bst_label, bst_cmp, lin_cmp):
    """BST vs 陣列 比較次數長條圖。"""
    labels = [bst_label, "陣列線性搜尋"]
    cmp_df = pd.DataFrame({"方法": labels, "比較次數": [bst_cmp, lin_cmp]})
    bars = alt.Chart(cmp_df).mark_bar(cornerRadiusEnd=4, size=26).encode(
        y=alt.Y("方法:N", title=None, sort=None, axis=alt.Axis(labelLimit=200, labelFontSize=13)),
        x=alt.X("比較次數:Q", title="比較次數（本次實際）"),
        color=alt.Color("方法:N", legend=None, scale=alt.Scale(domain=labels, range=[ACCENT, MUTED])),
    )
    text = bars.mark_text(align="left", dx=6, color="#E8EDF4").encode(
        text=alt.Text("比較次數:Q", format=","))
    st.altair_chart((bars + text).properties(height=150), width="stretch")
    st.caption("耗時會受電腦與 Python 執行狀況影響，每次不同；比較次數只看演算法，才是公平的比較。")


c0, c1, c2 = st.columns([1, 1.4, 2.6], vertical_alignment="bottom")
mode = c0.selectbox("查詢方式", ["掛號編號", "病患編號"], key="search_mode")

if mode == "病患編號":
    # 病患編號有 13~14 位數，輸入框放寬、快速帶入按鈕另起一列，才不會被截斷
    target = int(c1.number_input("病患編號", step=1, format="%d", key="search_pid"))
    st.caption("快速帶入今日名單中「歷史預約最多」的病患（也可以輸入不存在的編號）：")
    picks = st.columns(5)
    for col, pid in zip(picks, st.session_state.pick_pids):
        col.button(str(pid), key=f"pickp_{pid}", on_click=pick, args=("search_pid", pid),
                   width="stretch")

    result = system.compare_patient_search(target)
    history = result["records"]
    bst_cmp, lin_cmp = result["bst"]["comparisons"], result["linear"]["comparisons"]
    bst_ms, lin_ms = result["bst"]["ms"], result["linear"]["ms"]

    if history:
        today = [r for r in history if r.appointment_day == system.day]
        shown = today[-1] if today else history[-1]
        title = (f"病患 {target}　今天的預約（掛號 {shown.appointment_id}）" if today
                 else f"病患 {target}　最近一筆預約（掛號 {shown.appointment_id}）")
        record_card(shown, title=title)

        section(f"這位病患的所有預約（{len(history)} 筆，依看診日排序）")
        status = {True: "到診", False: "未到", None: "尚未看診"}
        st.dataframe(pd.DataFrame([{
            "看診日": r.appointment_day,
            "今天": "◀ 今天" if r.appointment_day == system.day else "",
            "掛號編號": r.appointment_id,
            "年齡": r.age,
            "等待天數": r.wait_days,
            "過往未到": r.past_noshow,
            "風險": r.risk,
            "燈號": level_label(r.risk),
            "到診結果": status[r.showed_up],
        } for r in history]), hide_index=True, width="stretch")
    else:
        st.error(f"全部資料中沒有病患編號 {target}（新病患，或預約都已取消）。"
                 "下方仍可看到 BST 走到哪個空指標才停下。")

    section("病患 BST vs. 陣列線性搜尋（同一個病患編號、全部歷史資料）")
    ratio = lin_cmp / bst_cmp if bst_cmp else 0
    kpi_cards([
        ("病患 BST 比較次數", fmt(bst_cmp), f"耗時 {bst_ms:.4f} ms", ACCENT),
        ("線性搜尋比較次數", fmt(lin_cmp), f"耗時 {lin_ms:.4f} ms；要掃完全部才找得齊", MUTED),
        ("比較次數差距", f"{ratio:,.0f} 倍" if ratio else "—", "線性 ÷ BST", None),
        ("病患 BST 樹高", fmt(result["height"]),
         f"{fmt(result['size'])} 位病患；完全平衡約 {ideal_height(result['size'])}", None),
    ])
    compare_bars("病患 BST 搜尋", bst_cmp, lin_cmp)

    section(f"病患 BST 搜尋路徑（實際經過 {len(result['path'])} 個節點，由根往下）")
    bst_path_chain(result["path"], target)

    tech_panel(
        ["**病患 BST**（key = 病患編號）：一位病患一個節點，節點裡掛著他所有預約的 list（依看診日排序）。",
         "和「掛號編號 BST」存的是**同一份 Record**，只是用不同的 key 建索引。",
         "找到節點就拿到整串預約，比較次數只跟樹高有關，和他有幾筆預約無關。",
         "對照組 **ArrayStore**（全部資料）：同一位病患的預約散落各處，必須從頭掃到尾，"
         "比較次數永遠是 n。"],
        measured=[("病患 BST 比較", f"{fmt(bst_cmp)} 次"), ("線性比較", f"{fmt(lin_cmp)} 次"),
                  ("樹高 / 理想高度", f"{result['height']} / {ideal_height(result['size'])}"),
                  ("全部預約筆數", f"{fmt(result['record_count'])} 筆")],
        theory=[("BST 找到病患（平均）", "O(log p)"), ("取出他的 k 筆預約", "O(k)"),
                ("線性搜尋", "O(n)，一定掃完")],
    )
    st.stop()

target = int(c1.number_input("掛號編號", step=1, format="%d", key="search_id"))
with c2:
    st.caption("快速帶入今日名單中的編號（也可以輸入不存在的編號，看 BST 走到哪裡停下來）：")
    picks = st.columns(5)
    for col, r in zip(picks, roster[:5]):
        col.button(str(r.appointment_id), key=f"pick_{r.appointment_id}", on_click=pick,
                   args=("search_id", r.appointment_id), width="stretch")

result = system.compare_search(target)
record = result["record"]
bst_cmp, lin_cmp = result["bst"]["comparisons"], result["linear"]["comparisons"]
bst_ms, lin_ms = result["bst"]["ms"], result["linear"]["ms"]

if record:
    record_card(record)
else:
    st.error(f"今日名單中沒有掛號編號 {target}（可能已取消，或不是這一天的預約）。"
             "下方仍可看到 BST 走到哪個空指標才停下。")

# ---- BST vs 線性搜尋 ----
section("BST vs. 陣列線性搜尋（同一個編號、同一份名單）")
ratio = lin_cmp / bst_cmp if bst_cmp else 0
kpi_cards([
    ("BST 比較次數", fmt(bst_cmp), f"耗時 {bst_ms:.4f} ms", ACCENT),
    ("線性搜尋比較次數", fmt(lin_cmp), f"耗時 {lin_ms:.4f} ms", MUTED),
    ("比較次數差距", f"{ratio:,.0f} 倍" if ratio else "—", "線性 ÷ BST", None),
    ("今日 BST 樹高", fmt(result["height"]),
     f"{fmt(result['size'])} 個節點；完全平衡約 {ideal_height(result['size'])}", None),
])
compare_bars("BST 搜尋", bst_cmp, lin_cmp)

# ---- 搜尋路徑 ----
section(f"BST 搜尋路徑（實際經過 {len(result['path'])} 個節點，由根往下）")
bst_path_chain(result["path"], target)

tech_panel(
    ["**BST**（key = 掛號編號）：從根開始，比節點小往左、大往右，每比一次排除一半的子樹。",
     "插入前先打亂順序，避免照編號插入時樹退化成一條鏈（O(n)）。",
     "BST 節點存著 Linked List 節點的參照（`ll_node`），找到之後取消預約可以 O(1) 從名單刪除。",
     "對照組 **ArrayStore**：從第一格開始一筆一筆比。"],
    measured=[("BST 比較", f"{fmt(bst_cmp)} 次"), ("線性比較", f"{fmt(lin_cmp)} 次"),
              ("樹高 / 理想高度", f"{result['height']} / {ideal_height(result['size'])}")],
    theory=[("BST 搜尋（平均）", "O(log n)"), ("BST 搜尋（退化）", "O(n)"), ("線性搜尋", "O(n)")],
)
