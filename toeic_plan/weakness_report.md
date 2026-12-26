# BÁO CÁO KIỂM TRA DỮ LIỆU & PHÂN TÍCH ĐIỂM YẾU TOEIC (BƯỚC 1 & BƯỚC 2)

> **Trạng thái quy trình:** Hoàn tất **Bước 1** (`normalized_errors.csv`) và **Bước 2** (`weakness_report.md`). **Đang dừng lại chờ bạn duyệt** trước khi sang Bước 3 (`study_plan.md`).

---

## 0. Hồ sơ học tập & Nguồn dữ liệu

| Mục thông tin | Giá trị ghi nhận | Ghi chú |
|---|---|---|
| **Nguồn dữ liệu** | STUDY4 — tài khoản `manhquangvo2` (`https://study4.com/tests/analytics/`) | 24 lượt làm bài trên 11 đề thi TOEIC LR (không chỉnh sửa/xóa dữ liệu gốc) |
| **Kỹ năng** | **Listening & Reading** | 100% bài làm thuộc TOEIC LR (Part 1–7) |
| **Điểm hiện tại** | **chưa rõ** | Chưa có bài Full Test bấm giờ chuẩn trong năm 2026. Bài Full Test duy nhất (`Lượt 23`, 25/08/2024) chỉ làm 9 phút 27 giây, trả lời 11/200 câu, đạt 35/990 → không phản ánh năng lực hiện tại |
| **Điểm mục tiêu** | **700 / 990** | Cần mức chính xác thực chiến khoảng ~72–76% toàn đề **dưới áp lực thời gian chuẩn 120 phút** |
| **Ngày thi dự kiến** | **6 tháng nữa** (~23/06/2027, khoảng 26 tuần từ 23/12/2026) | Đủ dài để cải thiện cả nền tảng (từ vựng/ngữ pháp/nghe) lẫn tốc độ làm bài |
| **Thời gian học/ngày** | **30 phút/ngày** (~3,5 giờ/tuần; ~91 giờ trong 6 tháng) | Đòi hỏi ưu tiên cực kỳ sắc nét vào nhóm lỗi có hiệu suất tăng điểm cao nhất |
| **File chuẩn hóa Bước 1** | `toeic_plan/normalized_errors.csv` | 145 dòng lỗi sai đã kiểm định độc lập 100% |

---

## 1. BƯỚC 1: KIỂM TRA & CHUẨN HÓA DỮ LIỆU

### 1.1. Tổng quan khối lượng, khoảng thời gian & định dạng
- **Nguồn & định dạng:** Dữ liệu kết quả trực tuyến STUDY4 (trang tổng hợp `results/<id>/` + trang đáp án chi tiết `results/<id>/details/` gồm bảng `Phân tích chi tiết`, đề bài, 3–4 phương án, đáp án chọn, đáp án đúng, transcript/đoạn văn và giải thích).
- **Khoảng thời gian:** **25/08/2024 → 23/12/2026** (850 ngày), tách rất rõ thành **2 giai đoạn khác hẳn nhau**:
  1. **Giai đoạn luyện tập chính (2026 — Lượt 1–18, từ 29/08/2026 → 23/12/2026):** 18 lượt làm bài trên 11 đề, tập trung luyện từng Part, tổng thời gian **13,13 giờ (788 phút)**. **Đây là dữ liệu phản ánh năng lực hiện tại.**
  2. **Giai đoạn làm thử cũ (2024–2025 — Lượt 19–24, từ 25/08/2024 → 04/08/2025):** 6 lượt đều trên cùng 1 đề *Sample TOEIC Test 8*, bỏ qua tới **409/447 câu (91,5%)**, tổng 86,2 phút.

| Phạm vi dữ liệu | Số lượt | Khoảng thời gian | Tổng ô câu hỏi | Đã trả lời | Đúng | Sai | Bỏ qua | Tỉ lệ hoàn thành | Độ chính xác (trên câu đã làm) | Tỉ lệ sai (trên câu đã làm) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Toàn bộ 24 lượt (gốc)** | 24 | 25/08/2024 – 23/12/2026 | 1.119 | 468 | 323 | 145 | 651 | 41,82% | 69,02% | 30,98% |
| **Toàn bộ 24 lượt (đã lọc trùng — lấy lần gần nhất)** | 24 | 25/08/2024 – 23/12/2026 | 803 câu duy nhất | 454 câu duy nhất | 318 | 136 *(138 câu từng sai)* | — | — | 70,04% | 29,96% |
| **Gần đây 2026 (Lượt 1–18 — trọng tâm phân tích)** | **18** | **29/08/2026 – 23/12/2026** | **672** | **430** *(0 trùng)* | **309** | **121** *(0 trùng)* | **242** | **63,99%** | **71,86%** | **28,14%** |
| **Giai đoạn cũ 2024–2025 (Lượt 19–24)** | 6 | 25/08/2024 – 04/08/2025 | 447 | 38 *(26 duy nhất)* | 14 | 24 *(17 từng sai)* | 409 | 8,50% | 36,84% | 63,16% |

### 1.2. Kết quả lọc trùng, thiếu dữ liệu & kiểm định đáp án

1. **Câu trùng lặp (14 câu đã làm trùng; 7 câu sai lặp lại):**
   - **Trong năm 2026 (Lượt 1–18): 0 câu trả lời trùng, 0 câu sai trùng.** *(Lượt 10 và Lượt 9 cùng làm Part 3 của Collection 1 Test 5 ngày 23/11/2026 nhưng làm hai đoạn tách rời `Q32–Q37` và `Q38–Q70`, không trùng câu nào.)*
   - **Toàn bộ 14 câu trùng đều thuộc `Sample TOEIC Test 8` (12 câu lặp trong giai đoạn 2024–2025 và 2 câu `Q101`, `Q102` lặp giữa 2024 và 2026)**, cụ thể **7 câu sai 2 lần (đều thuộc 2024–2025)**:
     - Sai lặp lại **cùng 1 đáp án sai (3 câu):** `Q8` Part 2 (`C→C`, đúng `B`, Lượt 24→23), `Q147` Part 7 (`A→A`, đúng `D`, Lượt 22→21), `Q148` Part 7 (`D→D`, đúng `B`, Lượt 22→21).
     - Sai lặp lại **khác đáp án sai (4 câu):** `Q1` Part 1 (`C→D`, đúng `A`), `Q4` Part 1 (`A→C`, đúng `B`), `Q9` Part 2 (`B→C`, đúng `A`), `Q149` Part 7 (`B→A`, đúng `C`).
     - Các câu trùng còn lại (7 câu): 2 câu cải thiện (`Q3`, `Q5` Part 1), 1 câu thụt lùi (`Q7` Part 2), 4 câu đúng cả 2 lần (`Q2`, `Q6` Part 1; `Q101`, `Q102` Part 5 giữa 2024 và 2026).
