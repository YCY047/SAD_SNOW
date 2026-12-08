# SAD 諮商劇本：產生結果與過濾

這個資料夾是 SAD（季節性情緒困擾）諮商劇本的正式版，包含產生的劇本、兩階段過濾的程式與結果，以及最終劇本。

**最終劇本：`4_final/final.jsonl`（或 `final.csv`，可用 Excel 開）。**

## 流程與數量

| 步驟 | 內容 | 數量 |
|---|---|---|
| 1. 劇本產生 | 50 個個案 × 3 個 CBT 技巧 × 3 種個案態度（positive / neutral / negative），由 Claude Sonnet 產生 | 450 |
| 2. 第一階段：規則過濾 | 輪數 20–35（以 Counselor 發言次數計），每行都以 `Counselor:` 或 `Client:` 開頭 | 450 通過，0 刪除 |
| 3. 第二階段：CTRS 評分 | 由 Claude Haiku 評 6 個 CTRS 指標，每個指標 0–6 分，每段劇本呼叫 6 次。只給評分模型看對話，不給接案表、計畫或態度 | 450 段都評完 |
| 4. 最終過濾 | 每種態度分開處理：以排在 75% 位置那段的平均分為切點，保留平均分 ≥ 切點的所有劇本（同分全部保留） | **保留 395，刪除 55** |

### 最終各態度的切點與保留數

| 態度 | 切點（保留平均分 ≥） | 保留 |
|---|---|---|
| positive | 5.000 | 136 / 150 |
| neutral | 4.833 | 134 / 150 |
| negative | 4.667 | 125 / 150 |
| 合計 | | 395 / 450 |

50 個個案都有保留劇本，每個個案保留 4–9 段（滿分 9 段）。

### CTRS 的 6 個指標
understanding、interpersonal_effectiveness、collaboration（一般諮商能力），以及 guided_discovery、focus、strategy（CBT 專業能力）。每個指標的問題和評分標準都加入了 SAD 的判斷內容，見 `prompt/ctrs_criteria_sad.md`。

### 正式版使用的評分模板（relaxed）
以原本的 CTRS 評分模板（`prompt/ctrs_evaluation.md`）為基礎，拿掉這一句：
"If there is any deficiency, no matter how minor, assign a score of 4 or lower."

原因是原版模板讓 81% 的單項分數都落在 4 分，門檻 5.0 時 450 段全部被刪，分數幾乎無法區分劇本好壞。

### 為什麼每種態度分開過濾
不管用哪個模板，negative 態度的劇本平均分都比較低。如果用單一門檻，例如 5.0，過濾後態度比例會嚴重失衡：positive 136 段、neutral 87 段、negative 57 段。

另外測了一個加上「只評諮商師、不因個案抗拒扣分」的模板（therapist_only），差距沒有縮小。所以這個差距不是評分模型把個案態度算到諮商師頭上，而改用每種態度分開過濾，讓三種態度保持平衡。

## 資料夾內容

```
1_dialogues/                       產生的劇本（由專案根目錄的 generate_dialogues.py 寫入）
  dialogues_claude-sonnet.jsonl      450 段劇本（含 raw 原文與逐句 dialogue）
  dialogues_claude-sonnet.csv        同上，CSV 版
  plans_claude-sonnet.jsonl          產生劇本時用的諮商計畫

2_stage1/                          第一階段：規則過濾
  pass.jsonl                         通過（450）
  reject.jsonl                       刪除（0，空檔）

3_stage2/                          第二階段：CTRS 評分，每個模板一個資料夾
  relaxed/                           ★ 正式版
    scores.jsonl                       每段的 6 個分數、評分理由、平均分
    pass.jsonl / reject.jsonl          用單一門檻 5.0 切分的結果（參考用，最終結果見 4_final）
    run.log                            執行記錄
  strict/                            原版模板（比較用），450 段
  therapist_only/                    只評諮商師的模板（比較用），前 90 段

4_final/                           ★ 最終結果
  final.jsonl                        最終 395 段（原始欄位 + ctrs_scores、ctrs_mean、ctrs_cutoff 等）
  final.csv                          同上，一段一列
  final_rejected.jsonl               被刪的 55 段

prompt/                            CTRS 評分模板（strict / relaxed / therapist_only）與 SAD 版指標

filter_stage1_rules.py             第一階段
filter_stage2_ctrs.py              第二階段評分
filter_stage2_final.py             最終分層過濾（讀 3_stage2/relaxed/scores.jsonl，寫 4_final/）
compare_stage2_templates.py        比較不同模板的分數

_old_tests/                        早期測試與中間產物（Qwen 測試劇本、分批執行記錄、備份），沒有用在正式結果
```

## 重跑方式
在專案根目錄或這個資料夾裡都可以執行：

```powershell
python sad_dialogues/filter_stage1_rules.py
python sad_dialogues/filter_stage2_ctrs.py --provider claude-cli --template relaxed
python sad_dialogues/filter_stage2_final.py
python sad_dialogues/compare_stage2_templates.py --templates strict relaxed therapist_only
```

- 第二階段的分數會存起來，已經評過的不會重評。再跑一次只會重新切分，不會呼叫評分模型。
- `filter_stage2_final.py` 只讀取現有分數，不會呼叫評分模型。
- 劇本產生的程式 `generate_dialogues.py` 留在專案根目錄，因為它還要讀 `data/` 的接案表和技巧資料，但它的輸出會寫到 `1_dialogues/`。

## 分數檔的欄位（`3_stage2/*/scores.jsonl`）
`key`（row_id-technique_idx-attitude）、`scores`（6 個指標的分數）、`explanations`（評分理由）、`mean`（平均分）、`judge_model`（評分模型）、`complete`（6 個指標是否都有分數）。

`strict/scores.jsonl` 另外有 1 筆 `judge_model` 為 `test1` 的紀錄，是早期用實驗室 Qwen 的測試。所有分析都只讀 `haiku` 的分數，不受影響。
