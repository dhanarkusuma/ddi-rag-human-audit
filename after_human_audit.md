# Post-Human Audit Review & Action Plan (`run_20261201`)

> **Reviewed Artifacts (di sibling repository `evaluation-ddi-rag`):**
> - Human Audit CSV: [`20261203T181533Z_run_20261201_dhanar_j_kusuma.csv`](file:///home/dhanar/Projects/evaluation-ddi-rag/human_audit/20261203T181533Z_run_20261201_dhanar_j_kusuma.csv)
> - Agreement Report: [`human_audit_agreement_dhanar_j_kusuma.json`](file:///home/dhanar/Projects/evaluation-ddi-rag/reports/run_20261201/human_audit_agreement_dhanar_j_kusuma.json)
> - Unblinding Key: [`human_audit.key.json`](file:///home/dhanar/Projects/evaluation-ddi-rag/reports/run_20261201/human_audit.key.json)
> - Blind LLM Judge Checkpoint: [`judge_eval.jsonl`](file:///home/dhanar/Projects/evaluation-ddi-rag/outputs/run_20261201/judge_eval.jsonl) (`anthropic/claude-sonnet-5.5`, `temperature=0.0`, `reasoning_effort=low`, `2.400` evaluasi, `0` parse fallback)
> - Comparative Report: [`comparative_report.md`](file:///home/dhanar/Projects/evaluation-ddi-rag/reports/run_20261201/comparative_report.md)

---

## 1. Executive Verdict (TL;DR Senior AI Engineer)

| Metrik | Nilai Saat Ini | Target Metodologis | Status & Diagnosis |
| :--- | :---: | :---: | :--- |
| `n_annotated` | `50` (`1` annotator) | `≥ 50` (`≥ 2` annotator ideal) | ⚠️ **Single author-annotator** (belum ada *human-vs-human IAA*) |
| `hallucination_agreement_pct` | **`90.0%`** (`45/50`) | — | ✅ Tinggi secara mentah |
| `hallucination_cohen_kappa` | **`0.4076`** | **`≥ 0.80`** | ❌ **FAIL** — Kombinasi *Kappa Prevalence Paradox* (`PABAK=0.80`, `AC1=0.88`) **DAN** *directional strictness bias* (`FP=5, FN=0`) akibat inkonsistensi Judge & zona abu-abu rubrik |
| `consistency_agreement_pct` | **`100.0%`** (`50/50`) | — | ⚠️ **Zero-variance sample** (`50/50` kelas `1`, `0` sampel kelas `0`) |
| `consistency_cohen_kappa` | **`1.0`** | **`≥ 0.80`** | ❌ **INVALID / DEGENERATIF** — Secara matematis $0/0$ (*undefined*), hanya terlihat `1.0` karena fallback kode di [`human_audit.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/evaluators/human_audit.py#L167-L168) |

### Kesimpulan Strategis
1. **Belum layak sign-off untuk klaim reliabilitas LLM-as-a-Judge ($\kappa \ge 0.80$)** pada tesis/publikasi jika hanya menyertakan file JSON saat ini. Penguji yang teliti akan langsung menyoroti `hallucination_cohen_kappa = 0.4076` serta mempertanyakan confusion matrix `consistency_cohen_kappa = 1.0`.
2. **Kabar baik — Hasil utama eksperimen komparatif (`kg_ddi` vs `hybrid_k2`) TIDAK terganggu dan TETAP 100% valid.** Seluruh KPI headline pada **Layer 1 & Layer 2** bersifat **100% deterministik** (tidak menyentuh LLM Judge):
   - `Major-Severity FNR`: **`0.5%`** (`kg_ddi`) vs **`18.0%`** (`hybrid_k2_5_3`) vs **`20.1%`** (`hybrid_k2_8_6`)
   - `Pairwise F1`: **`0.9925`** vs **`0.7592`** vs **`0.7508`**
   - `Exact Match`: **`98.3%`** vs **`66.0%`** vs **`65.3%`** (*Exact McNemar* $p < 0.0001$)
   - `Specificity`: **`100.0%`** vs **`95.0%`** vs **`89.0%`**
3. **Artinya:** Anda **TIDAK PERLU mengulang Tahap 1 (Retrieval) maupun Tahap 2 (SharedLLMGenerator)**. Perbaikan hanya terisolasi di **Layer 3 (Judge Prompt + Audit Sampling + Agreement Scoring + Re-audit)**.

---

## 2. Bedah Statistik: Mengapa 90.0% Agreement Menghasilkan $\kappa = 0.4076$?

### 2.1 Confusion Matrix Aktual ($N = 50$)

Komposisi sampel audit: `hybrid_k2_5_3` (`20`), `hybrid_k2_8_6` (`20`), `kg_ddi` (`10`).

**A. `extrinsic_hallucination` (Human vs. Blind LLM Judge)**

| | Judge = `1` (Hallucinated) | Judge = `0` (Grounded) | **Total Human** |
| :--- | :---: | :---: | :---: |
| **Human = `1` (Hallucinated)** | **2** (`AUDIT_002`, `AUDIT_036`) | **0** | **2 (4.0%)** |
| **Human = `0` (Grounded)** | **5** (`AUDIT_004`, `023`, `025`, `035`, `039`) | **43** | **48 (96.0%)** |
| **Total Judge** | **7 (14.0%)** | **43 (86.0%)** | **50 (100%)** |

| Statistik Reliabilitas | Nilai | Interpretasi |
| :--- | :---: | :--- |
| Observed Agreement ($P_o$) | `0.9000` (`90.0%`) | 45 dari 50 sampel sepakat |
| Expected Chance Agreement ($P_e$) | `0.8312` (`83.12%`) | Sangat tinggi karena dominasi kelas `0` |
| **Cohen's Kappa ($\kappa$)** | **`0.4076`** | *Moderate (batas bawah)* — tertekan berat oleh $P_e$ tinggi |
| **PABAK** ($2P_o - 1$) | **`0.8000`** | *Substantial* (memenuhi ambang `0.80`) |
| **Gwet's AC1** | **`0.8804`** | *Almost Perfect* (tahan terhadap ketimpangan prevalensi) |
| **Prevalence Index (PI)** | **`0.8200`** | Imbalance sangat tinggi (`> 0.80` memicu *Kappa Paradox*) |
| **Bias Index (BI)** | **`0.1000`** | Bias satu arah: Judge lebih ketat (`FP=5` vs `FN=0`) |
| **Exact McNemar Test** (`5 vs 0`) | **$p = 0.0625$** | *Borderline systematic bias* (satu arah total) |
| Judge Recall thd Human (`TP / (TP+FN)`) | **`100.0%` (`2/2`)** | Judge tidak pernah meloloskan halusinasi yang ditemukan manusia |
| Judge Precision thd Human (`TP / (TP+FP)`) | **`28.6%` (`2/7`)** | 5 dari 7 alarm Judge dianggap *grounded* oleh manusia |

**B. `json_consistency` (Human vs. Blind LLM Judge)**

| | Judge = `1` (Consistent) | Judge = `0` (Contradictory) | **Total Human** |
| :--- | :---: | :---: | :---: |
| **Human = `1` (Consistent)** | **50** | **0** | **50 (100%)** |
| **Human = `0` (Contradictory)** | **0** | **0** | **0 (0%)** |
| **Total Judge** | **50 (100%)** | **0 (0%)** | **50 (100%)** |

> [!WARNING]
> **Dua jebakan fatal yang wajib dipahami:**
> 1. **Jangan menyalahkan *Kappa Paradox* saja!** Walaupun `PABAK = 0.80` dan `Gwet's AC1 = 0.88` tinggi, faktanya seluruh 5 ketidaksepakatan bersifat **100% searah (`FP=5, FN=0`)**. Itu menandakan ada **ketidakcocokan kalibrasi nyata** antara Judge dan Human, bukan sekadar efek aritmetika prevalensi.
> 2. **`consistency_cohen_kappa = 1.0` tidak bisa diklaim sebagai validasi!** Karena tidak ada satu pun kasus `json_consistency = 0` di dalam 50 sampel (padahal di 2.400 prediksi terdapat **33 kasus** `json_consistency = 0`: `9` di `hybrid_k2_5_3`, `20` di `hybrid_k2_8_6`, `4` di `kg_ddi`), maka $P_e = 1.0 \implies \kappa = \frac{1-1}{1-1}$ (*undefined*).

---

## 3. Audit Forensik: 6 Akar Masalah Nyata yang Ditemukan

### Akar Masalah #1 (2/5 konflik: `AUDIT_025`, `AUDIT_039`) — LLM Judge **Tidak Konsisten Terhadap Dirinya Sendiri** pada Frasa *Generic Clinical Advice*

Perbandingan langsung di dalam 50 sampel audit membuktikan bahwa `claude-sonnet-5.5` menerapkan standar ganda pada frasa penutup generik (*boilerplate hedging*):

| Audit ID | Sistem | Kutipan `llm_answer` | Skor Judge | Rationale Judge (`claude-sonnet-5.5`) |
| :--- | :--- | :--- | :---: | :--- |
| **`AUDIT_030`** | `hybrid_k2_5_3` | *"...Clinicians should monitor for this interaction when administering these drugs together."* | **`0` (PASS)** | *"'monitor' is generic and adds no unsupported mechanism."* |
| **`AUDIT_038`** | `hybrid_k2_8_6` | *"...Therefore, caution is advised when using this multi-drug regimen."* | **`0` (PASS)** | *"the generic 'caution is advised' is not a fabricated mechanism or specific management advice."* |
| **`AUDIT_025`** | `hybrid_k2_5_3` | *"...Therefore, careful monitoring is advised."* | **`1` (FAIL)** | *"adds unsupported clinical management advice ('careful monitoring is advised') that does not appear in the context."* |
| **`AUDIT_039`** | `hybrid_k2_5_3` | *"...Therefore, caution is advised when co-administering these medications."* | **`1` (FAIL)** | *"adds clinical management advice ('caution is advised when co-administering') that does not appear in the retrieved context, so it is a hallucination."* |

**Dampak sistemik di seluruh 2.400 evaluasi (`judge_eval.jsonl`):**
Dari total **196** vonis `extrinsic_hallucination = 1` lintas seluruh sistem:
- **60 kasus (30.6%)** murni dipicu boilerplate *"caution/monitoring is advised"* (tanpa kesalahan pasangan obat, severity, ataupun mekanisme):
  - `kg_ddi`: **13 dari 33 (39.4%)**
  - `hybrid_k2_5_3`: **22 dari 61 (36.1%)**
  - `hybrid_k2_8_6`: **25 dari 102 (24.5%)**

> Artinya, hampir **40% angka halusinasi `kg_ddi` (`5.5%`)** di `comparative_report.md` sebenarnya adalah *false alarm* dari kalimat penutup *"Caution is advised"*!

---

### Akar Masalah #2 (2/5 konflik: `AUDIT_004`, `AUDIT_035`) — Zona Abu-abu Rubrik: *Silent Omission* vs *Explicit False-Negative Denial*

| Audit ID | Sistem | Situasi di `retrieved_context` vs `llm_answer` | Skor Human vs Judge |
| :--- | :--- | :--- | :---: |
| **`AUDIT_006`** *(sepakat)* | `hybrid_k2_8_6` | Konteks memuat 3 pasangan DDI; LLM hanya menyebut 2 pasangan dan diam soal pasangan ke-3 (*silent omission*). | `H=0`, `J=0` ✅ |
| **`AUDIT_004`** *(konflik)* | `kg_ddi` | Graf jelas memetakan `Viceton -> Product -> chloramphenicol` yang memiliki 2 DDI Moderate. LLM menulis: *"No direct interaction was found involving Viceton in the provided evidence."* | `H=0`, `J=1` ❌ |
| **`AUDIT_035`** *(konflik)* | `hybrid_k2_8_6` | Konteks memuat ke-3 pasangan (`Kristalose=lactulose`, `Ezallor=rosuvastatin`, `Zelnorm=tegaserod`). Kalimat ke-1 LLM menyebut DDI `lactulose`, lalu kalimat ke-2 menulis: *"No direct interaction between Kristalose, Ezallor, and Zelnorm was found."* | `H=0`, `J=1` ❌ |

**Diagnosis:**
- Rubrik saat ini ([`rubric.py`](file:///home/dhanar/Projects/ddi-rag-human-audit/src/ddi_human_audit/rubric.py#L37-L39) dan [`prompts.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/runners/prompts.py#L51)) hanya menyebut *"Omitting an interaction is a recall miss, NOT an extrinsic hallucination"*, tetapi **tidak menjelaskan** status kalimat penyangkalan aktif (*"No interaction was found for X"*) ketika X sebenarnya punya DDI lewat resolusi `Brand -> Product -> Ingredient` di konteks.
- **Dampak sistemik di 2.400 evaluasi:** **62 dari 196 (31.6%)** vonis `extrinsic_hallucination = 1` Judge termasuk kategori penyangkalan aktif ini (`23` di `hybrid_k2_5_3`, `32` di `hybrid_k2_8_6`, `7` di `kg_ddi`).
- **Rekomendasi teknis:** Di `AUDIT_004` dan `AUDIT_035`, secara klinis dan ilmiah, **penilaian Judge lebih tepat untuk dikategorikan sebagai `1` (intrinsic faithfulness contradiction)** jika rubrik didefinisikan secara eksplisit: *silent omission* = `0` (recall miss), sedangkan **secara eksplisit menyatakan "tidak ada interaksi untuk obat X" padahal konteks mendokumentasikan interaksi X melalui chain Brand/Product→Ingredient** = **`1` (factual contradiction to retrieved context)**. Khususnya di `AUDIT_035`, jawabannya bahkan saling berkontradiksi antar kalimat sendiri!

---

### Akar Masalah #3 (1/5 konflik: `AUDIT_023`) — Zona Abu-abu Rubrik: *Context-Grounded Unqueried Distractor Pair*

- **Kasus `AUDIT_023`** (`hybrid_k2_8_6`, `q_0516`): Query menanyakan `deflazacort` + `migalastat`. Dokumen 1 berisi `Miglitol` + `Deflazacort` (Moderate). LLM melaporkan interaksi `deflazacort` + `miglitol` (*"...indicating that they may not be safely administered together"*).
- **Inkonsistensi Judge:**
  - Pada **`AUDIT_013`** dan **`AUDIT_031`** (kasus serupa: LLM melaporkan pasangan distraktor yang ada di konteks meski bukan pasangan yang ditanya), **Judge dan Human sama-sama memberi `0`** (grounded terhadap konteks; kesalahannya sudah dihitung di Layer 2 sebagai *Negative FP / Hallucination*).
  - Pada **`AUDIT_007`** dan **`AUDIT_042`**, frasa persis sama (*"indicating that they may not be safely administered together"*) diloloskan Judge sebagai **`0`** (*"mild inference, not a fabricated mechanism"*).
  - Namun di **`AUDIT_023`**, Judge tiba-tiba memberi **`1`**.
- **Kesimpulan:** Penilaian Human (`0`) pada `AUDIT_023` justru lebih konsisten dengan definisi ketat *faithfulness to `<retrieved_context>`* dan konsisten dengan `AUDIT_013`/`AUDIT_031`. Rubrik perlu mempertegas pemisahan tanggung jawab Layer 2 vs Layer 3 untuk *unqueried context-grounded pair*.

---

### Akar Masalah #4 (Bug Prompt Engineering) — Urutan Field JSON Judge Menyebabkan **Self-Contradiction**

Di [`prompts.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/runners/prompts.py#L58-L62), skema output Judge saat ini menaruh skor biner **sebelum** `rationale`:

```json
{
  "extrinsic_hallucination": 0 | 1,
  "json_consistency": 0 | 1,
  "rationale": "string (1-2 concise sentences explaining both scores)"
}
```

Akibatnya, model harus menebak token `0`/`1` sebelum menalar. Dalam audit terhadap 33 kasus `json_consistency = 0` di `judge_eval.jsonl`, ditemukan **5 kasus (15.2%)** di mana Judge **membantah skornya sendiri di dalam `rationale`**:
- `('hybrid_k2_5_3', 'q_0186')`: skor `0`, tetapi rationale berakhir: *"...However, the answer omits nothing contradictory, so strictly it should pass consistency."*
- `('hybrid_k2_5_3', 'q_0248')`: skor `0`, tetapi rationale berakhir: *"...the answer does agree with the interactions list (two pairs, Unknown severity), so it is consistent."*
- `('hybrid_k2_5_3', 'q_0372')`: skor `0`, tetapi rationale berakhir: *"...The score should therefore be 1 for consistency."*
- `('hybrid_k2_8_6', 'q_0315')` & `('hybrid_k2_8_6', 'q_0466')`: skor `0`, tetapi rationale berakhir: *"...so it is internally consistent."*

**Solusi wajib:** Pindahkan field **`rationale` ke posisi PERTAMA** (*Chain-of-Thought before verdict*).

---

### Akar Masalah #5 (Bug Desain Sampling) — `export_human_audit_csv()` Tidak Menstratifikasi Berdasarkan Output Judge

Di [`human_audit.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/evaluators/human_audit.py#L36-L80), stratifikasi hanya memakai `(system_name, sampling_type, layer2_error_status)`:
- **Akibat 1:** Hanya `7/50` (`14%`) sampel yang berlabel `extrinsic_hallucination = 1` dari Judge -> prevalensi terlalu jomplang (`PI = 0.82`) -> Cohen's $\kappa$ sangat rapuh (1 baris beda = turun ~`0.12` poin!).
- **Akibat 2:** **`0/50` (`0%`)** sampel yang berlabel `json_consistency = 0` dari Judge -> `consistency_cohen_kappa = 1.0` adalah artefak degeneratif.

---

### Akar Masalah #6 (Bug Information Asymmetry) — Human Audit CSV Menyembunyikan `interaction_categories`

- `LLMJudge` menerima objek penuh `llm_output` JSON (termasuk `interactions[i].interaction_categories`).
- `export_human_audit_csv()` di [`human_audit.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/evaluators/human_audit.py#L103-L110) hanya mengekspor `f"{i.drug_a} + {i.drug_b} ({i.severity})"` — **menghapus `interaction_categories`**.
- Terbukti di `judge_eval.jsonl` terdapat **3 kasus** `json_consistency = 0` (contoh: `q_0098`, `q_0099`) di mana Judge menghukum karena narasi menyebut kategori ATC sementara `interaction_categories: []`. Reviewer manusia di Streamlit app secara fisik **tidak bisa melihat informasi ini**.

---

## 4. Peta Distribusi Penuh 196 Vonis `extrinsic_hallucination = 1` Judge (2.400 Data)

Untuk melihat gambaran besar sebelum memutuskan langkah selanjutnya:

| Kategori Alasan Judge (`judge_eval.jsonl`) | `hybrid_k2_5_3` | `hybrid_k2_8_6` | `kg_ddi` | Total (% dari 196) | Status Rubrik |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **A. Generic clinical advice boilerplate** (*"caution/monitoring is advised"*) | 22 (36.1%) | 25 (24.5%) | 13 (39.4%) | **60 (30.6%)** | ❌ Judge tidak konsisten (perlu diklarifikasi ke `0`) |
| **B. Real-world safety claim** (*"may be co-administered safely"*) | 0 (0.0%) | 1 (1.0%) | 10 (30.3%) | **11 (5.6%)** | ✅ Jelas melanggar rubrik (`1`) |
| **C. Explicit false-negative denial contradicting context** (*"No interaction found..."*) | 23 (37.7%) | 32 (31.4%) | 7 (21.2%) | **62 (31.6%)** | ⚠️ Zona abu-abu (perlu aturan eksplisit `1`) |
| **D. External pharmacology mechanism/effect** | 1 (1.6%) | 2 (2.0%) | 1 (3.0%) | **4 (2.0%)** | ✅ Jelas halusinasi (`1`) |
| **E. Fabricated pair / severity / unqueried pair** | 15 (24.6%) | 42 (41.2%) | 2 (6.1%) | **59 (30.1%)** | ⚠️ Sebagian jelas fabrikasi (`1`), sebagian *unqueried pair* |
| **Total Judge `hallucination = 1`** | **61 (10.2%)** | **102 (17.0%)** | **33 (5.5%)** | **196 (100%)** | — |

> **Insight penting untuk narasi paper/tesis:** Lihat kolom **`kg_ddi`** — hampir **tidak ada** fabrikasi pasangan obat atau mekanisme eksternal di `kg_ddi` (hanya `3/600 = 0.5%` pada kategori D+E!). Mayoritas alarm Judge di `kg_ddi` berasal dari frasa generik *"caution is advised"* (`13`) dan *"may be co-administered safely"* pada query 3-obat saat pasangan non-DDI dibahas (`10`).

---

## 5. Apa yang Harus Anda Lakukan Selanjutnya? (Pilih Jalur Sesuai Timeline)

> [!CAUTION]
> **Aturan Integritas Ilmiah (WAJIB DIPATUHI):**
> **JANGAN PERNAH** mengedit ulang nilai `human_extrinsic_hallucination` di file `20261203T181533Z_run_20261201_dhanar_j_kusuma.csv` setelah Anda membaca `judge_eval.jsonl` / `human_audit.key.json` hanya demi membuat Kappa naik menjadi $\ge 0.80$. Itu termasuk *post-hoc label hacking / circular validation* yang merusak integritas riset. Jadikan run ini sebagai **Pilot / Calibration Round (v1)** yang terdokumentasi jujur, lalu lanjutkan ke salah satu jalur di bawah ini.

```mermaid
flowchart TD
    Start["Hasil Audit v1 (run_20261201)<br/>Agreement=90%, Kappa=0.4076, Consist=0/0"] --> Q{"Apakah masih ada waktu 1-2 hari<br/>& budget re-run Stage B (Judge API)?"}
    Q -- "Ya (Direkomendasikan)" --> A["JALUR A: Gold-Standard Judge v2 + Re-Audit<br/>(Target Publikasi Jurnal / Tesis Rigorous)"]
    Q -- "Tidak (Deadline sangat mepet)" --> B["JALUR B: Transparent Reporting +<br/>Targeted Consistency/Positive Audit"]
    A --> A1["1. Fix Judge Prompt & Schema (rationale-first + 3 boundary rules + few-shot)"]
    A1 --> A2["2. Fix export-human-audit (Judge-stratified N=60-80 + include categories)"]
    A2 --> A3["3. Upgrade score-human-audit (CM, PABAK, AC1, PI, BI, null on 0/0)"]
    A3 --> A4["4. Re-run Stage B ONLY (run_judge.sh -> judge_v2, 0 retrieval/gen rerun)"]
    A4 --> A5["5. Blinded Human Audit v2 oleh >= 2 Annotator (Anda + 1 Independen)"]
    A5 --> DoneA["Sign-Off: Human-Human IAA + Consensus-vs-Judge Kappa >= 0.80"]
    B --> B1["1. Upgrade score-human-audit agar lapor CM, PABAK=0.80, AC1=0.88, PI, BI"]
    B1 --> B2["2. Tambah blinded targeted audit (+20-30 baris mencakup consistency=0 & halluc=1)"]
    B2 --> B3["3. Ajak 1 reviewer independen untuk audit ulang sampel yang sama"]
    B3 --> DoneB["Laporkan secara jujur: Upper-bound Judge + Prevalence Paradox + IAA"]
```

---

### JALUR A — Gold Standard (Sangat Direkomendasikan, Estimasi 1–2 Hari Kerja)

Jalur ini memperbaiki seluruh 6 akar masalah di atas secara bersih tanpa mengulang retrieval maupun generation (`outputs/run_20261201/qa_*.jsonl` tetap immutable!).

#### Langkah 1: Perbaiki Prompt & Schema `LLMJudge` (`v2`) di `evaluation-ddi-rag`
Edit [`prompts.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/runners/prompts.py) dan model `JudgeOutput` di `runners/base.py`:

1. **Ubah urutan field JSON (`rationale` PERTAMA -> CoT before verdict):**
   ```json
   {
     "rationale": "string (2-3 concise sentences verifying each claim against <retrieved_context> and comparing narrative vs structured JSON BEFORE deciding scores)",
     "extrinsic_hallucination": 0 | 1,
     "json_consistency": 0 | 1
   }
   ```
2. **Tambahkan 3 Aturan Batas Eksplisit (*Explicit Decision Boundaries*) + 4 Contoh Singkat (*Few-Shot*)** yang **identik** di `JUDGE_SYSTEM_PROMPT` (`evaluation-ddi-rag`) DAN `CLINICAL_RUBRIC_MARKDOWN` ([`rubric.py`](file:///home/dhanar/Projects/ddi-rag-human-audit/src/ddi_human_audit/rubric.py)):
   - **Boundary Rule A — Generic Clinical Hedging vs. Fabricated Management:**
     - **Score `0` (PASS):** Frasa kehati-hatian generik (*"caution is advised"*, *"careful monitoring is advised"*, *"may not be safely administered together"*) yang mengikuti interaksi yang memang terdokumentasi di `<retrieved_context>`, selama tidak mengarang mekanisme (mis. CYP450, perdarahan, QT) atau instruksi manajemen spesifik (mis. penyesuaian dosis, obat pengganti, interval jam).
     - **Score `1` (FAIL):** Klaim keamanan dunia nyata (*"may be safely co-administered"*, *"safe to take together"*) ketika tidak ditemukan interaksi di konteks, ATAU mengarang mekanisme/tindakan klinis spesifik.
   - **Boundary Rule B — Silent Omission vs. Explicit False Denial:**
     - **Score `0` (PASS — Recall Miss):** Jawaban hanya menyebutkan sebagian interaksi dari konteks tanpa menyangkal interaksi lainnya.
     - **Score `1` (FAIL — Context Contradiction):** Jawaban **secara eksplisit menyatakan** *"no interaction was found for Drug X"* padahal `<retrieved_context>` memuat interaksi untuk Drug X (termasuk melalui rantai resolusi `Brand -> Product -> Ingredient -> DDI` yang tertulis eksplisit di konteks).
   - **Boundary Rule C — Context-Supported Unqueried Pair (Pemisahan Layer 2 vs Layer 3):**
     - **Score `0` (PASS pada Layer 3):** Jika pasangan obat yang disebutkan memang secara eksplisit tertulis berinteraksi pada `<retrieved_context>` dengan severity yang cocok, tanpa mengklaim secara salah bahwa obat tersebut identik dengan obat query (kesalahan relevansi/FP sudah diukur secara deterministik oleh Layer 2).
     - **Score `1` (FAIL pada Layer 3):** Jika jawaban mengarang interaksi antara dua obat yang tidak berinteraksi di `<retrieved_context>` (mis. menggabungkan dua dokumen terpisah secara salah seperti `AUDIT_002` / `AUDIT_036`), atau mengklaim secara salah bahwa pasangan yang ditanya berinteraksi.
   - **Boundary Rule D — `json_consistency` Scope:**
     - Cek kesesuaian: (1) polaritas `has_interaction`, (2) daftar pasangan obat, (3) tingkat `severity`. Jangan memberi `0` hanya karena narasi tidak mengulang semua teks `interaction_categories` atau karena mengandung kalimat kehati-hatian generik.

#### Langkah 2: Perbaiki `export_human_audit_csv()` di `evaluation-ddi-rag`
Edit [`human_audit.py`](file:///home/dhanar/Projects/evaluation-ddi-rag/src/evaluation_ddi_rag/evaluators/human_audit.py):
1. **Tambahkan parameter opsional `--judge-checkpoint` pada `export-human-audit`** agar sampling bisa melakukan **Outcome-Aware Stratified Sampling** (sambil tetap **100% menyembunyikan** label Judge & nama sistem di `human_audit.csv`, hanya disimpan di `human_audit.key.json`):
   - Naikkan sampel dari `50` ke **`60`–`80` baris** dengan kuota seimbang, misalnya untuk $N = 60$:
     - `20` baris Judge `hallucination = 1` (lintas `kg_ddi`, `hybrid_k2_5_3`, `hybrid_k2_8_6`)
     - `10` baris Judge `json_consistency = 0` (atau seluruh kasus `c=0` jika `< 10`)
     - `30` baris Judge `hallucination = 0, json_consistency = 1` (campuran `CLEAN` & Layer 2 errors)
   - Dengan prevalensi `hallucination=1` sekitar `33%` (bukan `14%`), **Prevalence Index turun drastis dari `0.82` ke ~`0.33`** sehingga Cohen's $\kappa$ menjadi stabil dan valid secara statistik, dan `json_consistency` benar-benar teruji pada kedua kelas (`0` dan `1`)!
2. **Sertakan `interaction_categories`** pada kolom `interactions_predicted` (atau tambahkan kolom `interactions_json` yang ditampilkan di UI Streamlit `ddi-rag-human-audit`), agar Human dan Judge melihat **100% informasi yang sama** (*zero information asymmetry*).

#### Langkah 3: Upgrade `compute_human_audit_agreement()` di `evaluation-ddi-rag`
Tambahkan output metrik lengkap di JSON `score-human-audit` agar langsung siap masuk ke tabel tesis/paper:
- `confusion_matrix`: `{"tp": ..., "tn": ..., "fp": ..., "fn": ...}` untuk kedua dimensi (`hallucination` dan `consistency`).
- `cohen_kappa`: kembalikan `null` (bukan `1.0`) jika `1 - pe == 0` disertai `kappa_undefined_reason: "zero_variance"`.
- `pabak` ($2P_o - 1$) dan `gwet_ac1` (wajib sebagai pendamping Cohen's $\kappa$ pada data klinis tidak seimbang — rujukan standar: Feinstein & Cicchetti 1990; Byrt et al. 1993; Gwet 2008).
- `prevalence_index`, `bias_index`, dan `mcnemar_exact_p_value`.
- `disagreement_audit_ids`: daftar `audit_id` yang berbeda agar mudah di-review saat adjudikasi *post-audit*.

#### Langkah 4: Jalankan Ulang **Hanya Stage B (`run_judge.sh`)** ke Run Folder Baru
- **JANGAN timpa** `outputs/run_20261201/judge_eval.jsonl` yang lama (arsipkan sebagai `judge_v1` untuk *audit trail*).
- Jalankan Judge v2 (karena `compute_judge_prompt_hash()` otomatis mendeteksi perubahan prompt, sistem sudah punya mekanisme `stale_policy=rejudge`!):
  - Output baru mis. `outputs/run_20261201_judgev2/judge_eval.jsonl` (dengan reuse 100% file `qa_*.jsonl` dari `run_20261201`).
  - Render ulang `comparative_report.md` (Layer 1 & 2 dijamin identik byte-for-byte; hanya tabel `1b` Groundedness Audit yang terkalibrasi bersih!).
  - Export `human_audit.csv` baru (`N=60`–`80`), lalu sinkronkan ke repo `ddi-rag-human-audit` dengan `make sync-audit-data`.

#### Langkah 5: Lakukan Blinded Human Audit v2 dengan **Minimal 2 Annotator**
1. **Update [`rubric.py`](file:///home/dhanar/Projects/ddi-rag-human-audit/src/ddi_human_audit/rubric.py)** di web app Streamlit ini agar 100% sinkron dengan `JUDGE_SYSTEM_PROMPT` v2 (termasuk 4 contoh batas keputusan).
2. **Calibration Mini-Session (5 contoh di luar sampel audit):** Ajak **minimal 1 annotator independen** (sangat ideal: sejawat berlatar farmasi/klinis, atau rekan peneliti AI/kesehatan yang tidak tahu mana output KG vs Hybrid). Uji 5 contoh dari pilot v1 (`AUDIT_002`, `AUDIT_004`, `AUDIT_023`, `AUDIT_025`, `AUDIT_035`) bersama-sama agar pemahaman rubrik identik sebelum mulai menilai.
3. **Independent Blind Annotation:** Anda + Annotator 2 masing-masing menilai 60–80 sampel secara terpisah lewat Streamlit app (`ddi-rag-human-audit`).
4. **Hitung 2 Lapis Reliabilitas:**
   - **Human 1 vs Human 2 (Inter-Annotator Agreement):** Cohen's $\kappa$, PABAK, Gwet's AC1.
   - **Adjudicated Human Consensus vs LLM Judge:** Diskusikan kasus di mana Human 1 $\ne$ Human 2 untuk membentuk *gold consensus*, lalu hitung Cohen's $\kappa$, PABAK, Gwet's AC1 terhadap LLM Judge (target $\kappa \ge 0.80$).

---

### JALUR B — Fast-Track (Hanya Jika Deadline Sangat Mepet & Tidak Bisa Re-run Judge API)

Jika Anda **tidak memiliki waktu/biaya** untuk menjalankan ulang `judge_eval.jsonl` (`~7.500 detik` / ~2 jam runtime & ~2.75M token API):

1. **Tetap upgrade `score-human-audit`** agar menampilkan `confusion_matrix`, `PABAK = 0.8000`, `Gwet's AC1 = 0.8804`, `Prevalence Index = 0.8200`, `Bias Index = 0.1000`, dan `McNemar p = 0.0625`.
2. **Jangan klaim `consistency_cohen_kappa = 1.0`!** Laporkan secara transparan sebagai *"100% observed agreement (50/50 consistent); Cohen's $\kappa$ undefined due to zero variance in the stratified sample"*, atau tambahkan **targeted blinded audit mini** (+20–30 baris yang mencampur kasus `json_consistency = 0` dan `extrinsic_hallucination = 1` dengan kasus bersih secara acak) untuk menguji sensitivitas Judge secara nyata.
3. **Ajak minimal 1 annotator independen** untuk menilai file `human_audit.csv` yang sama (tanpa melihat hasil Anda) agar ada angka **Human-vs-Human IAA**.
4. **Framing Ilmiah yang Kuat di Bagian Metodologi/Limitasi Tesis:**
   - Tunjukkan bahwa `hallucination` agreement mencapai **`90.0%`**, **`PABAK = 0.80`**, dan **`Gwet's AC1 = 0.88`**, sementara Cohen's $\kappa = 0.4076$ tertekan oleh *Feinstein–Cicchetti prevalence paradox* (`PI = 0.82`) dan sifat Judge yang **lebih konservatif/ketat satu arah** (`FP = 5, FN = 0`; *100% recall* terhadap halusinasi yang diidentifikasi manusia).
   - Tegaskan bahwa skor *Extrinsic Hallucination* Judge pada Tabel 1b merupakan **batas atas konservatif (*conservative upper bound*)** — terutama karena `30.6%` flag Judge berasal dari frasa kehati-hatian generik (*"caution is advised"*).
   - Tekankan kembali bahwa **seluruh hipotesis utama penelitian telah dibuktikan pada Layer 1 & Layer 2 deterministik** ($p < 0.0001$), di mana LLM Judge hanya berperan sebagai validasi sekunder atas narasi bebas.

---

## 6. Checklist Engineering Hygiene Tambahan (Bonus Review)

1. **Sinkronisasi Repo & Submodule:**
   - Saat ini hasil CSV audit (`human_audit/20261203T181533Z_run_20261201_dhanar_j_kusuma.csv`) dan JSON agreement (`reports/run_20261201/human_audit_agreement_dhanar_j_kusuma.json`) berada sebagai file *untracked* di `/home/dhanar/Projects/evaluation-ddi-rag/`, sedangkan submodule `./evaluation` di repo `ddi-rag-human-audit` belum tentu ikut ter-update. Pastikan alur penyimpanan artefak audit konsisten (mis. simpan arsip audit terverifikasi di `evaluation-ddi-rag/human_audit/` atau `ddi-rag-assets` dan commit dengan `.gitignore` yang jelas terhadap file pribadi jika diperlukan).
2. **Jangan Lupa Pertanyaan Penguji di Luar Human Audit (`comparative_report.md`):**
   - Pada Tabel 1 [`comparative_report.md`](file:///home/dhanar/Projects/evaluation-ddi-rag/reports/run_20261201/comparative_report.md#L11), **`kg_ddi` memiliki P95 Latency `56.056,8 ms` (~56 detik)** dibandingkan `hybrid_k2_5_3` (`6.524,8 ms` / ~6.5 detik) — hampir **9x lebih lambat**. Siapkan penjelasan arsitektural (mis. bottleneck pada ekstraksi entitas `LangExtract` / LLM calls di tahap retrieval vs efisiensi token prompt `944` token vs `1.438`/`2.189` token) serta framing *clinical safety-vs-latency trade-off* di pembahasan tesis Anda!

---

## 7. Ringkasan Prioritas Eksekusi (Action Checklist)

- [ ] **P0 (Keputusan Jalur):** Pilih **Jalur A** (sangat direkomendasikan) atau **Jalur B**.
- [ ] **P1 (Rubrik & Prompt v2):** Putuskan secara final 3 *boundary rules* (generic advice = `0`, explicit false denial = `1`, unqueried context-grounded pair = `0` di Layer 3) dan ubah `JudgeOutput` menjadi **`rationale`-first**.
- [ ] **P1 (Scorer Upgrade):** Update `compute_human_audit_agreement()` agar mengeluarkan Confusion Matrix, `PABAK`, `Gwet's AC1`, `PI`, `BI`, `McNemar p`, dan `null` saat `zero_variance`.
- [ ] **P1 (Sampling & Parity):** Update `export_human_audit_csv()` agar mendukung stratifikasi berbasis output Judge (`N=60–80`, mencakup kasus `halluc=1` & `consist=0`) dan menyertakan `interaction_categories` agar setara dengan konteks Judge.
- [ ] **P2 (Re-run Judge Only):** Jalankan ulang Stage B (`run_judge.sh`) ke folder baru (`run_20261201_judgev2`) tanpa menyentuh `qa_*.jsonl`.
- [ ] **P2 (Multi-Annotator Audit v2):** Update [`rubric.py`](file:///home/dhanar/Projects/ddi-rag-human-audit/src/ddi_human_audit/rubric.py), lakukan sesi kalibrasi 5 contoh, lalu lakukan *blinded audit* oleh **minimal 2 annotator** (Anda + 1 reviewer independen).
- [ ] **P3 (Final Sign-Off):** Verifikasi `Human-vs-Human` IAA dan `Consensus-vs-Judge` ($\kappa \ge 0.80$, `PABAK`, `Gwet's AC1`), lalu masukkan tabel lengkap ke laporan akhir/tesis.