2. **Câu thiếu đáp án:** **0 / 1.119 câu.** Tất cả 468 câu đã làm và 651 câu bỏ qua đều có đầy đủ `correct_answer` và `study4_categories`.
3. **Câu OCR lỗi / thiếu dữ liệu hình ảnh:**
   - **2 câu thiếu dữ liệu biểu đồ quan trọng (Part 4):** `A11_Q98` (Lượt 11) và `A14_Q99` (Lượt 14) đều thuộc dạng *"Look at the graphic"*. Bản trích xuất văn bản không có ảnh biểu đồ/bản đồ nên **không đủ căn cứ tự kiểm chứng đáp án và không suy đoán nguyên nhân** → gắn nhãn `nguyen_nhan_sai = "chưa rõ"`.
   - **6 câu Part 1 (Lượt 23 & 24 — năm 2024):** Có đủ transcript và lời giải tiếng Việt nhưng không có ảnh gốc nên **không tự kết luận nguyên nhân chọn sai** → gắn `nguyen_nhan_sai = "chưa rõ"`.
   - **Lỗi chính tả nhỏ từ nguồn (không ảnh hưởng đáp án):** `A18_Q113` (lời giải tiếng Việt gõ nhầm `"Đáp án là C reliable"`, trong khi `correct_answer = "B"` mới khớp đúng phương án `B. reliable`); `A20_Q155` (`dissappointed`), `A20_Q157` (`occuring`), `A23_Q4`/`A24_Q4` (thừa cụm chữ ở bản dịch phương án D), `A13_Q186`/`A15_Q187`/`A15_Q190` (phần cuối đoạn vượt ngưỡng 3.000 ký tự nhưng không mất dữ kiện trả lời).
   - **Nhãn STUDY4 chưa sát (1 câu):** `A17_Q28` (*"Didn't we already check in online for this flight?"*) được STUDY4 gắn `[Part 2] Câu hỏi đuôi`, đã chuẩn hóa lại trong CSV thành `Câu hỏi YES/NO` (câu hỏi phủ định).
4. **Kiểm tra lại đáp án đúng (145/145 câu sai):**
   - **0 câu nghi sai đáp án gốc** (`dap_an_nghi_sai = 0`). Toàn bộ **137/137 câu đủ dữ liệu văn bản/transcript** đều đã được giải độc lập và khớp 100% với `correct_answer` của STUDY4; **8 câu thiếu ảnh** (`6` Part 1 + `2` graphic Part 4) không có mâu thuẫn nội bộ với transcript/giải thích nhưng chưa thể kiểm chứng trực quan bằng hình ảnh.
5. **Bản chuẩn hóa đã lưu:** `toeic_plan/normalized_errors.csv` (145 dòng lỗi sai, đủ 8 trường chuẩn `id, ngay, part, dang_cau, de_bai, toi_chon, dap_an_dung, nguyen_nhan_sai` kèm các cột tách bạch `du_lieu_quan_sat`, `suy_luan_giao_vien`, `study4_tags`, `giai_doan`, `la_cau_trung_sai`, `nghi_sai_dap_an`, `ocr_hoac_thieu_du_lieu`).

---

## 2. BƯỚC 2: PHÂN TÍCH ĐIỂM YẾU

### 2.1. Bức tranh tổng thể theo Part (Biết chính xác mẫu số đã làm)

> **Nguyên tắc đọc số liệu:** Vì 6 lượt năm 2024–2025 chỉ là làm thử sơ khai (bỏ qua 91,5% câu hỏi), bảng dưới trình bày **song song cả Toàn bộ 24 lượt và Gần đây 2026 (Lượt 1–18)**. Thứ tự ưu tiên cải thiện dựa chủ yếu vào **năng lực hiện tại năm 2026** kết hợp đối chiếu **tốc độ làm bài**.

| Part | 2026: Đã làm | 2026: Bỏ qua | 2026: Đúng | 2026: Sai | **2026: Tỉ lệ sai** | **2026: Tỉ trọng lỗi** | Toàn bộ 24 lượt: Sai / Đã làm (Tỉ lệ sai) | Mẫu 2026 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| **Part 5** | 150 | 0 | 98 | **52** | **34,67%** | **42,98%** | 52 / 152 (34,21%) | Đủ mẫu |
| **Part 7** | 43 | 173 | 29 | **14** | **32,56%** | **11,57%** | 26 / 60 (43,33%) | Đủ mẫu *(nhưng ít & bị lệch sang đa đoạn)* |
| **Part 4** | 60 | 0 | 42 | **18** | **30,00%** | **14,88%** | 18 / 60 (30,00%) | Đủ mẫu |
| **Part 2** | 75 | 0 | 54 | **21** | **28,00%** | **17,36%** | 27 / 82 (32,93%) | Đủ mẫu |
| **Part 6** | 48 | 0 | 37 | **11** | **22,92%** | **9,09%** | 11 / 48 (22,92%) | Đủ mẫu |
| **Part 3** | 48 | 69 | 43 | **5** | **10,42%** | **4,13%** | 5 / 48 (10,42%) | Đủ mẫu *(cảnh báo: làm chậm gấp ~4,7×)* |
| **Part 1** | 6 | 0 | 6 | **0** | **0,00%** | **0,00%** | 6 / 18 (33,33%) | **chưa đủ mẫu (<10)** |
| **Listening (1–4)** | **189** | **69** | **145** | **44** | **23,28%** | **36,36%** | **56 / 208 (26,92%)** | Đủ mẫu |
| **Reading (5–7)** | **241** | **173** | **164** | **77** | **31,95%** | **63,64%** | **89 / 260 (34,23%)** | Đủ mẫu |
| **TỔNG CỘNG** | **430** | **242** | **309** | **121** | **28,14%** | **100,00%** | **145 / 468 (30,98%)** | Đủ mẫu |

