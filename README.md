# 門診預約管理與未到診風險分析系統

> 資料結構期末專題｜Python 3.13 + Streamlit｜資料結構全部自己手寫，沒有用 `heapq`、`bisect`、`deque`

門診每 5 位預約病患，大約就有 1 位沒來。這個系統讀進 **106,982 筆真實門診預約**，幫護理站做三件事：

1. **找出最可能不來的人**：先電話關懷，確認會到的人就調降風險
2. **有人取消就立刻遞補**：候補隊伍裡最先排隊的人馬上補進當日名單
3. **估計今天大約幾人不會來**：作為超額預約的參考

整個專案分成兩部分：

| 部分 | 內容 | 要證明什麼 |
| --- | --- | --- |
| **預約管理系統** | 6 頁 Streamlit 網頁，背後是 BST、Max-Heap、Doubly Linked List、Queue 一起運作 | 不同操作各自需要合適的資料結構 |
| **效能實驗** | 三個實驗，資料量從 1,000 筆到 106,982 筆，比較時間、比較次數、搬移次數 | 用實測數字說明「資料結構選對了就會比較快」 |

---

## 1. 快速開始

以下指令都在 `noshow_system` 資料夾執行。

```bash
pip install -r requirements.txt     # pytest、streamlit、graphviz

streamlit run app/Home.py           # 開啟網頁系統（http://localhost:8501）
python -m pytest tests -q           # 73 個測試，約 1 分鐘
python -m experiments.run_all       # 重跑三個實驗（約 5 分鐘），結果寫入 experiments/results_exp*.csv
python demo_core.py                 # 不開網頁，用文字示範各結構
```

在 VS Code 裡也可以按 `Ctrl+Shift+P` → **Tasks: Run Task** → **啟動門診系統**，會啟動 Streamlit 並在內建瀏覽器開啟網頁。

> 本機測試環境：Python 3.13、Streamlit 1.67。畫面使用 `width="stretch"`，Streamlit 版本太舊的話會出錯。

---

## 2. 系統架構

```
            data/healthcare_noshows.csv（唯讀，106,987 列）
                         │  load_records()：刪掉等待天數為負的 5 筆
                         │  → 計算過往未到次數 → 計算風險分數
          ┌──────────────┴──────────────┐
          ▼                             ▼
   預約管理系統                       效能實驗（每次都建立新結構）
   core/system.py                     experiments/exp1~3.py
   AppointmentSystem                           │
     │  只有 app/ 會呼叫它                     ▼
     ▼                                 results_exp1~3.csv
   app/Home.py + pages/1~4  ◄─ st.session_state["system"]
     │                                         │
     │                                         ▼
     │                                 app/pages/5_效能分析.py
     ▼
   每次修改 → data/logs/<看診日>.csv（追加、flush、fsync）
   第一次載入某天 → 重播 log，恢復上次的狀態
```

**設計重點：所有結構都存同一個 `Record` 物件。** BST、Linked List、Heap、陣列存的都是同一筆資料的參考，不是複本。所以 Heap 調降某人的風險後，名單和查詢頁看到的數字會一起更新。

### `AppointmentSystem` 內部有什麼

| 屬性 | 結構 | 範圍 | 用途 |
| --- | --- | --- | --- |
| `roster` | Doubly Linked List | 當日 | 當日名單；取消時 O(1) 拆掉節點 |
| `bst` | BST（key = 掛號編號） | 當日 | 依編號查詢；節點直接存它在 `roster` 裡的節點 |
| `heap` | Max-Heap（依風險） | 當日 | 列出前 K 名高風險病患 |
| `array` | ArrayStore | 當日 | 對照組，用來和 BST 比較線性搜尋 |
| `waitlist` | LinkedQueue | 當日 | 候補隊伍，先到先補 |
| `patients` | PatientBST（key = 病患編號） | 全部歷史資料 | 新增預約時查這位病患以前有沒有爽約 |
| `id_gen` | IdGenerator | 全部 | 產生不重複的新掛號編號 |
| `calibration` | dict（分數 → 歷史未到率） | 全部 | 把分數換算成預估未到人數 |

### 每個操作會動到哪些結構

