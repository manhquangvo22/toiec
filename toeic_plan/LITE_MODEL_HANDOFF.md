# TOEIC LITE-MODEL HANDOFF — QUANG (TIẾT KIỆM >85% TOKEN)

> **LUẬT CẤM NGẶT (BẮT BUỘC):** **KHÔNG nạp `stats_report.json` (336 KB), `error_log.json` (167 KB), hay `normalized_errors.csv` (162 KB) vào chat context!** Chỉ chạy CLI `sr_engine.py` / `quick_study.py` để lấy output ngắn (<30 dòng) và **chỉ đọc đúng mục bài tập hôm nay** (`StartLine`/`EndLine`). **KHÔNG sửa/xóa 7 file gốc.**

## 1. Hồ sơ & Chỉ số thật của Quang (5 dòng)
- **Mục tiêu:** `700/990` TOEIC L&R (6 tháng: `28/12/2026 – 27/06/2027`; cân bằng `L 380–400 + R 320–340`).
- **Lịch học:** T2–T6 cứng **`30p/ngày`** (`5p SR → 7p 1 điểm kiến thức → 10p bài mới bấm giờ → 8p chữa & nạp SR`); T7/CN `45–120p` trộn dạng / Full Test.
- **Mốc điểm thật (`P0`):** Hiện `chưa rõ` → làm **Full Test 120p bấm giờ chuẩn `Coll 1 Test 2` ngày `CN 03/01/2027`** (nghe 1 lần không tua).
- **Điểm yếu 2026 (`121 lỗi / 430 câu = 28.1%`):** P5 `34.7%` (Vocab `48.3%`, Adj `60%`, Đại từ/Giới từ `50%`), P7 `32.6%` (Inference `45%`), P4 `30.0%` (Tel msg `47.6%`), P2 `28.0%` (`76%` bẫy), P6 `22.9%` (Điền câu `41.7%`). Điểm mạnh: Thì `0/16` lỗi.
- **Báo động tốc độ (chậm 2.5–5.3×):** P2 `4.8×`, P3 `4.7×`, P4 `3.1×` (do tua audio), P5 `2.5×`, P6 `5.3×`, P7 `5.2×` (Lượt 16 bỏ 50 câu cuối). Đích Reading 75p: **`12p P5 → 9p P6 → 54p P7`**.

## 2. Danh mục kho học liệu (`/home/quang/toeic_study/toeic_plan/`)
*(Mỗi bộ luyện tách 2 file: `*_exercises.md` chỉ đề & `*_answers_and_explanations.md` đáp án + giải thích + transcript)*

| Nhóm / Bộ bài | File chính trong `toeic_plan/` | Nội dung trọng tâm |
|---|---|---|
| **Tuần 1–10 (Reading)** | `week1, week3..week10_{exercises,answers_and_explanations}.md` | Ngữ pháp lõi P5, Collocation, Part 6 Điền câu |
| **GĐ 2 & Chuyên sâu Reading** | `phase2_part5_vocab_*`, `phase2_part4_part6_*`, `phase2_part7_*`, `part5_grammar_mastery_*`, `part7_*`, `mock_reading_*` | 6 chủ điểm Vocab P5, P6 Điền câu, P7 tốc độ/đa đoạn |
| **Kho đề ETS thật (Listening + Reading)** | `packs/ets2021..2025_*.json` · `ets_audio/ets2021_t01..05.mp3`, `ets2023_t01..10.mp3` | 100% Listening Part 2–4 dùng giọng gốc ETS MP3; Reading ETS 2021–2025 |
| **SR & Sổ tay** | `sr_review_pack_*` · `personal_cheat_sheet.md` | 22 câu biến thể Reading; công thức 121 lỗi, 120+ collocation |

## 3. Lệnh CLI 1 dòng (chỉ chạy lệnh, không đọc JSON!)
```bash
SR=/home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py
LOG=/home/quang/toeic_study/toeic_plan/error_log.json
python3 $SR due --log $LOG --limit 10                          # 1) Lấy hàng đợi ôn hôm nay
python3 $SR log --log $LOG --id ID --result correct --sister   # 2) Nạp kết quả (đổi wrong nếu sai)
python3 $SR summary --log $LOG                                 # 3) Xem tổng quan SR
python3 $SR weights --log $LOG --weekly-minutes 270            # 4) Xem trọng số động 7 Part
python3 /home/quang/toeic_study/toeic_plan/quick_study.py      # 5) Menu học nhanh 30p (nếu có)
```

## 4. Prompt mẫu (Copy-Paste vào phiên Model giá rẻ / Lite)
```text
Bạn là gia sư TOEIC L&R của Quang. Hãy đọc DUY NHẤT file:
/home/quang/toeic_study/toeic_plan/LITE_MODEL_HANDOFF.md
TUYỆT ĐỐI KHÔNG đọc stats_report.json, error_log.json hay normalized_errors.csv.
Bước 1: Chạy lệnh `sr_engine.py due --limit 5` để lấy bài ôn Chặng 1 (5p).
Bước 2: Hôm nay mình học [VD: Tuần 2 - Ngày 8 / SR Review Pack]. Chỉ đọc đúng phần bài tập hôm nay trong file `*_exercises.md`, KHÔNG lộ đáp án trước khi mình gửi bài làm (VD: 1A 2C...).
Bước 3: Khi mình nộp đáp án, đối chiếu đúng mục trong `*_answers_and_explanations.md`, chấm điểm ngắn gọn và chạy `sr_engine.py log` cho các câu sai/ôn SR. Giữ tổng buổi học trong 30 phút!
```