**Nhận xét dựa trên dữ liệu:**
- **Reading (tỉ lệ sai 31,95%, chiếm 63,64% tổng lỗi năm 2026)** đang yếu hơn rõ rệt so với **Listening (tỉ lệ sai 23,28%, chiếm 36,36% tổng lỗi)**.
- Riêng **Part 5** chiếm gần **43% toàn bộ số câu sai năm 2026** (52/121 lỗi) và có tỉ lệ sai cao nhất (34,67%).
- **Part 4 (30,00%)** và **Part 2 (28,00%)** là hai điểm nghẽn chính của Listening, chiếm **88,6% tổng lỗi Listening năm 2026** (39/44 lỗi).

---

### 2.2. Cảnh báo dữ liệu cực kỳ quan trọng: Tốc độ làm bài & Nguy cơ "ảo giác độ chính xác"

> **Dữ liệu đo được (không phải suy đoán):** So sánh `thời gian hoàn thành / số câu đã làm` ở các lượt luyện đơn Part năm 2026 với nhịp độ thi TOEIC thật cho thấy **mọi Part đều đang được làm chậm gấp 2 đến 6 lần thời gian thi chuẩn**:

| Part | Tốc độ trung bình 2026 (lượt đơn Part) | Nhịp chuẩn thi TOEIC thật | Chênh lệch | Bằng chứng cụ thể từ dữ liệu |
|---|---:|---:|---|---|
| **Part 2** | **106,2 giây/câu** | ~22 giây/câu | **~4,8× chậm hơn** | Lượt 17 (`75,4 s/câu` → 68% đúng), Lượt 12 *(gộp P1+P2: `63,8 s/câu`; riêng P2 đúng 56%)*, Lượt 8 (`136,9 s/câu` → 92% đúng) |
| **Part 3** | **122,1 giây/câu** | ~26 giây/câu | **~4,7× chậm hơn** | Lượt 9: 33 câu mất 62 phút 45 giây (~6 phút/hội thoại 3 câu); đạt 87,9% đúng |
| **Part 4** | **92,1 giây/câu** | ~30 giây/câu | **~3,1× chậm hơn** | Lượt 14 (`42p59s` / 30 câu) và Lượt 11 (`49p07s` / 30 câu) nhưng vẫn kẹt ở **70,0%** |
| **Part 5** | **58,5 giây/câu** | ~20–25 giây/câu | **~2,5× chậm hơn** | Dao động từ `38,3 s/câu` (Lượt 6) đến `95,4 s/câu` (Lượt 1: 47p43s / 30 câu) |
| **Part 6** | **171,4 giây/câu** | ~30–35 giây/câu | **~5,3× chậm hơn** | Lượt 5 (`37p42s` / 16 câu) và Lượt 2 (`53p44s` / 16 câu) |
| **Part 7** | **301,5 giây/câu** | ~55–60 giây/câu | **~5,2× chậm hơn** | Lượt 15 (`220,6 s/câu`), Lượt 4 (`346,6 s/câu`), Lượt 13 (`422,7 s/câu`) |

- **Bằng chứng về áp lực thời gian (`Lượt 16`, 01/09/2026 — lượt duy nhất làm liền Part 5+6+7):** Tổng thời gian **1:12:23** (gần sát trần 75 phút Reading), bạn làm xong 30 câu Part 5 + 16 câu Part 6 + **chỉ 4 câu đầu Part 7 (`Q147–Q150`)**, bỏ trống toàn bộ **50 câu cuối `Q151–Q200`**; độ chính xác tụt mạnh xuống **54,0%** (Part 5: 50,0%, Part 6: 68,8%, Part 7: 25,0%).
- **Bằng chứng phân tách bỏ qua vs hết giờ:** Ngoại trừ `Lượt 16` (bỏ trọn 50 câu cuối sau 72 phút — dấu hiệu **hết giờ** rõ rệt), các lượt bỏ qua khác năm 2026 đều là **luyện chọn lọc một đoạn** (ví dụ Lượt 15 chỉ làm `Q181–Q200`, Lượt 13 chỉ làm `Q181–Q190`, Lượt 4 chỉ làm `Q172–Q180`, Lượt 7 chỉ làm `Q62–Q70`, Lượt 10+9 tách 1 bài Part 3 thành 2 phiên `Q32–Q37` và `Q38–Q70`).
- **Suy luận của giáo viên:** Ở Listening, thời gian gấp 3–5 lần thời lượng audio thật nhiều khả năng do bạn **dừng/tua lại audio hoặc đọc kỹ đề trước khi nghe** khi luyện trên STUDY4. Do đó, độ chính xác **89,6% ở Part 3** và **92% ở Lượt 8 Part 2** có rủi ro cao là bị "nới lỏng" so với điều kiện thi thật (chỉ nghe 1 lần liên tục). Ngược lại, **Part 4 vẫn sai 30% dù có tới 3× thời gian audio** → đây là lỗ hổng thực sự rất đáng báo động.

---

### 2.3. Phân loại chi tiết `Part → Dạng câu`

#### A. Bảng theo nhãn phân loại STUDY4 (Biết chính xác mẫu số đã làm → Tính được Tỉ lệ sai %)

> **Lưu ý thống kê:** Trên STUDY4, mỗi câu có thể mang **nhiều nhãn cùng lúc** (trung bình 2,05 nhãn/câu — ví dụ 1 câu Part 5 vừa mang `[Part 5] Câu hỏi từ loại` vừa mang `[Grammar] Tính từ`). Do đó, **tỉ lệ sai của từng dòng là chính xác tuyệt đối**, nhưng **không cộng dồn cột `Sai` giữa các dòng**.

**1. Nhóm ĐỦ MẪU (`≥ 10 câu đã làm` trong năm 2026) — Xếp theo Tỉ lệ sai giảm dần trong từng Part:**