| 操作 | 方法 | 步驟 | 主要複雜度 |
| --- | --- | --- | --- |
| 查詢 | `search` / `compare_search` | BST 搜尋，同時用陣列做線性搜尋比較 | O(log n) vs O(n) |
| 前 K 名 | `top_risk(k)` | `heap.top_k`，用輔助 heap 取，不會破壞原本的 heap | O(K log K) |
| 確認會到 | `confirm_attend` | `heap.update_key` 把風險降為 0 並 sift-down | O(log n) |
| 取消 | `cancel` | BST 找到節點 → `roster` 拆節點 → BST 刪除 → Heap 移除 → 陣列刪除 → PatientBST 移除 | O(log n)（陣列對照組 O(n)） |
| 遞補 | `refill` | `waitlist.dequeue` → 插入 roster / bst / heap / array / patients | O(log n) |
| 新增 | `add` | PatientBST 查舊紀錄 → 算風險 → 插入所有結構 | O(log n) |
| 一致性檢查 | `check_consistency` | 確認各結構人數相同、互相指得到、heap 性質正確、BST 中序遞增 | O(n log n) |

每個會改資料的操作之後，測試都會呼叫 `check_consistency()`，確保各結構的內容一致。

---

## 3. 網頁功能（6 頁）

畫面使用深色主題（`.streamlit/config.toml`），每一頁下方都有一個「技術面板」，列出這個畫面用了哪個結構、這次實際比較了幾次，以及理論複雜度。

| 頁面 | 能做什麼 | 背後的結構 |
| --- | --- | --- |
| **首頁** | 選看診日與區域、紅黃綠燈號統計、預估未到人數、當日名單、風險分數驗證圖 | Doubly Linked List、校正表 |
| **1 預約查詢** | 依掛號編號（當日）或病患編號（全部歷史）查詢，顯示 BST 搜尋路徑，並和線性搜尋比較次數 | BST、PatientBST、Array |
| **2 風險關懷名單** | 用滑桿選 K，列出前 K 名高風險病患；每列都可以「確認會到」或「取消」；顯示 Heap 前 4 層 | Max-Heap |
| **3 候補與超額預約** | 預估今天幾人不來、顯示候補隊伍、一鍵遞補 | LinkedQueue、校正表 |
| **4 新增預約** | 輸入病患編號，叫出過去的預約紀錄，算出風險後寫入所有結構，並顯示新預約排第幾名 | PatientBST、全部結構 |
| **5 效能分析** | 讀取三個實驗的 CSV 畫折線圖，可以切換縱軸指標與 log 刻度 | 只讀 CSV |

### 操作紀錄（即存 log）

- 每次新增、取消、確認會到、遞補，都會把**操作後的完整 Record** 追加到 `data/logs/<看診日>.csv`，每寫一筆都會 `flush()` 加 `os.fsync()`
- 下次開網頁、第一次載入那一天時，會呼叫系統本身的方法重播 log，恢復上次的狀態
- 想從頭開始：刪掉 `data/logs/` 資料夾
- 原始資料 `data/healthcare_noshows.csv` 永遠不會被修改（有測試驗證）

> **Demo 前提醒**：`data/logs/` 目前留有練習時的操作，開網頁會自動重播，名單人數會和原始資料不同。Demo 時也建議只開一個瀏覽器分頁，因為每個分頁都是獨立的系統，但共用同一個 log 資料夾。

---

## 4. 資料集

來源是 Kaggle「Medical Appointment No Shows」（巴西 Vitória 市的公立門診，2016 年），存放在 `data/healthcare_noshows.csv`。

| 項目 | 數值 |
| --- | --- |
| 原始筆數 | 106,987 |
| 清理 | 刪掉等待天數為負數的 5 筆 |
| 清理後 | **106,982 筆**，涵蓋 27 個看診日 |
| 整體未到率 | 20.3% |
| 預設示範日 | 2016-06-06，共 4,528 人 |

- **`Showed_up = True` 代表有到診**，跟原始 Kaggle 檔的 `No-show` 欄位意思相反
- `Date.diff` = 等待天數（預約當天到看診當天）
- 區域名稱是葡萄牙文大寫，例如 `SÃO CRISTÓVÃO`，不是亂碼

---

## 5. 風險計分

