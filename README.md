# 門診預約管理與未到診風險分析系統

> 資料結構期末專題｜Python 3.13 + Streamlit
> 資料結構全部自己手寫：`core/` 沒有使用 `heapq`、`bisect`、`collections.deque`、`sortedcontainers`

門診每 5 位預約病患，大約就有 1 位沒來（未到率 20.3%）。本專案用 **106,982 筆真實門診預約**，做出一套護理站用的預約系統，並用效能實驗量出「選對資料結構」實際差多少。

系統幫護理站做三件事：

1. **找出最可能不來的人**：依風險分數列出前 K 名，先電話關懷；確認會到的人就調降風險
2. **有人取消就立刻遞補**：候補隊伍最前面的人馬上補進當日名單
3. **估計今天大約幾人不會來**：作為超額預約的參考

---

## 目錄

| 部分 | 資料夾 | 內容 |
| --- | --- | --- |
| [一、資料](#一資料data) | `data/` | 原始資料集、操作紀錄（log） |
| [二、基礎結構與系統](#二基礎結構與系統core) | `core/` | 6 種手寫資料結構、風險計分、整合系統 `AppointmentSystem` |
| [三、效能實驗](#三效能實驗experiments) | `experiments/` | 3 個實驗程式與結果 CSV |
| [四、app 網頁](#四app-網頁app) | `app/`、`.streamlit/` | 6 頁 Streamlit 網頁 |
| [五、自動測試](#五自動測試tests) | `tests/` | 73 個 pytest 測試 |

```
noshow_system_work/
├── data/
│   └── healthcare_noshows.csv   # 原始資料（唯讀）
├── core/                        # 資料結構與系統
│   ├── record.py                # Record、讀檔清理、風險計分、校正表
│   ├── array_store.py           # Array（對照組）
│   ├── bst.py                   # BST（key = 掛號編號）
│   ├── patient_index.py         # PatientBST（key = 病患編號）
│   ├── linked_list.py           # Doubly Linked List
│   ├── max_heap.py              # Max-Heap
│   ├── queue_ll.py              # LinkedQueue、ArrayQueue（對照組）
│   ├── booking.py               # 掛號編號產生器、建立新預約
│   └── system.py                # AppointmentSystem：整合所有結構 + 即存 log
├── experiments/                 # 效能實驗
│   ├── common.py                # 抽樣、計時、CSV 格式
│   ├── exp1_search.py           # 實驗一：搜尋＋插入
│   ├── exp2_topk.py             # 實驗二：Top-K
│   ├── exp3_delete.py           # 實驗三：刪除＋Queue
│   ├── run_all.py               # 一次跑完三個實驗
│   └── results_exp1~3.csv       # 實驗結果
├── app/                         # Streamlit 網頁
│   ├── Home.py                  # 首頁
│   ├── common.py                # 共用：系統物件、版面元件、BST／Heap／Queue 圖
│   └── pages/                   # 1 預約查詢 ～ 5 效能分析
├── .streamlit/config.toml       # 網頁深色主題
├── tests/                       # 自動測試
├── demo_core.py                 # 不開網頁的文字版示範
├── requirements.txt
└── README.md
```

> 各資料夾的名稱和位置不能更改：程式是用「上一層資料夾」找 `data/` 和 `core/` 的。

---

## 快速開始

以下指令都在 `noshow_system_work` 資料夾裡執行。

```bash
pip install -r requirements.txt     # 安裝 pytest、streamlit、graphviz

streamlit run app/Home.py           # 開啟網頁（http://localhost:8501）
python -m pytest tests -q           # 執行 73 個測試，約 1 分鐘
python -m experiments.run_all       # 重跑三個實驗，約 5 分鐘，會覆蓋 experiments/results_exp*.csv
python demo_core.py                 # 不開網頁，用文字示範各個結構
```

> 測試環境：Python 3.13、Streamlit 1.67。網頁用到較新的 Streamlit 功能（例如 `width="stretch"`），版本太舊會出錯。

---

## 一、資料（`data/`）

### 資料集

來源：Kaggle「Medical Appointment No Shows」，巴西 Vitória 市公立門診，2016 年。

| 項目 | 數值 |
| --- | --- |
| 原始筆數 | 106,987 |
| 清理 | 刪掉等待天數為負數的 5 筆 |
| 清理後 | **106,982 筆**，共 27 個看診日 |
| 整體未到率 | 20.3% |
| 預設示範日 | 2016-06-06，共 4,528 人預約，實際 845 人沒來 |

欄位說明：

- `Showed_up = True` 代表**有到診**，和原始 Kaggle 檔的 `No-show` 欄位意思相反
- `Date.diff` 是等待天數（預約當天到看診當天）
- 區域名稱是葡萄牙文大寫，例如 `SÃO CRISTÓVÃO`，不是亂碼

`core/record.py` 的 `load_records()` 讀檔時會依序：清理資料 → 算出每位病患「這次之前的未到次數」 → 算出風險分數。

### 操作紀錄（log）

- 網頁上每次**新增、取消、確認會到、遞補**，都會把操作後的完整 Record 追加到 `data/logs/<看診日>.csv`，每寫一筆都呼叫 `flush()` 和 `os.fsync()`，當機也不會遺失
- 下次開網頁、第一次載入那一天時，系統會呼叫自己的方法重播 log，恢復上次的狀態
- `data/logs/` 會在第一次操作時自動建立；想從頭開始，刪掉這個資料夾即可
- 原始資料 `healthcare_noshows.csv` 永遠不會被修改（有測試驗證）

---

## 二、基礎結構與系統（`core/`）

### 6 種資料結構

| 結構 | 檔案 | 核心操作與複雜度 | 在系統裡負責 |
| --- | --- | --- | --- |
| Array | `array_store.py` | 線性搜尋 O(n)、二分搜尋 O(log n)；插入／刪除要搬移 O(n) | 對照組（實驗比較用） |
| BST | `bst.py` | 搜尋／插入／刪除平均 O(log n)；用迴圈實作，不用遞迴 | 依掛號編號查詢當日預約 |
| PatientBST | `patient_index.py` | 同 BST，key 換成病患編號；每個節點掛著該病患所有 Record | 查病患過往未到紀錄 |
| Doubly Linked List | `linked_list.py` | 已知節點時刪除 O(1)；走訪 O(n) | 當日名單、取消預約 |
| Max-Heap | `max_heap.py` | push／pop／update_key／remove O(log n)；top_k O(K log K) | 高風險前 K 名 |
| LinkedQueue | `queue_ll.py` | enqueue／dequeue O(1)，先進先出 | 候補隊伍 |

各結構的重點：

- **BST**：建樹前一定要**先打亂順序**再插入，依序插入會退化成一條鏈（樹高 = 筆數）。每個節點另外存 `ll_node`，記住這筆資料在 Linked List 裡的節點
- **Max-Heap**：存在陣列裡，索引 i 的小孩在 2i+1、2i+2。另有 `pos` 字典記錄「掛號編號 → 陣列位置」，所以 `update_key`、`remove` 不用從頭找。`top_k` 用另一個小 heap 只展開需要的節點，**不會破壞原本的 heap**
- **Doubly Linked List**：`append` 會回傳節點；拿到節點後，`delete_node` 只改前後 2 個指標
- **Queue**：LinkedQueue 只移動 head 指標；對照組 ArrayQueue 用 `list.pop(0)`，後面每一格都要往前搬

**搜尋類方法一律回傳 `(結果, 比較次數, 耗時ms)`**，網頁和實驗可以直接顯示。`core/` 裡不使用 `print`，一律用 `return` 回傳。

### 主要 API

| 類別／模組 | 方法 |
| --- | --- |
| `ArrayStore` | `linear_search(id)`、`linear_search_patient(pid)`、`binary_search(id)`、`delete(id)`、`append`、`sorted_copy`、`to_list` |
| `BST` | `insert(record, ll_node)`、`search(id)`、`search_path(id)`、`delete(id)`、`inorder()`、`height()` |
| `PatientBST` | `insert(record)`、`search(pid)`、`search_path(pid)`、`past_noshow(pid, before_day)`、`remove_record(record)`、`height()` |
| `DoublyLinkedList` | `append(record)` → 回傳節點、`delete_node(node)`、`find(id)`、`filter_by_day(day)`、`to_list`、`to_list_reverse` |
| `MaxHeap` | `push`、`pop`、`peek`、`top_k(k)`、`update_key(id, risk)`、`remove(id)`、`build_heap`、`is_valid` |
| `LinkedQueue`／`ArrayQueue` | `enqueue`、`dequeue`、`peek`、`is_empty`、`to_list` |
| `booking` | `IdGenerator(records).next()`、`make_appointment(patients, id_gen, patient_id=..., age=..., scheduled_day=..., appointment_day=...)` → dict |

### 風險計分（`record.py`）

**規則式計分（不是機器學習）**，總分 0～100，三個因素相加：

| 因素 | 條件 → 分數 |
| --- | --- |
| 等待天數（最高 45） | 0 天 → 0、1～7 天 → 30、8～14 天 → 40、15 天以上 → 45 |
| 過往未到次數（最高 35） | 0 次 → 0、1 次 → 20、2 次以上 → 35 |
| 年齡（最高 20） | 0～17 歲 → 14、18～35 歲 → 20、36～60 歲 → 10、60 歲以上 → 0 |

燈號：**紅 ≥ 70**、**黃 40～69**、**綠 < 40**。例如 25 歲、等了 42 天、以前爽約 3 次：45 ＋ 35 ＋ 20 ＝ 100 分（紅燈）。

用全部歷史資料驗證（`validate_risk`）：

| 燈號 | 人數 | 實際未到率 |
| --- | --- | --- |
| 🔴 紅 | 6,759 | 43.7% |
| 🟡 黃 | 59,123 | 27.5% |
| 🟢 綠 | 41,100 | 6.0% |

紅燈的未到率約是綠燈的 7 倍，所以這個分數可以拿來**排序**。使用時要注意：

- **分數不等於機率**：估算「預期未到人數」時，用 `build_calibration()` 建立校正表，把每個人的分數換成「歷史上同分者的實際未到率」再加總（`expected_noshow`）。2016-06-06 預估 957 人，實際 845 人
- **樣本內驗證**：設計規則和驗證用的是同一份資料，效果會被高估
- **簡訊不計分**：收到簡訊的人未到率（27.7%）反而比沒收到的（16.7%）高，因為簡訊多半發給等比較久的人。這是干擾因素造成的相關，不是因果

### 整合系統 `AppointmentSystem`（`system.py`）

**設計重點：每筆預約只有一個 `Record` 物件，所有結構存的都是它的參考，不是複本。** 所以 Heap 調降某人的風險後，名單和查詢頁看到的數字會一起更新。

| 屬性 | 結構 | 範圍 | 用途 |
| --- | --- | --- | --- |
| `roster` | Doubly Linked List | 當日 | 當日名單（依風險由高到低串起） |
| `bst` | BST | 當日 | 依掛號編號查詢；節點存 `roster` 的節點 |
| `heap` | Max-Heap | 當日 | 前 K 名高風險 |
| `array` | ArrayStore | 當日 | 對照組，和 BST 比較線性搜尋 |
| `waitlist` | LinkedQueue | 當日 | 候補隊伍（預設 5 人） |
| `patients` | PatientBST | 全部歷史資料 | 新增預約時查病患過往未到次數 |
| `id_gen` | IdGenerator | 全部 | 產生不重複的新掛號編號 |
| `calibration` | dict（分數 → 歷史未到率） | 全部 | 換算預估未到人數 |

每個操作會動到的結構：

| 操作 | 方法 | 步驟 | 主要複雜度 |
| --- | --- | --- | --- |
| 切換日期／區域 | `load_day` | 重建當日的 roster、bst、heap、array、waitlist；第一次載入時重播 log | O(n) |
| 查詢 | `search`／`compare_search` | BST 搜尋，同時用陣列線性搜尋做比較 | 平均 O(log n) vs O(n) |
| 前 K 名 | `top_risk(k)` | `heap.top_k` | O(K log K) |
| 確認會到 | `confirm_attend` | `heap.update_key` 把風險改成 0 → 往下沉 | O(log n) |
| 取消 | `cancel` | BST 找節點 → 用 `ll_node` 拆 roster 節點 → BST 刪除 → Heap 移除 → 陣列刪除 → PatientBST 移除 → 寫 log | 平均 O(log n)（陣列對照組 O(n)） |
| 遞補 | `refill` | `waitlist.dequeue` → 寫入 roster／bst／heap／array／patients → 寫 log | 平均 O(log n) |
| 新增 | `add` | PatientBST 查過往未到 → 算分 → 寫入所有結構 → 寫 log | 平均 O(log n) |
| 預估未到 | `expected_noshow` | 每人查校正表再加總 | O(n) |
| 一致性檢查 | `check_consistency` | 確認各結構人數相同、互相指得到、heap 性質成立、BST 中序遞增 | O(n log n) |

**取消時一定要先拆 Linked List、再刪 BST**：Linked List 節點的位置存在 BST 節點的 `ll_node` 裡，先刪 BST 就拿不到，只能從頭掃 Linked List，O(1) 會變回 O(n)。

其他設計細節：

- 新預約的 `showed_up = None`（還沒看診），`validate_risk`、`build_calibration` 只使用載入的歷史資料
- `update_key` 會直接改共用 Record 的 `risk`，所以「確認會到」之後，首頁的歷史驗證圖也會有微小變動
- 取消的預約會從 PatientBST 移除，之後替同一位病患新增預約時，這次取消不會算進過往未到次數
- BST 沒有自平衡：全部資料打亂後樹高 42（完全平衡約 17），最壞情況仍是 O(n)

---

## 三、效能實驗（`experiments/`）

每個實驗都建立**全新的結構**，不使用網頁裡的系統。

### 實驗設定（`common.py`）

| 項目 | 設定 |
| --- | --- |
| 資料量 | 從真實資料抽 1,000／10,000／50,000／106,982 筆 |
| 抽樣 | 固定 `seed=0`，每次抽到同一份樣本 |
| 重複次數 | 每組**最多** 1,000 次取平均；超過 3 秒（且已跑至少 5 次）就提早停止，實際次數記在 CSV 的 `runs` 欄 |
| 計時 | `time.perf_counter()`，只算操作本身，不算建立結構 |
| 指標 | 平均比較次數、平均搬移次數、平均耗時（ms） |
| 重現性 | 比較次數和搬移次數每次都一樣；耗時會隨電腦狀態小幅變動 |

| 實驗 | 比較對象 | 結果檔 |
| --- | --- | --- |
| 一：搜尋＋插入 | 線性 vs 二分 vs BST（再加依序插入的退化 BST）；排序陣列插入 vs BST 插入 | `results_exp1.csv` |
| 二：Top-K | Heap `top_k` vs `sorted()` 全排序 vs 重建 heap 再 pop；K = 10／100／1,000 | `results_exp2.csv` |
| 三：刪除＋Queue | 陣列刪除 vs BST + Linked List；ArrayQueue vs LinkedQueue | `results_exp3.csv` |

CSV 欄位：`experiment, method, n, k, runs, avg_ms, avg_comparisons, avg_moves`。

### 結果（全部 106,982 筆）

| 實驗 | 方法 | runs | 平均比較次數 | 平均搬移次數 | 平均耗時 |
| --- | --- | --- | --- | --- | --- |
| 搜尋 | 線性 | 325 | 59,981 | 0 | 9.24 ms |
| 搜尋 | 二分 | 1,000 | 15.8 | 0 | 0.0052 ms |
| 搜尋 | BST | 1,000 | 20.7 | 0 | 0.0031 ms |
| 搜尋 | 退化 BST（1 萬筆） | 1,000 | 4,628 | 0 | 0.40 ms |
| 插入 | 排序陣列 | 180 | 16.8 | 99,613 | 16.68 ms |
| 插入 | BST | 1,000 | 21.7 | 0 | 0.0030 ms |
| Top-10 | Heap `top_k` | 1,000 | 51 | — | 0.018 ms |
| Top-10 | `sorted()` 全排序 | 20 | 1,649,354 | — | 151.8 ms |
| Top-10 | 重建 heap 再 pop | 17 | 201,521 | — | 184.0 ms |
| 刪除 | 陣列 | 170 | 55,653 | 51,245 | 17.71 ms |
| 刪除 | BST + Linked List | 1,000 | 20.8 | 0 | 0.0032 ms |
| 出隊 | ArrayQueue（`pop(0)`） | 1,000 | 0 | 106,482 | 0.0126 ms |
| 出隊 | LinkedQueue | 1,000 | 0 | 0 | 0.00026 ms |

### 從結果可以看到

- **搜尋**：BST 比較次數約是線性搜尋的 1/2,900（20.7 vs 59,981）
- **二分搜尋查得快，但插入要搬家**：排序陣列每插入一筆平均要搬 99,613 次，BST 不用搬。名單會一直新增和取消，所以選 BST
- **BST 會退化**：依序插入時，1 萬筆就要比 4,628 次，所以建樹前一定要打亂
- **Top-10**：Heap 比較次數約是 `sorted()` 的 1/32,000，耗時約快 8,300 倍
- **刪除與出隊**：陣列的瓶頸是搬移（平均 5 萬～10 萬次），鏈結結構搬 0 次
- **反例一：Top-K 不是永遠比較快**。n = 1,000 時，K = 100：`sorted()` 0.31 ms、Heap 0.41 ms；K = 1,000：`sorted()` 0.46 ms、Heap 4.98 ms。K 接近 n 時 `top_k` 幾乎要展開整棵 heap，而 `sorted()` 是 C 語言實作。n ≥ 10,000 的所有組合都是 Heap 較快
- **反例二：出隊耗時只差約 48 倍**。`pop(0)` 由 C 一次複製整段記憶體，搬 10 萬次也只要 0.0126 ms；n = 1,000 時 ArrayQueue（0.000246 ms）甚至略快於 LinkedQueue（0.000266 ms）
- 因為耗時受電腦和 Python 實作影響，**結論以比較次數與搬移次數為主**，耗時只做輔助

> `demo_core.py` 印出的是單次測量（例如線性搜尋比較 53,492 次），和上表的 CSV 平均值不同，報告請引用 CSV。

---

## 四、app 網頁（`app/`）

網頁只呼叫 `AppointmentSystem` 的方法，不直接修改各個結構。系統物件存在 `st.session_state`，切換頁面時操作結果會保留。畫面採深色主題（`.streamlit/config.toml`），每頁下方有「技術面板」，把**使用的結構、這次實測的次數、理論複雜度**分開列出。

| 頁面 | 能做什麼 | 背後的結構 |
| --- | --- | --- |
| **首頁** | 選看診日與區域、紅黃綠燈號統計、預估未到人數、當日名單、風險分數驗證圖 | Doubly Linked List、校正表 |
| **1 預約查詢** | 依掛號編號（當日）或病患編號（全部歷史）查詢，畫出 BST 搜尋路徑，並和線性搜尋比較次數 | BST、PatientBST、Array |
| **2 風險關懷名單** | 用滑桿選 K，列出前 K 名高風險病患，每列可「確認會到」或「取消」；畫出 Heap 前 4 層 | Max-Heap |
| **3 候補與超額預約** | 預估今天幾人不會來、顯示候補隊伍、一鍵遞補 | LinkedQueue、校正表 |
| **4 新增預約** | 輸入病患編號，叫出過去的預約紀錄，算出風險後寫入所有結構，並顯示新預約排第幾名 | PatientBST、全部結構 |
| **5 效能分析** | 選擇實驗一～三，用長條圖和折線圖呈現 CSV 結果，可切換對數軸；並列出倍數、理論複雜度與原始數據表 | 只讀實驗 CSV |

Demo 前注意：

- 上台前確認 `data/logs/` 是空的（或不存在），否則會重播練習時的操作，名單人數和 Top-K 會不同
- 只開一個瀏覽器分頁：每個分頁都是獨立的系統，但共用同一個 log 資料夾

---

## 五、自動測試（`tests/`）

```bash
python -m pytest tests -q        # 73 passed
```

| 檔案 | 測試數 | 範圍 |
| --- | --- | --- |
| `test_core.py` | 29 | Record、Array、BST、Doubly Linked List、Max-Heap、Queue |
| `test_booking.py` | 10 | PatientBST、新增預約 |
| `test_system.py` | 18 | 8 個整合情境、log 重播、原始 CSV 沒有被修改 |
| `test_experiments.py` | 5 | 用小資料量跑三個實驗 |
| `test_app.py` | 11 | Streamlit AppTest：6 頁都能開啟；首頁載入、確認、取消、遞補、新增都正常 |

整合情境（`test_system.py`），每個會改資料的操作之後都會呼叫 `check_consistency()`：

1. 載入某天查 Top-3 → 三人風險由高到低
2. 取消第 1 名 → 各結構都少一人，Top-1 換人
3. 取消後遞補 → 人數恢復，候補少一人
4. 候補已空時遞補 → 回傳提示，不會出錯
5. 對 Top-3 的第 2 名確認會到 → 他從 Top-3 消失
6. 新增一筆高風險預約 → 出現在 Top-K
7. 取消不存在的編號、同一筆取消兩次 → 回傳錯誤訊息
8. 連續取消＋遞補 50 次 → 一致性檢查全部通過

測試的 log 一律寫到 pytest 的暫存資料夾（`tmp_path`），不會動到 `data/logs/`。手動開網頁測試時，也可以設定環境變數 `NOSHOW_LOG_DIR`，把 log 改寫到其他資料夾。

---

## 限制與未來改進

- 風險分數是規則式、樣本內驗證，分數不等於機率；未來可用其他年份的資料做外部驗證
- BST 沒有自平衡，最壞會退化成 O(n)；可改用 AVL 樹或紅黑樹
- 實驗耗時受電腦影響，CSV 沒有記錄硬體環境；結論以比較次數與搬移次數為主