| Part | Dạng câu / Nhãn STUDY4 (2026) | Đã làm | Đúng | Sai | **Tỉ lệ sai** | Tỉ trọng trên 121 lỗi 2026 | Đánh giá |
|---|---|---:|---:|---:|---:|---:|---|
| **Part 5** | `[Grammar] Tính từ` *(P5+P6: 12/22 = 54,5%)* | 20 | 8 | **12** | **60,00%** | 9,92% | Rất yếu |
| **Part 5** | `[Grammar] Đại từ` *(P5+P6: 5/12 = 41,7%)* | 10 | 5 | **5** | **50,00%** | 4,13% | Rất yếu |
| **Part 5** | `[Part 5] Câu hỏi từ vựng` | 58 | 30 | **28** | **48,28%** | **23,14%** | **Điểm nghẽn số 1 toàn bài** |
| **Part 5** | `[Grammar] Trạng từ` *(P5+P6: 10/27 = 37,0%)* | 26 | 17 | **9** | **34,62%** | 7,44% | Yếu |
| **Part 5** | `[Grammar] Danh từ` *(P5+P6: 10/31 = 32,3%)* | 30 | 20 | **10** | **33,33%** | 8,26% | Yếu |
| **Part 5** | `[Part 5] Câu hỏi từ loại` | 49 | 35 | **14** | **28,57%** | 11,57% | Cần củng cố |
| **Part 5** | `[Part 5] Câu hỏi ngữ pháp` | 43 | 33 | **10** | **23,26%** | 8,26% | Trung bình |
| **Part 5** | `[Grammar] Liên từ` | 19 | 16 | **3** | **15,79%** | 2,48% | Tương đối tốt |
| **Part 5+6** | `[Grammar] Giới từ` *(gộp P5: 4/8 + P6: 2/4)* | 12 | 6 | **6** | **50,00%** | 4,96% | Rất yếu *(gộp 2 Part mới đủ mẫu)* |
| **Part 5+6** | `[Grammar] Thì` *(gộp P5 + P6)* | 16 | 16 | **0** | **0,00%** | 0,00% | **Điểm mạnh rõ rệt** |
| **Part 6** | `Câu hỏi điền câu vào đoạn văn` | 12 | 7 | **5** | **41,67%** | 4,13% | **Điểm yếu chính của Part 6** |
| **Part 6** | `Hình thức: Memo (Thông báo nội bộ)` | 24 | 18 | **6** | **25,00%** | 4,96% | Cần lưu ý |
| **Part 6** | `Câu hỏi ngữ pháp` | 16 | 13 | **3** | **18,75%** | 2,48% | Ổn |
| **Part 6** | `Câu hỏi từ vựng` | 17 | 14 | **3** | **17,65%** | 2,48% | Ổn |
| **Part 6** | `Hình thức: Article/Review` | 12 | 10 | **2** | **16,67%** | 1,65% | Ổn |
| **Part 7** | `Câu hỏi suy luận (Inference)` *(All-24: 17/29 = 58,6%)* | 20 | 11 | **9** | **45,00%** | 7,44% | **Rất yếu** |
| **Part 7** | `Dạng bài: Form (Đơn từ, biểu mẫu)` | 15 | 9 | **6** | **40,00%** | 4,96% | Yếu |
| **Part 7** | `Dạng bài: Article/Review` | 10 | 6 | **4** | **40,00%** | 3,31% | Yếu |
| **Part 7** | `Cấu trúc: Nhiều đoạn (Double/Triple)` | 35 | 24 | **11** | **31,43%** | 9,09% | Yếu + làm quá chậm |
| **Part 7** | `Instructions` / `Text message chain` | 10 / 10 | 7 / 7 | **3 / 3** | **30,00%** | 2,48% / 2,48% | Trung bình-yếu |
| **Part 7** | `Dạng bài: Email/Letter` | 25 | 18 | **7** | **28,00%** | 5,79% | Trung bình-yếu |
| **Part 7** | `Dạng bài: Advertisement` | 13 | 10 | **3** | **23,08%** | 2,48% | Khá |
| **Part 7** | `Câu hỏi tìm thông tin (Detail)` | 16 | 13 | **3** | **18,75%** | 2,48% | Khá |
| **Part 4** | `Dạng bài: Telephone message (Tin nhắn thoại)` | 21 | 11 | **10** | **47,62%** | **8,26%** | **Điểm nghẽn lớn nhất Part 4** |
| **Part 4** | `Câu hỏi về chi tiết` | 18 | 12 | **6** | **33,33%** | 4,96% | Yếu |
| **Part 4** | `Câu hỏi về danh tính, địa điểm` | 13 | 9 | **4** | **30,77%** | 3,31% | Yếu |
| **Part 4** | `Dạng bài: Excerpt from a meeting` | 21 | 17 | **4** | **19,05%** | 3,31% | Khá |
| **Part 4** | `Câu hỏi yêu cầu, gợi ý` | 13 | 12 | **1** | **7,69%** | 0,83% | Tốt |
| **Part 2** | `Câu hỏi HOW` | 10 | 7 | **3** | **30,00%** | 2,48% | Trung bình-yếu |
| **Part 2** | `Câu hỏi đuôi (Tag)` *(lưu ý: gồm 1 câu phủ định)* | 10 | 7 | **3** | **30,00%** | 2,48% | Trung bình-yếu |
| **Part 3** | `Câu hỏi về chủ đề, mục đích` | 10 | 9 | **1** | **10,00%** | 0,83% | Tốt *(cần kiểm chứng bấm giờ)* |
| **Part 3** | `Chủ đề: Shopping, Service` | 24 | 22 | **2** | **8,33%** | 1,65% | Tốt *(cần kiểm chứng bấm giờ)* |
| **Part 3** | `Câu hỏi về chi tiết cuộc hội thoại` | 10 | 10 | **0** | **0,00%** | 0,00% | Tốt *(cần kiểm chứng bấm giờ)* |

*(Ghi chú dữ liệu toàn bộ 24 lượt: Part 1 `Tranh tả người` có 12 câu đã làm [5 sai = 41,7%] nhưng 100% lỗi xảy ra vào tháng 08/2024; Part 7 `Một đoạn` có 25 câu đã làm [15 sai = 60,0%] nhưng 12/15 lỗi thuộc năm 2025.)*

**2. Nhóm `CHƯA ĐỦ MẪU` (`< 10 câu đã làm` năm 2026) — Đề xuất bài chẩn đoán:**