採用規則式計分，總分 0 ~ 100，三個因素相加：

| 因素 | 條件 → 分數 |
| --- | --- |
| 等待天數 | 0 天 → 0、1~7 天 → 30、8~14 天 → 40、15 天以上 → 45 |
| 過往未到次數 | 0 次 → 0、1 次 → 20、2 次以上 → 35 |
| 年齡 | 0~17 → 14、18~35 → 20、36~60 → 10、60 以上 → 0 |

燈號：**紅 ≥ 70**、**黃 40 ~ 69**、**綠 < 40**。

用全部歷史資料驗證：

| 燈號 | 人數 | 實際未到率 |
| --- | --- | --- |
| 🔴 紅 | 6,759 | 43.7% |
| 🟡 黃 | 59,123 | 27.5% |
| 🟢 綠 | 41,100 | 6.0% |

紅燈的實際未到率大約是綠燈的 7 倍，代表這個分數可以用來**排序**。

三個要注意的地方：

- **簡訊不計分**：有收到簡訊的人未到率（27.7%）反而比沒收到的（16.7%）高，因為簡訊多半發給等比較久的人。簡訊是干擾因素，不是原因
- **分數不等於機率**：要估「預期未到人數」時，用 `build_calibration()` 建校正表，把每個人的分數換成「歷史上同分者的實際未到率」再加總（`expected_noshow()`）。2016-06-06 預估 957 人，實際 845 人
- **樣本內驗證**：權重和驗證用的是同一份資料，效果會被高估

---

## 6. 資料結構一覽

| 結構 | 檔案 | 核心知識點 | 在系統中的角色 |
| --- | --- | --- | --- |
| Array | `core/array_store.py` | 線性搜尋 O(n)、二分搜尋 O(log n)、刪除要搬移 | 對照組 |
| BST | `core/bst.py` | 左小右大、平均 O(log n)、依序插入會退化；用迴圈實作，不用遞迴 | 依掛號編號查詢 |
| PatientBST | `core/patient_index.py` | 同一份資料可以依不同 key 建索引；每個節點掛一串 Record | 查病患舊紀錄 |
| Doubly Linked List | `core/linked_list.py` | 前後指標、已知節點時 O(1) 刪除 | 當日名單、取消 |
| Max-Heap | `core/max_heap.py` | 完全二元樹、sift-up / sift-down、`pos` 字典支援 O(log n) 更新與刪除 | 高風險 Top-K |
| Queue | `core/queue_ll.py` | FIFO；Linked List 實作 O(1) 出隊，陣列 `pop(0)` 要 O(n) | 候補遞補 |

### 主要 API

| 類別 | 方法 |
| --- | --- |
| `ArrayStore` | `linear_search(id)`、`binary_search(id)`、`delete(id)`、`append`、`to_list` |
| `BST` | `insert(record, ll_node)`、`search(id)`、`delete(id)`、`inorder()`、`height()`、`search_path(id)` |
| `DoublyLinkedList` | `append(record)` → 回傳節點、`delete_node(node)`、`filter_by_day(day)`、`to_list` |
| `MaxHeap` | `push`、`pop`、`peek`、`top_k(k)`、`update_key(id, risk)`、`remove(id)`、`build_heap`、`is_valid` |
| `LinkedQueue` / `ArrayQueue` | `enqueue`、`dequeue`、`peek`、`is_empty`、`to_list` |
| `PatientBST` | `insert(record)`、`search(patient_id)`、`past_noshow(patient_id, before_day)`、`remove_record(record)`、`height()` |
| `booking` | `IdGenerator(records).next()`、`make_appointment(patients, id_gen, patient_id=..., age=..., scheduled_day=..., appointment_day=...)` → dict |

**搜尋類方法一律回傳 `(結果, 比較次數, 耗時ms)`**，方便畫面和實驗直接顯示。

---

## 7. 效能實驗

### 實驗設定

| 項目 | 設定（`experiments/common.py`） |
| --- | --- |
| 資料量 | 1,000 / 10,000 / 50,000 / 106,982 筆 |
| 抽樣 | 固定 `seed=0`，每次抽到同一份樣本 |
| 重複次數 | 每組最多 1,000 次取平均；慢的方法超過 3 秒（且至少跑 5 次）就提早停止，實際次數記在 CSV 的 `runs` 欄 |
| 計時 | `time.perf_counter()`，只計算操作本身 |
| 重現性 | 比較次數和搬移次數每次都一樣；耗時會隨電腦狀態小幅變動 |