| Part | Dạng câu `< 10 câu` (năm 2026) | Đã làm | Sai | Nhãn | Đề xuất bài chẩn đoán ngắn |
|---|---|---:|---:|---|---|
| **Part 1** | Toàn bộ Part 1 (Tranh tả người / tả vật) | 6 | 0 | **chưa đủ mẫu** | Làm 2 bộ Part 1 bấm giờ chuẩn (12 câu, nghe 1 lần liên tục) |
| **Part 2** | **Câu trần thuật (Statements)** *(5/9 sai!)* | 9 | 5 | **chưa đủ mẫu** | Mini-test 15 câu riêng dạng Statements & Indirect Answers (nghe 1 lần) |
| **Part 2** | YES/NO (2/9), WHEN (2/8), WHERE (2/5), Yêu cầu/đề nghị (1/8), Lựa chọn (1/5), WHY (1/4), WHAT (1/3) | 3–9 | 1–2 | **chưa đủ mẫu** | Làm 2 bài Full Part 2 bấm giờ không tua lại (50 câu) để đo chuẩn từng loại câu hỏi |
| **Part 3** | Yêu cầu/gợi ý (1/7), Địa điểm (1/3), Hàm ý (1/2), Danh tính (1/1), Bảng biểu (0/6) | 1–7 | 0–1 | **chưa đủ mẫu** | Làm 1 Full Part 3 (39 câu) đúng tốc độ audio thật (không dừng/tua lại) |
| **Part 4** | **Hàm ý câu nói (3/4)**, Chủ đề/mục đích (2/5), **Kết hợp bảng biểu (2/4)**, News report (2/3), Talk (1/6), Ad (1/3) | 3–6 | 1–3 | **chưa đủ mẫu** | Làm 1 bộ chẩn đoán 20 câu tập trung Implied Meaning + Graphic + News/Announcement (nghe 1 lần) |
| **Part 5** | **Cấu trúc so sánh (4/5)**, Giới từ riêng P5 (4/8), Mệnh đề quan hệ (2/5), Danh động từ (2/3), Phân từ (2/2), To-V (1/4) | 2–8 | 1–4 | **chưa đủ mẫu** | Mini-test ngữ pháp 25 câu bấm giờ 10 phút (mỗi điểm 5 câu: So sánh, Giới từ, MĐQH, Phân từ/V-ing/to-V) |
| **Part 6** | Giới từ P6 (2/4), Thể bị động (1/4), Trạng từ (1/1), Email/Notice | 1–8 | 1–2 | **chưa đủ mẫu** | Gộp vào chẩn đoán Part 6 bấm giờ chuẩn (2 bộ = 32 câu trong 16 phút) |
| **Part 7** | **Cấu trúc 1 đoạn (3/8)**, Chủ đề/mục đích (2/6), Notice (2/5), Câu hỏi NOT/TRUE & Từ đồng nghĩa (chưa gặp đủ trong 2026) | 0–8 | 0–3 | **chưa đủ mẫu** | Làm 1 bộ Part 7 Single Passages (29 câu `Q147–Q175`) bấm giờ 28 phút để kiểm tra cả tốc độ lẫn câu NOT/Synonym |

#### B. Bảng phân loại đơn nhãn chuẩn hóa từ kiểm định từng câu sai (121 lỗi năm 2026)

> **Lưu ý quy tắc mẫu số:** Bảng dưới phân loại **đơn nhãn 1-1** (mỗi câu sai chỉ vào đúng 1 dạng cốt lõi để thấy **tỉ trọng lỗi không bị đếm trùng**). Vì chỉ phân loại lại đơn nhãn trên tập câu sai (không có mẫu số đơn nhãn riêng trên câu đúng), cột **Tỉ lệ sai** ghi **`chưa rõ`** (xem tỉ lệ sai có mẫu số ở Bảng A bên trên).

| Part | Dạng câu chuẩn hóa (đơn nhãn) | Số lỗi 2026 | Tỉ trọng / 121 lỗi | Tỉ lệ sai | Toàn bộ 24 lượt (145 lỗi) |
|---|---|---:|---:|---|---:|
| **Part 5** | **Từ vựng (nghĩa / collocation)** | **26** | **21,49%** | chưa rõ *(tag STUDY4: 48,3%)* | 26 |
| **Part 5** | **Từ loại (Word form)** | **10** | **8,26%** | chưa rõ *(tag STUDY4: 28,6%)* | 10 |
| **Part 5** | **Ngữ pháp: Đại từ / Đại từ quan hệ** | **7** | **5,79%** | chưa rõ *(tag Đại từ: 50,0%)* | 7 |
| **Part 5** | Ngữ pháp: Giới từ | 3 | 2,48% | chưa rõ | 3 |
| **Part 5** | Cấu trúc câu / So sánh / Lượng từ | 2 | 1,65% | chưa rõ | 2 |
| **Part 5** | Dạng động từ (V-ing / to-V / Phân từ) | 2 | 1,65% | chưa rõ | 2 |
| **Part 5** | Liên từ / Trạng từ nối | 2 | 1,65% | chưa rõ | 2 |
| **Part 4** | **Chi tiết bài nói** | **7** | **5,79%** | chưa rõ *(tag STUDY4: 33,3%)* | 7 |
| **Part 4** | Danh tính / Đối tượng / Địa điểm | 4 | 3,31% | chưa rõ *(tag STUDY4: 30,8%)* | 4 |
| **Part 4** | Hàm ý câu nói (Implied meaning) | 3 | 2,48% | chưa rõ *(chưa đủ mẫu)* | 3 |
| **Part 4** | Chủ đề / Mục đích (2), Bảng biểu (2) | 4 | 3,31% | chưa rõ *(chưa đủ mẫu)* | 4 |
| **Part 2** | **Câu trần thuật / Gợi ý / Yêu cầu** | **6** | **4,96%** | chưa rõ *(chưa đủ mẫu)* | 6 |
| **Part 2** | HOW (3), YES/NO (3), Tag (2), WHERE (2), WHEN (2), WHY/WHAT/OR (3) | 15 | 12,40% | chưa rõ | 21 |
| **Part 7** | **Đọc hiểu đa đoạn (Double / Triple)** | **6** | **4,96%** | chưa rõ *(tag STUDY4: 31,4%)* | 6 |
| **Part 7** | Suy luận (3), Chi tiết (3), Chủ đề/Mục đích (2) | 8 | 6,61% | chưa rõ | 20 *(gồm 11 Suy luận, 6 Chi tiết, 2 Chủ đề, 1 NOT/TRUE)* |
| **Part 6** | **Điền câu vào đoạn văn** | **5** | **4,13%** | chưa rõ *(tag STUDY4: 41,7%)* | 5 |
| **Part 6** | Đại từ/Giới từ (3), Từ vựng (1), Liên từ (1), Thì/Chia ĐT (1) | 6 | 4,96% | chưa rõ | 6 |
| **Part 3** | Danh tính/Địa điểm (2), Chủ đề (1), Hàm ý (1), Chi tiết (1) | 5 | 4,13% | chưa rõ | 5 |
| **Part 1** | Tranh tả người / vật *(chỉ có lỗi năm 2024)* | 0 | 0,00% | chưa rõ | 6 |