| 實驗 | 比較對象 |
| --- | --- |
| 一：搜尋＋插入 | 線性搜尋 vs 二分搜尋 vs BST（加上依序插入的退化 BST）；排序陣列插入 vs BST 插入 |
| 二：Top-K | Heap `top_k` vs `sorted()` 全排序 vs 重建 heap 再 pop，K = 10 / 100 / 1,000 |
| 三：刪除＋Queue | 陣列刪除 vs BST + Linked List 刪除；ArrayQueue vs LinkedQueue 出隊 |

### 結果（106,982 筆，取自 `experiments/results_exp*.csv`）

| 實驗 | 方法 | 平均比較次數 | 平均搬移次數 | 平均耗時 |
| --- | --- | --- | --- | --- |
| 搜尋 | 線性 | 59,981 | — | 9.2 ms |
| 搜尋 | 二分 | 15.8 | — | 0.005 ms |
| 搜尋 | BST | 20.7 | — | 0.003 ms |
| 搜尋 | 退化 BST（1 萬筆） | 4,628 | — | 0.40 ms |
| 插入 | 排序陣列 | 16.8 | 99,613 | 16.7 ms |
| 插入 | BST | 21.7 | 0 | 0.003 ms |
| Top-10 | Heap `top_k` | 51 | — | 0.018 ms |
| Top-10 | `sorted()` 全排序 | 1,649,354 | — | 152 ms |
| Top-10 | 重建 heap 再 pop | 201,521 | — | 184 ms |
| 刪除 | 陣列 | 55,653 | 51,245 | 17.7 ms |
| 刪除 | BST + Linked List | 20.8 | 0 | 0.003 ms |
| 出隊 | ArrayQueue | — | 106,482 | 0.013 ms |
| 出隊 | LinkedQueue | — | 0 | 0.0003 ms |

### 從結果可以看到

- **搜尋**：二分搜尋和 BST 都只要比較約 20 次，線性搜尋要比較約 6 萬次
- **BST 會退化**：依序插入時樹高等於筆數，搜尋變回 O(n)，所以建樹前一定要先打亂。全部資料打亂後的樹高是 42，完全平衡約 17
- **插入與刪除**：陣列的瓶頸是**搬移**，平均要搬約 5 萬到 10 萬筆；BST + Linked List 完全不用搬
- **Top-K 不是永遠比較快**：資料只有 1,000 筆、K = 100 或 1,000 時，`sorted()` 反而比 Heap 快。因為 K 接近 n 時 `top_k` 幾乎要展開整棵 heap，而 `sorted()` 是 C 語言實作。Heap Top-K 適合 **K 遠小於 n** 的情況；資料量到 1 萬筆以上，所有 K 值都是 Heap 比較快

> `demo_core.py` 印出的數字是單次測量（例如線性搜尋比較 53,492 次），和上表的 CSV 平均值不同。報告請一律引用 CSV。

---

## 8. 測試

```bash
python -m pytest tests -q        # 73 passed
```

| 檔案 | 測試數 | 範圍 |
| --- | --- | --- |
| `tests/test_core.py` | 26 個函式（含參數化） | Record、Array、BST、DLL、Heap、Queue |
| `tests/test_booking.py` | 10 | PatientBST、新增預約 |
| `tests/test_experiments.py` | 5 | 用小資料量跑三個實驗 |
| `tests/test_system.py` | 18 | 8 個整合情境、log 重播、原始 CSV 沒有被修改 |
| `tests/test_app.py` | 6 個函式（含參數化 6 頁） | Streamlit AppTest：每頁都能開，首頁載入、確認、取消、遞補、新增都正常 |

整合情境（`tests/test_system.py`）：