---

### 2.4. Phân tích nguyên nhân sai (Tách bạch Dữ liệu vs Suy luận)

| Nguyên nhân sai | Số lỗi 2026 | Tỉ trọng (2026) | Toàn bộ 24 lượt | Tập trung ở Part nào? (2026) |
|---|---:|---:|---:|---|
| **1. `bẫy`** | **34** | **28,10%** | 42 (28,97%) | **Part 2 (16)**, **Part 7 (7)**, **Part 4 (5)**, Part 3 (4), Part 5 (1), Part 6 (1) |
| **2. `thiếu từ vựng`** | **30** | **24,79%** | 31 (21,38%) | **Part 5 (26)**, **Part 4 (4)** |
| **3. `hổng ngữ pháp`** | **29** | **23,97%** | 29 (20,00%) | **Part 5 (25)**, **Part 6 (4)** |
| **4. `đọc hiểu sai`** | **13** | **10,74%** | 19 (13,10%) | **Part 7 (7)**, **Part 6 (6)** |
| **5. `nghe không ra`** | **13** | **10,74%** | 16 (11,03%) | **Part 4 (7)**, **Part 2 (5)**, Part 3 (1) |
| **6. `chưa rõ`** | **2** | **1,65%** | 8 (5,52%) | Part 4 thiếu ảnh biểu đồ (`A11_Q98`, `A14_Q99`); + 6 câu Part 1 năm 2024 thiếu ảnh |
| **7. `hết giờ`** *(mức từng câu)* | **0** | **0,00%** | 0 (0,00%) | **Dữ liệu không có timestamp từng câu**, nhưng ở **mức bài làm** có bằng chứng mạnh tại `Lượt 16` (bỏ 50 câu cuối sau 72p23s) và tốc độ làm bài chậm gấp 2–6× ở toàn bộ các lượt khác |

#### Giải phẫu chi tiết từng nhóm nguyên nhân (Ghi rõ **Dữ liệu** vs **Suy luận**)