1. 載入某天查 Top-3 → 三人風險由高到低
2. 取消第 1 名 → 各結構都少一人，Top-1 換人
3. 取消後遞補 → 人數恢復，候補少一人
4. 候補已空時遞補 → 回傳提示，不會出錯
5. 對 Top-3 的第 2 名確認會到 → 他從 Top-3 消失
6. 新增一筆高風險預約 → 出現在 Top-K
7. 取消不存在的編號、同一筆取消兩次 → 回傳錯誤訊息
8. 連續取消＋遞補 50 次 → 一致性檢查全部通過

---

## 9. 資料夾結構

```
noshow_system/
├── app/                        # Streamlit 網頁
│   ├── Home.py                 # 首頁
│   ├── common.py               # session_state、深色主題元件、BST／Heap 圖
│   └── pages/                  # 1 預約查詢、2 風險關懷名單、3 候補與超額預約、4 新增預約、5 效能分析
├── core/                       # 資料結構與系統（只用 Python 標準函式庫）
│   ├── record.py               # Record、load_records、calc_risk、risk_level、校正表
│   ├── array_store.py          # ArrayStore
│   ├── bst.py                  # BST
│   ├── linked_list.py          # DoublyLinkedList
│   ├── max_heap.py             # MaxHeap
│   ├── queue_ll.py             # LinkedQueue、ArrayQueue、pick_waitlist
│   ├── patient_index.py        # PatientBST
│   ├── booking.py              # IdGenerator、make_appointment
│   └── system.py               # AppointmentSystem（整合所有結構 + 即存 log）
├── experiments/                # 效能實驗
│   ├── common.py               # 抽樣、計時、CSV 格式
│   ├── exp1_search.py          # 實驗一：搜尋＋插入
│   ├── exp2_topk.py            # 實驗二：Top-K
│   ├── exp3_delete.py          # 實驗三：刪除＋Queue
│   ├── run_all.py              # 一次跑三個
│   └── results_exp1~3.csv      # 實驗結果
├── tests/                      # 73 個 pytest 測試
├── data/
│   ├── healthcare_noshows.csv  # 資料集（唯讀）
│   └── logs/                   # 即存 log（不進 git）
├── docs/                       # 規劃書、作品理解手冊、效能實驗總結、方案評估
├── .streamlit/config.toml      # 深色主題色票
├── .vscode/tasks.json          # VS Code 任務「啟動門診系統」
├── demo_core.py                # 文字版示範
├── requirements.txt
├── CLAUDE.md                   # 開發規則
├── PROJECT_MAP.md              # 架構細節
├── CURRENT_STATE.md            # 完成狀態與數字驗證
└── ISSUES.md                   # 已知問題與待確認事項
```

### 相關文件

| 文件 | 內容 |
| --- | --- |
| `docs/plan.pdf` | 原始規劃書（任務 0 ~ 8；進度部分已過時） |
| `docs/作品理解手冊.pdf` | 給組員看的系統說明 |
| `docs/效能實驗總結.pdf` | 三個實驗的圖表與結論 |
| `docs/方案評估_三版.pdf` | 報告準備方案比較 |

---

## 10. 開發規則與已知注意事項

**規則**（詳見 `CLAUDE.md`）

- 課程要求自己實作資料結構：`core/` 不能用 `heapq`、`bisect`、`collections.deque`、`sortedcontainers`。只有實驗的對照組可以用 `sorted()`
- `core/` 裡不 `print`，一律 `return`，讓 Streamlit 顯示回傳值
- 畫面只呼叫 `AppointmentSystem` 的方法，不直接修改各個結構
- 效能實驗一律建立新的結構，不使用網頁 session 裡的系統
- 改動 `core/` 之後要跑 `python -m pytest tests -q`，全部通過才算完成

**注意事項**

- BST 一定要**先打亂再插入**，否則樹高會等於資料筆數
- `update_key` 會直接修改共用 Record 的 `risk`，所有結構看到的數值會同步改變。所以「確認會到」之後，首頁的歷史驗證圖也會有微小變動
- 同一個 Record 不要同時放進兩個 MaxHeap 又各自 `update_key`
- `top_k` 不會破壞原本的 heap
- 新預約的 `showed_up = None`（還沒看診），`validate_risk` 和 `build_calibration` 只使用載入的歷史資料
- 取消的預約會從 PatientBST 移除，之後替同一位病患新增預約時，這次取消不會算進過往未到次數