1. **`bẫy` (34 lỗi năm 2026 — #1 toàn bài, đặc biệt nặng ở Part 2 [16/21 lỗi = 76% lỗi Part 2] & Part 7 [7/14]):**
   - **Dữ liệu quan sát được:**
     - `A12_Q10` (Part 2): Câu gốc *"I liked the old **floor** plan much better"* → bạn chọn C chứa *"this **floor**"*, đáp án đúng A (*"The new one gets much more natural light"*).
     - `A12_Q12` (Part 2): Câu gốc *"time to **change** before our dinner reservation"* → bạn chọn A chứa *"already got **change**"* (tiền lẻ), đáp án đúng C.
     - `A12_Q13` (Part 2): Câu gốc *"rooftop solar panels are almost fully installed"* → bạn chọn B nhắc tới *"electrician"*, đáp án đúng C.
     - `A13_Q185` (Part 7): Bạn chọn B (*"Tuesdays or Thursdays"* — khớp nguyên văn 1 dòng trong bảng giao hàng) nhưng bỏ qua câu điều kiện loại trừ ở đoạn bên cạnh; đáp án đúng D.
     - `A16_Q147` (Part 7): Tờ rơi có *"Cedar Lanes, free shoe rental, snack counter"* → bạn chọn B dựa trên *"snack counter"* thay vì trung tâm bowling (A).
   - **Suy luận của giáo viên:** Ở Part 2, bạn có xu hướng **bám từ khóa lặp / đồng âm / liên tưởng gần** (word-matching trap) và hay mất điểm trước **câu trả lời gián tiếp** (indirect response), nhất là dạng câu trần thuật. Ở Part 7, bạn hay dừng lại ngay khi thấy cụm từ khớp chữ (partial match) mà chưa kiểm tra câu điều kiện hoặc đoạn đối chiếu thứ 2.

2. **`thiếu từ vựng` (30 lỗi năm 2026 — áp đảo ở Part 5 [26/52 = 50% lỗi Part 5] & Part 4 [4]):**
   - **Dữ liệu quan sát được:**
     - `A1_Q101` (Part 5): *"contact numbers ... must remain _____"* → bạn chọn `permanent` thay vì `current`.
     - `A1_Q112` (Part 5): *"could not _____ a final decision"* → bạn chọn `conclude` thay vì collocation chuẩn `reach` (a final decision).
     - `A1_Q120` (Part 5): *"keep production downtime to a _____"* → bạn chọn `standstill` thay vì cụm cố định `minimum` (`keep ... to a minimum`).
     - `A11_Q87` (Part 4): Transcript dùng thành ngữ *"blew me away"* → bạn chọn D chứa từ khóa rời *"subscriber responses"* thay vì C (*"impressed by the feedback"*).
   - **Suy luận của giáo viên:** Vốn từ vựng công sở/collocation TOEIC (cụm động từ–danh từ, tính từ trong ngữ cảnh hành chính–sản xuất, từ đồng nghĩa/paraphrase trong Listening) đang là rào cản lớn nhất kéo tụt Part 5. Bạn thường dịch word-by-word từ tiếng Việt (*kết luận quyết định* → `conclude`) thay vì học theo cụm cố định.

3. **`hổng ngữ pháp` (29 lỗi năm 2026 — tập trung 100% ở Part 5 [25] & Part 6 [4]):**
   - **Dữ liệu quan sát được:**
     - **Từ loại (Adj / Adv / N):** `A3_Q107` (*"must be _____"* → chọn danh từ `concision` thay vì tính từ `concise`); `A3_Q111` (*"take an _____ role"* → chọn động từ `activate` thay vì tính từ `active`); `A3_Q124` (*"several _____ measures"* → chọn trạng từ `decisively` thay vì tính từ `decisive`).
     - **Đại từ & Mệnh đề quan hệ:** `A1_Q119` (*"employees _____ recorded hours differ"* → chọn `who` thay vì `whose`); `A6_Q125` (*"_____ marks"* → chọn `These` thay vì `This`); `A16_Q103` (*"close the store by _____"* → chọn `them` thay vì `themselves`).
     - **Giới từ & Cấu trúc động từ:** `A3_Q105` (*"_____ 3 P.M. and 7 P.M."* → chọn `during` thay vì `between`); `A1_Q104` (*"will be _____ in advance to fill..."* → chọn `suggested` thay vì `advised` vì cấu trúc bị động `be advised to-V`).
   - **Suy luận của giáo viên:** Bạn nắm rất vững **Thì động từ (`0/16` lỗi)** và **Liên từ (`3/19` lỗi)**, nhưng còn hổng **nhận diện hậu tố từ loại + cấu trúc cụm danh từ (`Adj + N`, `be + Adj`)**, **đại từ phản thân/chỉ định/sở hữu quan hệ (`whose`)**, và **giới từ cố định (`between ... and ...`)**. Đây là nhóm lỗi **dễ vá và lên điểm nhanh nhất**!

4. **`đọc hiểu sai` (13 lỗi năm 2026 — tập trung ở Part 6 [6 — gồm 5 điền câu & 1 trạng từ nối] & Part 7 [7 — chủ yếu suy luận/đa đoạn]):**
   - **Dữ liệu quan sát được:**
     - `A4_Q178` & `A4_Q179` (Part 7): Email có *"attorneys / neighboring firm's suite"* → bạn hiểu nhầm thành dùng chung phòng Suite 402; nhầm *"reduced supply airflow"* thành quạt thông gió chung nhiều phòng thay vì máy lạnh phòng họp.
     - `A13_Q186` (Part 7): *"traveling overseas next month"* → bạn chọn *"plans to move to another country soon"*.
     - `A15_Q196` (Part 7): Tên cơ sở là *"Indoor Recreation Centre"* → bạn chọn *"hosts mainly outdoor activities"*.
     - Part 6: 5/12 câu **điền câu vào đoạn văn** sai (41,7%), chiếm gần nửa số lỗi Part 6.
   - **Suy luận của giáo viên:** Khi đọc đoạn dài hoặc nối thông tin giữa 2–3 văn bản, bạn dễ hiểu lệch nghĩa chi tiết phủ định/đối lập (*indoor vs outdoor*, *traveling vs moving*) và chưa kiểm tra kỹ **mạch liên kết câu trước–sau** (đại từ thay thế, từ nối logic) khi làm câu điền câu Part 6.

5. **`nghe không ra` (13 lỗi năm 2026 — chủ yếu Part 4 [7] & Part 2 [5]):**
   - **Dữ liệu quan sát được:** Part 4 sai 10/21 câu ở dạng **Telephone message (47,6%)**, đặc biệt các câu chi tiết (`6/18`) và hàm ý (`3/4`, ví dụ `A14_Q88` bỏ lỡ mạch thời gian *"starts at eleven o'clock... time our walk... let's get started"*).
   - **Suy luận của giáo viên:** Tin nhắn thoại (Telephone message) trong Part 4 thường nói nhanh, chứa nhiều thông tin lồng ghép (tên người, lý do gọi, thay đổi lịch/đơn hàng, hành động yêu cầu người nghe làm tiếp) và diễn đạt lại (paraphrase) so với 4 phương án in trên đề; tốc độ xử lý thông tin nghe liền mạch chưa kịp giữ ý chính.

---

### 2.5. Xu hướng theo thời gian (2024 → 12/2026)

| Giai đoạn | Số lượt | Đã làm | Độ chính xác chung | Listening (Đã làm) | Reading (Đã làm) | Tốc độ chung |
|---|---:|---:|---:|---:|---:|---:|
| `2024-08` (Lượt 24, 23) | 2 | 21 | 42,9% | 36,8% (19) | 100,0% (2) | 60,5 s/câu |
| `2025-02/03/08` (Lượt 22–19) | 4 | 17 | 29,4% | — (0) | 29,4% (17) | 229,3 s/câu |
| `2026-08/09` (Lượt 18–13) | 6 | 165 | 64,2% | 69,1% (55) | 61,8% (110) | 115,0 s/câu |
| `2026-11` (Lượt 12–9) | 4 | 100 | 76,0% | 76,0% (100) | — (0) | 94,7 s/câu |
| `2026-12` (Lượt 8–1) | 8 | 165 | **77,0%** | **91,2%** (34) | **73,3%** (131) | 114,2 s/câu |

**Xu hướng theo từng Part trong năm 2026 (Dữ liệu + Nhận định):**
- **Đi lên rõ rệt:** Reading tổng tăng từ **61,8%** (tháng 8–9/2026) → **73,3%** (tháng 12/2026); Part 6 tăng từ **68,8%** → **81,3%** (2 lần liên tiếp); Part 7 tăng từ **29,4%** (2025) → **70,0%–77,8%** ở các lượt đơn Part 7 giai đoạn 9–12/2026 *(ngoại trừ Lượt 16 bấm giờ chỉ đạt 25,0% [1/4]; tốc độ các lượt đơn vẫn rất chậm 221–423 s/câu)*.
- **Dao động chưa ổn định:** Part 5 đi qua `66,7% → 50,0% (bấm giờ) → 76,7% → 63,3% → 70,0%` — cho thấy nền ngữ pháp từ loại & từ vựng vẫn phụ thuộc nhiều vào độ quen thuộc của từng đề.
- **Giậm chân tại chỗ:** **Part 4 đứng yên đúng 70,0% → 70,0%** qua cả 2 lượt (tháng 9 và tháng 11/2026) dù tốc độ làm chậm thêm từ `86 s/câu` lên `98 s/câu`.
- **Cần kiểm chứng lại dưới áp lực giờ:** Part 2 nhảy từ `68% → 56% → 92%` nhưng lượt 92% mất tới `136,9 s/câu` (chậm gần gấp đôi); Part 3 ổn định `87,9%–100%` nhưng mất `114–146 s/câu`.

---

### 2.6. Bảng xếp hạng ưu tiên cải thiện (Mục tiêu 700 trong 6 tháng, 30 phút/ngày)

Chấm ưu tiên theo đúng 3 tiêu chí: **(1) Mức độ sai (tỉ lệ & số lỗi)**, **(2) Tần suất xuất hiện trong đề TOEIC LR 200 câu**, **(3) Khả năng cải thiện nhanh & bền trước ngày thi**.

| Hạng | Hạng mục điểm yếu | Mức độ sai (dữ liệu 2026) | Tần suất trong đề TOEIC | Khả năng cải thiện (6 tháng) | Vai trò để đạt 700 |
|---:|---|---|---|---|---|
| **P0 (Bắt buộc làm trước)** | **Chẩn đoán mốc điểm thật (Full Test 120 phút bấm giờ chuẩn, không tua lại audio)** | Hiện *"chưa rõ"* điểm thật; tốc độ đang chậm 2–6× | 200/200 câu | Xác định ngay trong Tuần 1 | Loại bỏ "ảo giác độ chính xác" do luyện không bấm giờ |
| **P1** | **Part 5 – Ngữ pháp cốt lõi: Từ loại (Adj/Adv/N) + Đại từ/MĐQH + Giới từ** | Tính từ **60%**, Đại từ **50%**, Giới từ (P5+P6) **50%**, Trạng từ **34,6%**, Danh từ **33,3%** (25 lỗi) | ~15–18 câu/đề (Part 5+6) | **Rất cao (nhanh nhất: 3–4 tuần)** | Vá nhanh lỗi chắc điểm, đồng thời kéo tốc độ Part 5 từ `58s` về `<25s/câu` |
| **P2** | **Part 5 – Từ vựng công sở & Collocation** | **48,3% (28/58 câu)** — chiếm **23,1%** tổng lỗi 2026 | ~15–18 câu/đề (Part 5+6) + hỗ trợ toàn bộ P3–P7 | **Cao (tích lũy đều 6 tháng)** | Điểm nghẽn số 1; tăng từ vựng giúp mở khóa luôn Part 4, 6, 7 |
| **P3** | **Part 2 – Bẫy lặp từ, đồng âm & Câu trả lời gián tiếp / Câu trần thuật** | 28,0% (21/75); **76% lỗi Part 2 là dính bẫy**; Câu trần thuật `5/9` *(chưa đủ mẫu)* | 25 câu/đề (12,5% đề) | **Rất cao (4–6 tuần)** | Rất dễ lấy 20–22/25 câu ở tốc độ nghe thật để gánh điểm Listening lên 370–400 |
| **P4** | **Part 4 – Nghe hiểu bài nói độc thoại (đặc biệt Telephone message & Chi tiết/Paraphrase)** | **30,0% (18/60)** giậm chân; riêng **Telephone message 47,6% (10/21)** | 30 câu/đề (15% đề) | **Trung bình – Cao (8–12 tuần)** | Quyết định vượt ngưỡng Listening 370+; cần luyện nghe 1 lần liên tục |
| **P5** | **Part 7 – Tốc độ đọc + Câu hỏi Suy luận (Inference) & Đối chiếu đa đoạn** | **32,6% (14/43)**; Suy luận **45,0%** (All-24: 58,6%); tốc độ **301 s/câu** (chậm 5×) | **54 câu/đề (27% đề!)** | **Trung bình – Cao (cần rèn tốc độ dài hạn 3–5 tháng)** | Nếu không giảm tốc độ từ `301s` xuống `~60s/câu`, sẽ lặp lại kịch bản bỏ 40–50 câu như Lượt 16 |
| **P6** | **Part 6 – Điền câu vào đoạn văn + Giảm tốc độ (171s → 35s/câu)** | **41,7% (5/12)** ở dạng điền câu; làm chậm 5× | 16 câu/đề (8% đề) | **Cao (3–4 tuần)** | Dễ nâng từ 11–13/16 lên 13–14/16 và tiết kiệm được ~30 phút cho Part 7 |
| **P7 (Chẩn đoán bổ sung)** | **Các dạng `< 10 câu` chưa đủ mẫu** (Part 1, Part 5 So sánh/Phân từ/MĐQH, Part 4 Hàm ý/Bảng biểu, Part 7 Single passage & NOT/Synonym) | Đang ghi **"chưa đủ mẫu"** | Rải rác ~25–35 câu/đề | Lồng ghép kiểm tra trong 2 tuần đầu | Tránh bỏ sót điểm yếu ẩn hoặc tốn thời gian ôn phần thực ra đã ổn |

---

## 3. Chốt dừng chờ duyệt (Sau Bước 2)

Trước khi mình chuyển sang **Bước 3 (Xuất `toeic_plan/study_plan.md` chi tiết theo từng tuần/ngày với quỹ 30 phút/ngày, lặp ngắt quãng 1–3–7–14 ngày, kiểm tra trộn dạng cuối tuần và tiêu chí đạt từng dạng)**, bạn xem giúp và xác nhận 3 điểm sau:

1. **Bạn có đồng ý với danh sách ưu tiên P0 → P7** ở Mục 2.6 không? *(Đặc biệt việc xếp **chẩn đoán bấm giờ thật** và xử lý **tốc độ làm bài** song song với vá lỗi Part 5 → Part 2 → Part 4 → Part 7/6).*
2. **Xác nhận về thói quen luyện Listening trên STUDY4:** Đúng là các lượt Part 2, 3, 4 gần đây bạn có dừng/nghe lại audio nên thời gian lên 40–60 phút/Part không? *(Nếu đúng, mình sẽ thiết kế riêng giai đoạn chuyển dần từ nghe kỹ sang **nghe 1 lần đúng nhịp thi thật** trong Bước 3).*
3. Bạn có muốn điều chỉnh trọng tâm nào (ví dụ ưu tiên kéo Reading hay Listening trước, hoặc ngày cuối tuần có thể dành thêm 60–120 phút để làm mini-test/full-test bấm giờ không, hay giữ cứng **30 phút/ngày cả 7 ngày**)?
