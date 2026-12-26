# ĐÁP ÁN, GIẢI THÍCH CHI TIẾT & LỆNH CẬP NHẬT SR (24 CÂU — BỘ BIẾN THỂ)

> **Xác minh chất lượng:** Toàn bộ **24/24 câu biến thể** đều được biên soạn mới 100%, bám sát đúng quy tắc ngữ pháp/collocation/bẫy của lỗi gốc trong `error_log.json`, **đảo 24/24 chữ cái đáp án** khác với đề gốc để chống học vẹt, và đã kiểm định duy nhất 1 đáp án đúng.
> - File đề bài riêng (không có đáp án): **[sr_review_pack_exercises.md](sr_review_pack_exercises.md)**
> - Sau khi chấm xong, kéo xuống **Mục III** cuối file để chạy lệnh `sr_engine.py log` cập nhật ngay tiến độ SR & mở khóa `needs_sister_question` cho `A1_Q112`.

---

## I. Bảng đáp án nhanh (Quick Answer Key)

### Phần 1 — Bộ câu biến thể (`Sister Questions`) cho lỗi tái phạm `★★` `A1_Q112` (3 câu)
| STT | Mã câu biến thể | Lỗi gốc (`error_log.json`) | Đáp án | Đáp án gốc (đã đảo) | Điểm kiểm tra cốt lõi |
|---:|---|---|---:|---:|---|
| 1 | `SR_SIS_A1Q112_01` | `A1_Q112` (`★★`, sai 2 lần: `C`, `A`) | **C** (`reach`) | B | Collocation `reach a unanimous decision` |
| 2 | `SR_SIS_A1Q112_02` | `A1_Q112` (`★★`, sai 2 lần: `C`, `A`) | **A** (`reach`) | B | Collocation `reach a workable compromise` |
| 3 | `SR_SIS_A1Q112_03` | `A1_Q112` (`★★`, sai 2 lần: `C`, `A`) | **D** (`reach`) | B | Collocation `reach a formal decision` |

### Phần 2 — 14 câu biến thể tương đương cho 14 câu SR đến hạn `2026-12-24` (14 câu)
| STT | Mã câu biến thể | Lỗi gốc (`error_log.json`) | Đáp án | Đáp án gốc (đã đảo) | Điểm kiểm tra cốt lõi |
|---:|---|---|---:|---:|---|
| 4 | `SR_DUE_01` | `A1_Q104` (`★`, chọn `A`) | **B** (`advised`) | D | Bị động `be advised + to-V` |
| 5 | `SR_DUE_02` | `A1_Q120` (`★`, chọn `B`) | **D** (`minimum`) | C | Cụm cố định `keep ... to a minimum` |
| 6 | `SR_DUE_03` | `A1_Q125` (`★`, chọn `B`) | **C** (`breakdown`) | A | Từ vựng `detailed breakdown of expenses` |
| 7 | `SR_DUE_04` | `A1_Q126` (`★`, chọn `B`) | **B** (`stop`) | A | Từ vựng `designated stop` (vs `route`) |
| 8 | `SR_DUE_05` | `A1_Q127` (`★`, chọn `C`) | **A** (`provisional`) | D | Tính từ `remain provisional` (tạm thời) |
| 9 | `SR_DUE_06` | `A3_Q103` (`★`, chọn `A`) | **D** (`insight`) | C | Collocation `insight into` |
| 10 | `SR_DUE_07` | `A3_Q105` (`★`, chọn `A`) | **C** (`between`) | B | Giới từ cặp `between A and B` |
| 11 | `SR_DUE_08` | `A3_Q107` (`★`, chọn `D`) | **C** (`precise`) | A | Từ loại `must be + Adj` (tránh đuôi `-ion`) |
| 12 | `SR_DUE_09` | `A3_Q108` (`★`, chọn `B`) | **A** (`only`) | D | Trạng từ thời gian `only + mốc quá khứ` |
| 13 | `SR_DUE_10` | `A3_Q111` (`★`, chọn `B`) | **D** (`innovative`) | C | Từ loại `an + Adj + N` (tránh V `-ate`) |
| 14 | `SR_DUE_11` | `A3_Q116` (`★`, chọn `B`) | **B** (`delaying`) | D | Dạng động từ `risk + V-ing` |
| 15 | `SR_DUE_12` | `A3_Q118` (`★`, chọn `B`) | **A** (`The fact that`) | C | Mệnh đề danh ngữ làm chủ ngữ |
| 16 | `SR_DUE_13` | `A3_Q123` (`★`, chọn `A`) | **B** (`Despite`) | D | Giới từ nhượng bộ `Despite + Cụm N` |
| 17 | `SR_DUE_14` | `A3_Q124` (`★`, chọn `B`) | **D** (`protective`) | A | Từ loại `several + Adj + N` (tránh `-ly`) |

### Phần 3 — 7 câu biến thể phòng tái phạm cho kho cũ Part 2 & Part 7 (7 câu)
| STT | Mã câu biến thể | Lỗi kho cũ liên kết | Part | Đáp án | Đáp án gốc (đã đảo) | Bẫy / Kỹ năng cốt lõi |
|---:|---|---|---|---:|---:|---|
| 18 | `SR_HIST_01` | `A23_Q8` (`★★`, sai 2 lần: `C→C`) | Part 2 | **C** | B | Câu hỏi `WHO` + bẫy lặp từ (`counter`) |
| 19 | `SR_HIST_02` | `A23_Q9` (`★★`, sai 2 lần: `B→C`) | Part 2 | **B** | A | Câu hỏi `OR` + paraphrase (`individually` = `on my own`) |
| 20 | `SR_HIST_03` | `A21_Q147` (`★★`, sai 2 lần: `A→A`) | Part 7 | **A** | D | Suy luận đối tượng mục tiêu + bẫy tên diễn giả bị thay |
| 21 | `SR_HIST_04` | `A21_Q148` (`★★`, sai 2 lần: `D→D`) | Part 7 | **D** | B | Cộng ngày (`Date: March 4` + `10 days` = `March 14`) |
| 22 | `SR_HIST_05` | `A21_Q149` (`★★`, sai 2 lần: `B→A`) | Part 7 | **B** | C | Theo dõi vị trí người nói qua mốc giờ chat + từ `"here"` |
| 23 | `SR_HIST_06` | `A21_Q153` (kho cũ P7 Inference) | Part 7 | **C** | B | Suy luận loại hình doanh nghiệp từ danh mục hàng đặt mua |
| 24 | `SR_HIST_07` | `A20_Q155` & `A20_Q157` (kho cũ P7) | Part 7 | **D** | C | Chống bẫy đảo chủ thể + kiểm tra chi tiết trái nghĩa |

---

## II. Giải thích chi tiết từng câu (1-1 theo mã câu)

### PHẦN 1 — BỘ CÂU BIẾN THỂ (`SISTER QUESTIONS`) CHO LỖI TÁI PHẠM `★★` `A1_Q112`

#### 1. `SR_SIS_A1Q112_01` — Đáp án đúng: **(C) reach**
- **Liên kết lỗi gốc:** `A1_Q112` (`★★`, sai 2 lần: lần 1 chọn `conclude`, lần 2 chọn `arrive`).
- **Dạng câu:** Part 5 — Từ vựng / Collocation cố định (`reach + a/an + (adj) + decision`).
- **Dịch nghĩa:** Vì hai ứng viên vòng cuối đều nhận được điểm phỏng vấn cao ngang nhau, hội đồng tuyển dụng đã không thể đưa ra quyết định nhất trí cho đến khi toàn bộ thông tin tham chiếu nghề nghiệp được xác minh.
- **Giải thích đáp án đúng:** Trong tiếng Anh chuẩn công sở (và đề ETS), động từ cố định đi trực tiếp với tân ngữ `a (final/unanimous/formal) decision` là **`reach`** (*reach a unanimous decision* = đi tới/đạt được quyết định nhất trí).
- **Loại trừ phương án nhiễu:**
  - **(A) `arrive`:** là nội động từ, **không bao giờ** có tân ngữ trực tiếp phía sau; muốn đi với *decision* bắt buộc phải có giới từ `at` (`arrive at a decision`). Ở câu này sau chỗ trống là `a unanimous decision` (không có `at`) → loại ngay!
  - **(B) `settle`:** dùng trong `settle a dispute / claim / bill` (giải quyết tranh chấp/hóa đơn) hoặc `settle on + N` (chốt chọn), không ghép `settle a decision`.
  - **(D) `conclude`:** mang nghĩa "kết thúc một sự kiện/cuộc họp" (`conclude a meeting`) hoặc "kết luận rằng" (`conclude that + mệnh đề`), **không** ghép `conclude a decision` (lỗi dịch từng từ từ tiếng Việt "kết luận quyết định").
- **Bẫy / Mẹo ghi nhớ:** Thấy cụm `_____ a (final/unanimous/formal) decision` mà **không có giới từ `at`** → khóa ngay **`reach`** trong 3 giây!

#### 2. `SR_SIS_A1Q112_02` — Đáp án đúng: **(A) reach**
- **Liên kết lỗi gốc:** `A1_Q112` (`★★` — mở rộng họ collocation `reach + a compromise`).
- **Dạng câu:** Part 5 — Từ vựng / Collocation cố định (`reach a compromise`).
- **Dịch nghĩa:** Sau sáu giờ đàm phán về mức lương làm thêm cuối tuần, đại diện công đoàn và ban giám đốc nhà máy cuối cùng đã có thể đạt được một thỏa hiệp khả thi.
- **Giải thích đáp án đúng:** Cụm cố định chuẩn để nói "đạt được thỏa hiệp" là **`reach a compromise`** (tương tự *reach a decision / reach an agreement / reach a consensus*).
- **Loại trừ phương án nhiễu:**
  - **(B) `conclude`:** đi với buổi họp/cuộc đàm phán (`conclude negotiations`), không đi với `a compromise`.
  - **(C) `arrive`:** nội động từ, thiếu giới từ `at` (`arrive at a compromise`), sai ngữ pháp khi đứng trực tiếp trước `a workable compromise`.
  - **(D) `settle`:** dùng để dàn xếp xung đột (`settle a dispute`), không nói `settle a compromise` (nếu muốn dùng `settle`, phải dùng giới từ `settle on a compromise`).
- **Bẫy / Mẹo ghi nhớ:** Học trọn bộ 4 cụm anh em: **`reach a decision` · `reach a compromise` · `reach an agreement` · `reach a consensus`** — tất cả đều không cần giới từ!

#### 3. `SR_SIS_A1Q112_03` — Đáp án đúng: **(D) reach**
- **Liên kết lỗi gốc:** `A1_Q112` (`★★` — kiểm tra lại phản xạ khi đảo đáp án sang `D`).
- **Dạng câu:** Part 5 — Từ vựng / Collocation cố định (`reach a formal decision`).
- **Dịch nghĩa:** Trước khi cấp giấy phép cải tạo thương mại cho nhà hát lịch sử, hội đồng quy hoạch thành phố dự kiến sẽ đưa ra quyết định chính thức tại phiên điều trần công khai vào thứ Năm.
- **Giải thích đáp án đúng:** Sau `expects to` cần động từ nguyên mẫu ghép chuẩn với tân ngữ trực tiếp `a formal decision` → chỉ **`reach`** tạo thành collocation chuẩn xác.
- **Loại trừ phương án nhiễu:**
  - **(A) `settle`:** không đi trực tiếp với `a decision` (chỉ đi với `a dispute / lawsuit / matter`).
  - **(B) `conclude`:** chỉ dùng cho kết thúc phiên điều trần (`conclude the hearing`), không dùng `conclude a decision`.
  - **(C) `arrive`:** nội động từ, thiếu giới từ `at` nên sai ngữ pháp trước `a formal decision`.
- **Bẫy / Mẹo ghi nhớ:** Nếu bạn làm đúng cả 3/3 câu `SR_SIS_A1Q112_01..03`, bạn đã phá vỡ hoàn toàn thói quen chọn nhầm `conclude/arrive` và đủ điều kiện chạy lệnh `--sister --result correct` cho `A1_Q112`!

---

### PHẦN 2 — 14 CÂU BIẾN THỂ TƯƠNG ĐƯƠNG CHO 14 CÂU SR ĐẾN HẠN `2026-12-24`

#### 4. `SR_DUE_01` — Đáp án đúng: **(B) advised**
- **Liên kết lỗi gốc:** `A1_Q104` (Quang chọn `A. suggested`, đáp án đúng `D. advised`).
- **Dạng câu:** Part 5 — Cấu trúc động từ bị động (`be advised + to-V`).
- **Dịch nghĩa:** Vì việc rã băng đường băng có thể gây trì hoãn lên máy bay gián đoạn vào tối nay, hành khách khởi hành được khuyến cáo mạnh mẽ nên kiểm tra thông báo tình trạng chuyến bay trước khi ra nhà ga.
- **Giải thích đáp án đúng:** Ngay sau chỗ trống là động từ nguyên mẫu có `to` (`to check`). Trong 4 động từ đã cho, chỉ **`advise`** có cấu trúc `advise someone to do something` → khi chuyển sang bị động thành **`be advised to-V`** (*are strongly advised to check*).
- **Loại trừ phương án nhiễu:**
  - **(A) `suggested`:** `suggest` **KHÔNG BAO GIỜ** đi với `someone to-V` (nên không có `people are suggested to check`; chỉ dùng `suggest doing` hoặc `suggest that S + V`).
  - **(C) `notified`:** `notify` đi với `of + N` hoặc `that + mệnh đề` (`be notified of delays / that...`), không dùng `be notified to-V`.
  - **(D) `informed`:** giống `notify`, chỉ dùng `be informed of/about + N` hoặc `that + mệnh đề`, không dùng `be informed to-V`.
- **Bẫy / Mẹo ghi nhớ:** Thấy khung **`[Người] + be + _____ + to-V`** → gạt ngay `suggested / informed / notified`, chọn nhóm **`advised / encouraged / asked / required / instructed`**!

#### 5. `SR_DUE_02` — Đáp án đúng: **(D) minimum**
- **Liên kết lỗi gốc:** `A1_Q120` (Quang chọn `B. standstill`, đáp án đúng `C. minimum`).
- **Dạng câu:** Part 5 — Cụm từ cố định (`keep ... to a minimum`).
- **Dịch nghĩa:** Để giữ cho sự gián đoạn dịch vụ ở mức tối thiểu, đội ngũ công nghệ của bệnh viện sẽ cài đặt phần mềm hồ sơ bệnh nhân cập nhật sau nửa đêm Chủ Nhật.
- **Giải thích đáp án đúng:** **`keep [something] to a minimum`** là thành ngữ văn phòng kinh điển trong TOEIC, nghĩa là "hạn chế điều bất lợi xuống mức thấp nhất có thể".
- **Loại trừ phương án nhiễu:**
  - **(A) `standstill`:** chỉ đi với động từ `come / bring` (`come to a standstill` = rơi vào trạng thái tê liệt hoàn toàn), không dùng `keep ... to a standstill`.
  - **(B) `decrease`:** nghĩa là "sự sụt giảm" (`a decrease in`), không ghép với `keep ... to a`.
  - **(C) `reduction`:** nghĩa là "sự cắt giảm" (`a reduction in`), không tạo cụm với `keep ... to a`.
- **Bẫy / Mẹo ghi nhớ:** Gặp **`keep [chi phí / gián đoạn / tiếng ồn / thời gian ngừng máy] to a _____`** → 100% chọn **`minimum`**!

#### 6. `SR_DUE_03` — Đáp án đúng: **(C) breakdown**
- **Liên kết lỗi gốc:** `A1_Q125` (Quang chọn `B. estimate`, đáp án đúng `A. breakdown`).
- **Dạng câu:** Part 5 — Từ vựng tài chính / kế toán (`a detailed breakdown of`).
- **Dịch nghĩa:** Trước khi phê duyệt hoàn ứng cho hội nghị khu vực, phòng kế toán đã yêu cầu một bản kê khai phân tích chi tiết toàn bộ các khoản chi phí đi lại và lưu trú theo từng mục.
- **Giải thích đáp án đúng:** Trong tài chính – hóa đơn, **`breakdown`** không chỉ nghĩa là "hỏng máy" mà còn mang nghĩa cực kỳ hay ra đề TOEIC: **bảng phân tách/liệt kê chi tiết từng hạng mục chi phí** (`a full/detailed breakdown of fees/expenses`).
- **Loại trừ phương án nhiễu:**
  - **(A) `forecast`:** bản dự báo (dùng cho doanh thu/thời tiết tương lai), không dùng cho khoản chi đã phát sinh cần hoàn ứng.
  - **(B) `estimate`:** bảng ước tính giá **trước khi** làm dịch vụ, sai ngữ cảnh hoàn ứng (`reimbursement` là chi phí đã thanh toán thực tế).
  - **(D) `reminder`:** thư/lời nhắc nhở, không mang nghĩa liệt kê chi phí theo mục (`itemized`).
- **Bẫy / Mẹo ghi nhớ:** Thấy cụm `full/detailed _____ of individual fees / itemized expenses` → nhớ nghĩa #2 của **`breakdown`** = bảng kê chi tiết từng khoản!

#### 7. `SR_DUE_04` — Đáp án đúng: **(B) stop**
- **Liên kết lỗi gốc:** `A1_Q126` (Quang chọn `B. route`, đáp án đúng `A. stop`).
- **Dạng câu:** Part 5 — Từ vựng vận tải / đi lại (`designated stop`).
- **Dịch nghĩa:** Trong khi đội kỹ thuật tiện ích sửa chữa vỉa hè bên ngoài Tòa nhà C, xe buýt đưa đón nhân viên buổi sáng sẽ đón khách tại một điểm dừng được chỉ định đối diện quảng trường phía Bắc.
- **Giải thích đáp án đúng:** Giới từ vị trí điểm **`at`** + động từ **`pick up employees`** + địa điểm cụ thể (`across from the north plaza`) yêu cầu một danh từ chỉ **điểm đón/trạm dừng** → **`stop`** (`designated stop` = điểm dừng quy định).
- **Loại trừ phương án nhiễu:**
  - **(A) `route`:** tuyến đường (cả lộ trình dài, đi với `along/on a route`), không dùng để chỉ một điểm đứng đón khách `at a designated ___ across from...`.
  - **(C) `fare`:** giá vé xe, hoàn toàn vô nghĩa sau `pick up employees at a...`.
  - **(D) `seat`:** chỗ ngồi bên trong xe, không thể nằm "đối diện quảng trường phía Bắc".
- **Bẫy / Mẹo ghi nhớ:** Phân biệt nhanh: **`route`** = cả tuyến đường (đường đi); **`stop`** = 1 điểm dừng cố định (nơi xe dừng đón/trả khách, thường đi với giới từ `at`).

#### 8. `SR_DUE_05` — Đáp án đúng: **(A) provisional**
- **Liên kết lỗi gốc:** `A1_Q127` (Quang chọn `C. reluctant`, đáp án đúng `D. provisional`).
- **Dạng câu:** Part 5 — Từ vựng tính từ công sở (`remain provisional`).
- **Dịch nghĩa:** Thời khóa biểu hội thảo đã gửi cho các giám đốc chi nhánh vẫn chỉ mang tính tạm thời cho đến khi các diễn giả chính xác nhận chuyến bay đến vào tuần tới.
- **Giải thích đáp án đúng:** Vì diễn giả chưa xác nhận lịch bay (`until ... confirm`), nên thời khóa biểu (`timetable`) chưa chính thức mà còn có thể thay đổi → **`provisional`** (= tạm thời, dự kiến, đồng nghĩa `tentative`).
- **Loại trừ phương án nhiễu:**
  - **(B) `reluctant`:** miễn cưỡng, do dự — chỉ dùng miêu tả **con người**, không mô tả `timetable` (vật).
  - **(C) `hesitant`:** ngập ngừng, lưỡng lự — cũng chỉ dùng cho **con người/thái độ**, không mô tả lịch trình.
  - **(D) `premature`:** quá sớm, vội vã — không hợp logic với `remains _____ until ... confirm`.
- **Bẫy / Mẹo ghi nhớ:** Chủ ngữ là **lịch trình / ngày tháng / thỏa thuận** (`schedule / dates / timetable`) + chưa chốt (`not yet confirmed`) → chọn **`provisional`** hoặc **`tentative`**, loại ngay tính từ cảm xúc của người (`reluctant / hesitant`)!

#### 9. `SR_DUE_06` — Đáp án đúng: **(D) insight**
- **Liên kết lỗi gốc:** `A3_Q103` (Quang chọn `A. overview`, đáp án đúng `C. insight`).
- **Dạng câu:** Part 5 — Collocation danh từ + giới từ (`insight into`).
- **Dịch nghĩa:** Các cuộc phỏng vấn khảo sát thực hiện với khách hàng rời đi đã mang lại góc nhìn sâu sắc quý giá về lý do người mua sắm bỏ giỏ hàng trực tuyến trước khi thanh toán.
- **Giải thích đáp án đúng:** Ngay sau chỗ trống là giới từ **`into`** và trước `valuable` không có mạo từ `a/an`. **`insight`** (danh từ không đếm được trong cụm `valuable insight into...`) là danh từ duy nhất vừa không cần mạo từ vừa đi cố định với **`into`**.
- **Loại trừ phương án nhiễu:**
  - **(A) `overview`:** đi với giới từ **`of`** (`an overview of`), đồng thời là danh từ đếm được số ít nên phải có mạo từ `an`.
  - **(B) `feedback`:** đi với giới từ **`on / about`** (`feedback on`), không đi với `into`.
  - **(C) `conclusion`:** danh từ đếm được số ít (thiếu `a`) và đi với `about / regarding`, không đi với `into`.
- **Bẫy / Mẹo ghi nhớ:** Móc đôi ăn điểm trong 2 giây: **`provide / offer + (useful/valuable) insight + into`**!

#### 10. `SR_DUE_07` — Đáp án đúng: **(C) between**
- **Liên kết lỗi gốc:** `A3_Q105` (Quang chọn `A. during`, đáp án đúng `B. between`).
- **Dạng câu:** Part 5 — Giới từ thời gian (`between A and B`).
- **Dịch nghĩa:** Bệnh nhân đã đăng ký có thể đến lấy đơn thuốc đã gia hạn tại quầy phát thuốc chính từ 8:30 sáng đến 4:00 chiều mỗi thứ Bảy.
- **Giải thích đáp án đúng:** Phía sau chỗ trống có cấu trúc nối 2 mốc thời gian bằng **`and`** (`8:30 A.M. and 4:00 P.M.`). Giới từ duy nhất đi cặp cố định với `and` là **`between ... and ...`**.
- **Loại trừ phương án nhiễu:**
  - **(A) `during`:** chỉ đi trước một **danh từ/cụm danh từ chỉ khoảng thời gian hoặc sự kiện** (`during business hours / during the meeting`), không bao giờ đi với `A and B`.
  - **(B) `from`:** phải đi cặp với **`to / until / through`** (`from 8:30 A.M. to 4:00 P.M.`), không đi với `and`.
  - **(D) `until`:** chỉ đi trước **1 mốc thời điểm kết thúc duy nhất** (`until 4:00 P.M.`), không đi với 2 mốc nối bởi `and`.
- **Bẫy / Mẹo ghi nhớ:** Nhìn 2 từ ngay sau chỗ trống: thấy **`[Mốc 1] and [Mốc 2]`** → chốt ngay **`between`**; thấy **`[Mốc 1] to [Mốc 2]`** → chốt **`from`**!

#### 11. `SR_DUE_08` — Đáp án đúng: **(C) precise**
- **Liên kết lỗi gốc:** `A3_Q107` (Quang chọn danh từ `D. concision` sau `must be`, đáp án đúng `A. concise`).
- **Dạng câu:** Part 5 — Từ loại (Word form: `be + Adj`).
- **Dịch nghĩa:** Vì các kiểm toán viên dược phẩm kiểm tra mọi hồ sơ lô hàng, tất cả các số đo nhiệt độ ghi vào sổ nhật ký đều phải chính xác.
- **Giải thích đáp án đúng:** Chỗ trống đứng ngay sau động từ liên kết **`must be`** ở cuối câu để mô tả tính chất của chủ ngữ `all temperature measurements`, nên bắt buộc phải là **tính từ** → **`precise`** (chính xác).
- **Loại trừ phương án nhiễu:**
  - **(A) `precision`:** danh từ (độ chính xác, đuôi `-ion` — đúng cùng kiểu bẫy với `concision` ở `A3_Q107`!), không đứng sau `must be` để miêu tả đặc điểm số đo.
  - **(B) `precisely`:** trạng từ (`-ly`), không làm bổ ngữ tính từ sau động từ liên kết `be`.
  - **(D) `preciseness`:** danh từ (tính chính xác, đuôi `-ness`), sai từ loại.
- **Bẫy / Mẹo ghi nhớ:** Nhớ quy tắc vàng #2: sau **`be / remain / become / seem`** (không có V3/V-ing phía sau) → luôn chọn **TÍNH TỪ**, tuyệt đối né đuôi danh từ `-ion / -ness`!

#### 12. `SR_DUE_09` — Đáp án đúng: **(A) only**
- **Liên kết lỗi gốc:** `A3_Q108` (Quang chọn `B. soon`, đáp án đúng `D. only`).
- **Dạng câu:** Part 5 — Trạng từ nhấn mạnh thời gian (`only + mốc quá khứ`).
- **Dịch nghĩa:** Harborview Coworking chỉ mới mở chi nhánh trung tâm thành phố vào tháng Chín vừa qua, vậy mà toàn bộ 40 văn phòng riêng đã được cho thuê hết.
- **Giải thích đáp án đúng:** Hai vế có quan hệ tương phản mạnh (`opened ... last September, **yet** ... have **already** been leased`). Trạng từ **`only`** (tương đương `just` — "chỉ mới") đứng trước cụm thời gian quá khứ `last September` để nhấn mạnh mốc thời gian mới đây nhưng đã đạt kết quả vượt mong đợi.
- **Loại trừ phương án nhiễu:**
  - **(B) `soon`:** mang nghĩa "sắp tới / chẳng bao lâu nữa" (hướng về tương lai hoặc `soon after`), không đứng trực tiếp trước mốc quá khứ `last September`.
  - **(C) `yet`:** khi làm trạng từ chỉ dùng ở cuối câu phủ định/nghi vấn (`not yet`), không đứng trước `last September`.
  - **(D) `much`:** dùng nhấn mạnh so sánh hơn (`much faster`) hoặc danh từ không đếm được, không bổ nghĩa cho `last September`.
- **Bẫy / Mẹo ghi nhớ:** Cặp tín hiệu ăn điểm cực nhanh: vế 1 có mốc quá khứ gần (`last month / three months ago`) + vế 2 có **`but/yet ... already`** → chọn **`only`** hoặc **`just`** (`A3_Q108`, `A18_Q108`)!

#### 13. `SR_DUE_10` — Đáp án đúng: **(D) innovative**
- **Liên kết lỗi gốc:** `A3_Q111` (Quang chọn động từ `B. activate` trong `take an ___ role`, đáp án đúng `C. active`).
- **Dạng câu:** Part 5 — Từ loại (Word form: `an + Adj + N`, đuôi `-ive` vs V `-ate`).
- **Dịch nghĩa:** Để giảm rác thải bao bì mà không làm tăng chi phí đơn vị, trưởng nhóm thiết kế đã thúc giục các kỹ sư áp dụng một phương pháp tiếp cận sáng tạo trong khâu tìm nguồn vật liệu.
- **Giải thích đáp án đúng:** Chỗ trống nằm kẹp giữa mạo từ **`an`** và danh từ **`approach`** (`an + _____ + N`), đây là vị trí vàng số 1 của **tính từ** → **`innovative`** (đuôi `-ive`: sáng tạo, đổi mới).
- **Loại trừ phương án nhiễu:**
  - **(A) `innovate`:** động từ (đổi mới, đuôi `-ate` — đúng bẫy y hệt `activate` ở `A3_Q111`!), không đứng giữa mạo từ `an` và danh từ `approach`.
  - **(B) `innovation`:** danh từ (sự đổi mới, đuôi `-tion`), sai từ loại khi cần tính từ bổ nghĩa cho `approach`.
  - **(C) `innovatively`:** trạng từ (`-ly`), không bổ nghĩa trực tiếp cho danh từ.
- **Bẫy / Mẹo ghi nhớ:** Cẩn thận đuôi **`-ate`** (`activate, innovate, evaluate`) thường là **ĐỘNG TỪ**; khi thấy khung `a/an/the + _____ + N`, hãy tìm ngay đuôi tính từ **`-ive`** (`active, innovative`)!

#### 14. `SR_DUE_11` — Đáp án đúng: **(B) delaying**
- **Liên kết lỗi gốc:** `A3_Q116` (Quang chọn `B. distracts` sau `risk`, đáp án đúng `D. distracting`).
- **Dạng câu:** Part 5 — Dạng động từ (`risk + V-ing`).
- **Dịch nghĩa:** Các nhà xuất khẩu bỏ sót mã thuế quan hài hòa trong tờ khai hải quan sẽ đối mặt với nguy cơ làm chậm quá trình thông quan của toàn bộ lô hàng.
- **Giải thích đáp án đúng:** Động từ chính của mệnh đề là **`risk`** (chủ ngữ số nhiều `Exporters ... risk`). **`risk`** thuộc nhóm động từ bắt buộc theo sau bởi **danh động từ (`V-ing`)** → **`risk delaying`** (lại có tân ngữ trực tiếp `the clearance...` theo sau nên càng khẳng định phải là `V-ing`).
- **Loại trừ phương án nhiễu:**
  - **(A) `delay`:** động từ nguyên mẫu (không đi sau `risk`); nếu hiểu là danh từ số ít thì không có mạo từ và không thể nhận tân ngữ trực tiếp `the clearance` mà thiếu giới từ `in`.
  - **(C) `delayed`:** quá khứ/phân từ 2, không theo sau động từ `risk`.
  - **(D) `delays`:** động từ chia ngôi 3 số ít (sai hoàn toàn sau động từ chính `risk`!) hoặc danh từ số nhiều (không nhận trực tiếp tân ngữ `the clearance`).
- **Bẫy / Mẹo ghi nhớ:** Học thuộc nhóm động từ TOEIC hay bẫy + **`V-ing`**: **`risk / avoid / consider / delay / postpone / recommend / finish + V-ing`**!

#### 15. `SR_DUE_12` — Đáp án đúng: **(A) The fact that**
- **Liên kết lỗi gốc:** `A3_Q118` (Quang chọn `B. Because of`, đáp án đúng `C. The fact that`).
- **Dạng câu:** Part 5 — Cấu trúc câu: Mệnh đề danh ngữ làm chủ ngữ (`The fact that + S + V1 + V2`).
- **Dịch nghĩa:** Việc các sự cố hỏng hóc thiết bị đã giảm 40% trong quý này khẳng định rằng lịch bảo trì phòng ngừa đang phát huy hiệu quả.
- **Giải thích đáp án đúng:** Đếm số động từ chia thì trong câu: có **2 động từ chia thì** (`fell` và `confirms`) nhưng **không có dấu phẩy** hay chủ ngữ riêng đứng trước `confirms`. Do đó, toàn bộ cụm `[_____ equipment breakdowns fell by forty percent this quarter]` phải đóng vai trò **chủ ngữ số ít** của động từ `confirms` → chỉ **`The fact that`** biến một mệnh đề hoàn chỉnh thành mệnh đề danh ngữ làm chủ ngữ!
- **Loại trừ phương án nhiễu:**
  - **(B) `Because of`:** là giới từ, chỉ đi với **cụm danh từ** (không đi với mệnh đề có động từ `fell`), hơn nữa tạo cụm trạng ngữ khiến `confirms` bị mất chủ ngữ.
  - **(C) `Even though`:** là liên từ tạo mệnh đề trạng ngữ nhượng bộ (cần có dấu phẩy + chủ ngữ riêng cho vế 2), khiến `confirms` không có chủ ngữ.
  - **(D) `As a result`:** là cụm trạng từ nối (đứng độc lập trước dấu phẩy), không thể ghép trực tiếp trước mệnh đề làm chủ ngữ cho `confirms`.
- **Bẫy / Mẹo ghi nhớ:** Gặp câu có **2 động từ chia thì liên tiếp không có dấu phẩy ở giữa** (`_____ S1 + V1 + V2(số ít)`), hãy kiểm tra ngay **`The fact that`** (hoặc **`That`**)!

#### 16. `SR_DUE_13` — Đáp án đúng: **(B) Despite**
- **Liên kết lỗi gốc:** `A3_Q123` (Quang chọn `A. Although`, đáp án đúng `D. Despite`).
- **Dạng câu:** Part 5 — Phân biệt Giới từ vs Liên từ nhượng bộ (`Despite + NP` vs `Although + S+V`).
- **Dịch nghĩa:** Mặc cho tình trạng thiếu hụt nguồn cung nghiêm trọng trên khắp châu Âu, nhà máy lắp ráp vẫn hoàn thành mọi mục tiêu giao hàng cho khách trong tháng Ba.
- **Giải thích đáp án đúng:** Phía sau chỗ trống đến dấu phẩy là `the severe supply shortage across Europe` — đây là một **cụm danh từ** (HOÀN TOÀN KHÔNG CÓ ĐỘNG TỪ CHIA THÌ), và vế sau có chữ `still` báo hiệu ý tương phản/nhượng bộ → cần **giới từ nhượng bộ** **`Despite`** (= `In spite of`).
- **Loại trừ phương án nhiễu:**
  - **(A) `Although`:** là liên từ, bắt buộc theo sau bởi một **mệnh đề đầy đủ (`S + V`)** — sai cấu trúc trước cụm danh từ!
  - **(C) `Nevertheless`:** là trạng từ nối (= "tuy nhiên"), đứng đầu câu sau dấu chấm hoặc dấu chấm phẩy và có dấu phẩy ngay sau nó, không quản lý cụm danh từ đứng sau.
  - **(D) `Whereas`:** là liên từ đối lập ("trong khi mà"), bắt buộc đi với mệnh đề đầy đủ `S + V`.
- **Bẫy / Mẹo ghi nhớ:** Quy tắc 2 giây cực nhạy: nhìn từ chỗ trống đến dấu phẩy — **không thấy động từ chia thì** → gạch ngay `Although / Even though / Whereas`, chọn **`Despite / In spite of`**!

#### 17. `SR_DUE_14` — Đáp án đúng: **(D) protective**
- **Liên kết lỗi gốc:** `A3_Q124` (Quang chọn trạng từ `B. decisively` trong `several ___ measures`, đáp án đúng `A. decisive`).
- **Dạng câu:** Part 5 — Từ loại (Word form: `several + Adj + N`, tránh chọn trạng từ `-ly`).
- **Dịch nghĩa:** Sau đợt thanh tra an toàn hằng năm, giám sát viên nhà máy đã triển khai một số hướng dẫn bảo hộ cho các nhân viên vận hành máy móc nhiệt độ cao.
- **Giải thích đáp án đúng:** Chỗ trống đứng giữa lượng từ **`several`** (một số) và danh từ số nhiều **`guidelines`** (`several + _____ + N`), nên bắt buộc cần **tính từ** để bổ nghĩa cho danh từ → **`protective`** (đuôi `-ive`: mang tính bảo vệ/bảo hộ).
- **Loại trừ phương án nhiễu:**
  - **(A) `protect`:** động từ nguyên mẫu (bảo vệ), không đứng trước danh từ để làm định ngữ.
  - **(B) `protects`:** động từ chia ngôi 3 số ít, sai hoàn toàn vị trí trong cụm danh từ.
  - **(C) `protectively`:** trạng từ (`-ly` — đúng bẫy y hệt `decisively` ở `A3_Q124`!), trạng từ không bao giờ bổ nghĩa trực tiếp cho danh từ `guidelines`.
- **Bẫy / Mẹo ghi nhớ:** Gặp **`several / many / various / numerous + _____ + Danh từ số nhiều`** → 100% chọn **TÍNH TỪ**, tuyệt đối không chọn trạng từ `-ly`!

---

### PHẦN 3 — 7 CÂU BIẾN THỂ PHÒNG TÁI PHẠM (KHO CŨ PART 2 & PART 7)

#### 18. `SR_HIST_01` (Part 2) — Đáp án đúng: **(C)**
- **Liên kết lỗi kho cũ:** `A23_Q8` (`★★` kho cũ — sai lặp cùng 1 đáp án `C→C` vì dính bẫy lặp từ `desk`).
- **Dạng câu:** Part 2 — Câu hỏi `WHO` + Bẫy lặp từ nguyên văn.
- **Transcript & Dịch nghĩa:**
  - **Prompt:** *Who's covering the reception counter during lunch today?* (Hôm nay ai trực quầy lễ tân vào giờ ăn trưa thế?)
  - **(A)** *You can leave the brochure on the counter.* (Bạn có thể để tờ rơi ở trên quầy.)
  - **(B)** *Around twelve-thirty, right after the meeting.* (Khoảng 12 giờ rưỡi, ngay sau cuộc họp.)
  - **(C)** *Devon from human resources volunteered.* (Devon bên phòng nhân sự đã xung phong trực.)
- **Giải thích đáp án đúng:** Câu hỏi bắt đầu bằng **`Who`** (hỏi người). Phương án **(C)** đưa ra trực tiếp tên người + phòng ban (`Devon from human resources`) và trả lời đúng hành động thay trực (`volunteered`).
- **Loại trừ phương án nhiễu:**
  - **(A):** Bẫy **lặp từ nguyên văn (`counter`)** — giống hệt bẫy `desk → desk` từng khiến bạn sai 2 lần ở `A23_Q8`!
  - **(B):** Bẫy **lệch từ để hỏi** — bị từ `during lunch` đánh lạc hướng nên trả lời giờ giấc (`WHEN`) thay vì trả lời người (`WHO`).
- **Bẫy / Mẹo ghi nhớ:** Nghe rõ **1 chữ đầu tiên** của câu hỏi (`WHO`). Đáp án nào lặp lại danh từ cuối câu hỏi (`counter`) thường là mồi nhử!

#### 19. `SR_HIST_02` (Part 2) — Đáp án đúng: **(B)**
- **Liên kết lỗi kho cũ:** `A23_Q9` (`★★` kho cũ — sai 2 lần `B→C` ở câu hỏi lựa chọn `together or separately` → `working alone`).
- **Dạng câu:** Part 2 — Câu hỏi lựa chọn (`OR`) trả lời bằng từ đồng nghĩa (Paraphrase).
- **Transcript & Dịch nghĩa:**
  - **Prompt:** *Would you rather review the quarterly slides individually or as a group?* (Bạn muốn xem lại các slide báo cáo quý một mình hay theo nhóm hơn?)
  - **(A)** *Before Thursday afternoon, if possible.* (Trước chiều thứ Năm, nếu có thể.)
  - **(B)** *Actually, I'd prefer going through them on my own.* (Thực ra tôi thích tự xem qua chúng một mình hơn.)
  - **(C)** *Let's update the quarterly budget figures.* (Hãy cập nhật số liệu ngân sách quý đi.)
- **Giải thích đáp án đúng:** Câu hỏi đưa ra 2 lựa chọn (`individually` **or** `as a group`). Phương án **(B)** chọn vế 1 nhưng **diễn đạt lại (paraphrase)** cực chuẩn: `review` → `going through`, `individually` → **`on my own`**!
- **Loại trừ phương án nhiễu:**
  - **(A):** Bẫy trả lời mốc thời gian (`WHEN`), lệch hoàn toàn câu hỏi lựa chọn (giống phương án `Before next Friday` từng đánh lừa bạn ở `A23_Q9`).
  - **(C):** Bẫy lặp từ **`quarterly`** kết hợp từ liên tưởng gần (`budget figures`).
- **Bẫy / Mẹo ghi nhớ:** Câu hỏi lựa chọn **`A or B`** trong đề TOEIC rất hay đổi từ sang đồng nghĩa (`individually/separately` ↔ `alone / on my own`; `rather` ↔ `prefer`). Không bao giờ chọn đáp án `Yes/No` hoặc mốc thời gian rời rạc!

#### 20. `SR_HIST_03` (Part 7) — Đáp án đúng: **(A) It is intended for newly hired analysts.**
- **Liên kết lỗi kho cũ:** `A21_Q147` (`★★` kho cũ — sai lặp `A→A` do dính bẫy tên diễn giả và bỏ qua đối tượng nhận thư).
- **Dạng câu:** Part 7 — Suy luận (Inference) đối tượng mục tiêu từ Email nội bộ.
- **Dịch nghĩa câu hỏi & dẫn chứng:** *Điều gì được chỉ ra về buổi hội thảo?* — Email gửi tới `All Junior Staff`, lời chào **`Dear First-Year Analysts`** và câu 2 nêu rõ: *"This full-day training session is provided at no cost to all **first-year analysts** at Veridian Bank"* (= dành cho các chuyên viên phân tích năm nhất / mới vào nghề).
- **Giải thích đáp án đúng:** **`newly hired analysts`** là cách paraphrase chính xác cho **`first-year analysts`** và **`Junior Staff`**.
- **Loại trừ phương án nhiễu:**
  - **(B) `Marcus Bennett will deliver the opening remarks`:** Bẫy **thông tin đã bị thay đổi** — đoạn 2 viết ông ta *vốn được mời ban đầu* nhưng *do trùng lịch đã bị thay thế bởi Nadia Okafor* (`he has been replaced by...`). Đây chính là bẫy tên diễn giả từng làm bạn mất điểm 2 lần ở `A21_Q147`!
  - **(C) `Participants must pay a reduced registration fee`:** Sai trái nghĩa — bài viết nêu rõ `provided at no cost` (hoàn toàn miễn phí).
  - **(D) `It takes place twice every year`:** Không có thông tin — bài chỉ ghi tên `Spring Financial Modeling Workshop`, không hề đề cập tổ chức mấy lần một năm.
- **Bẫy / Mẹo ghi nhớ:** Trong Email thông báo sự kiện, luôn soi kỹ **3 vị trí vàng**: dòng **`To:` / lời chào (`Dear...`)**, cụm **`free / at no cost`**, và các từ đổi chiều như **`originally ... replaced by`**!

#### 21. `SR_HIST_04` (Part 7) — Đáp án đúng: **(D) On March 14**
- **Liên kết lỗi kho cũ:** `A21_Q148` (`★★` kho cũ — sai lặp `D→D` vì chọn ngày diễn ra sự kiện thay vì cộng ngày ra hạn đóng đăng ký).
- **Dạng câu:** Part 7 — Chi tiết (Detail) có phép cộng thời gian.
- **Dịch nghĩa câu hỏi & dẫn chứng:** *Khi nào đăng ký cho hội thảo sẽ đóng lại?* — Đầu email ghi **`Date: March 4`**; câu đầu tiên viết: **`Only ten days remain until registration closes`**.
- **Giải thích đáp án đúng:** Phép tính cực kỳ rõ ràng: `March 4 + 10 ngày = March 14` → chọn **(D) On March 14**.
- **Loại trừ phương án nhiễu:**
  - **(A) `On March 4`:** Là ngày **gửi email**, không phải ngày hết hạn đăng ký.
  - **(B) `On March 10`:** Bẫy lấy nguyên con số `ten` trong `ten days` ghép thành ngày mùng 10!
  - **(C) `On March 26`:** Là ngày **diễn ra hội thảo** (`will be held on March 26`), chính là loại bẫy từng khiến bạn chọn sai 2 lần ở `A21_Q148`!
- **Bẫy / Mẹo ghi nhớ:** Gặp câu hỏi `When will registration close / offer end?`, tuyệt đối **không chọn vội ngày đầu tiên đập vào mắt** — hãy luôn kiểm tra dòng **`Date:` trên đầu email** xem có cần cộng thêm `one week (+7)` hay `ten days (+10)` không!

#### 22. `SR_HIST_05` (Part 7) — Đáp án đúng: **(B) At the second-floor security desk**
- **Liên kết lỗi kho cũ:** `A21_Q149` (`★★` kho cũ — sai 2 lần `B→A` do nhầm vị trí của người gửi tin nhắn đầu tiên với người đang đi tìm đồ).
- **Dạng câu:** Part 7 — Suy luận vị trí trong chuỗi tin nhắn (Text Message Chain).
- **Dịch nghĩa câu hỏi & dẫn chứng:** *Lúc 10:21 sáng, anh Vargas nhiều khả năng đang ở đâu?*
  - 10:12: Hannah đang ở sảnh tầng trệt (`ground-floor lobby`) nhờ Leo ra **quầy an ninh tầng 2** (`security desk on the second floor`) kiểm tra phôi thẻ trống.
  - 10:14: Leo nhắn *"walking over there right now"* (đang đi sang đó ngay đây).
  - 10:21: Leo nhắn *"there are no blank holders left **here**. I just called the print room, and they're bringing a box up to me..."* (ở **đây** hết phôi thẻ rồi, tôi vừa gọi phòng in và họ đang mang hộp lên cho tôi).
- **Giải thích đáp án đúng:** Từ quy chiếu **`here`** lúc 10:21 chỉ chính nơi Leo vừa đi tới (`the second-floor security desk`), cộng thêm chi tiết phòng in mang hộp lên (`bringing a box up to me`) xác nhận Leo vẫn đang đứng tại quầy an ninh tầng 2 → **(B)**.
- **Loại trừ phương án nhiễu:**
  - **(A) `In the ground-floor lobby`:** Là vị trí của **Hannah**, không phải của Leo (đúng lỗi nhầm người ở `A21_Q149`!).
  - **(C) `In the print room`:** Leo chỉ **gọi điện** cho phòng in (`called the print room`), anh không ở trong phòng in.
  - **(D) `In the auditors' conference room`:** Không có phòng họp nào được nhắc tới trong đoạn chat.
- **Bẫy / Mẹo ghi nhớ:** Với chuỗi tin nhắn hỏi `Where is [X]?`, luôn kẻ nhanh lộ trình theo mốc thời gian cho **đúng tên người được hỏi**, và đặc biệt chú ý các từ chỉ vị trí **`there / here / up to me`**!

#### 23. `SR_HIST_06` (Part 7) — Đáp án đúng: **(C) A flower shop**
- **Liên kết lỗi kho cũ:** `A21_Q153` (kho cũ P7 Inference — suy luận loại hình cửa hàng từ bảng vật tư đặt mua trong Order Confirmation).
- **Dạng câu:** Part 7 — Suy luận (Inference) loại hình doanh nghiệp từ danh mục hàng hóa.
- **Dịch nghĩa câu hỏi & dẫn chứng:** *Cô Morales nhiều khả năng đang điều hành loại hình doanh nghiệp nào?* — Bảng đơn hàng gồm: `Floral stem-cutting shears` (kéo cắt cành hoa), `Wet foam bouquet bricks` (xốp ẩm cắm bó hoa), `Waterproof ribbon rolls` (cuộn ruy-băng chống thấm), `Clear glass cylinder vases` (bình thủy tinh cắm hoa).
- **Giải thích đáp án đúng:** Toàn bộ 4 mặt hàng đều là vật tư chuyên dụng hàng ngày của một **cửa hàng hoa tươi** (`a flower shop` / florist) → **(C)**.
- **Loại trừ phương án nhiễu:**
  - **(A) `A glassware factory`:** Bẫy bám lẻ 1 từ `glass` trong `glass cylinder vases`; nhà máy sản xuất thủy tinh sẽ không đi mua lẻ 12 chiếc bình cùng xốp cắm hoa và kéo cắt cành.
  - **(B) `A tailoring studio`:** Bẫy liên tưởng từ `shears` (kéo) và `ribbon` (ruy-băng), nhưng bài ghi rõ `Floral stem-cutting shears` và `bouquet bricks`.
  - **(D) `A courier agency`:** Bẫy bám cụm `Express Courier: $18.00` — đây là phí giao hàng của đơn đặt, không phải ngành nghề của khách mua.
- **Bẫy / Mẹo ghi nhớ:** Khi câu hỏi suy luận loại hình doanh nghiệp dựa trên hóa đơn/đơn hàng, **tổng hợp cả 3–4 dòng mặt hàng** chứ không bám vào 1 từ đơn lẻ (như `glass` hay `courier`)!

#### 24. `SR_HIST_07` (Part 7) — Đáp án đúng: **(D) It may eventually be used as a cultural or historical venue.**
- **Liên kết lỗi kho cũ:** `A20_Q155` & `A20_Q157` (kho cũ P7 — bẫy đảo chủ thể đề xuất phá dỡ vs bảo tồn & bẫy đọc ngược chi tiết gây quỹ).
- **Dạng câu:** Part 7 — Suy luận & Chi tiết (Article / Local News Brief).
- **Dịch nghĩa câu hỏi & dẫn chứng:** *Điều gì được chỉ ra về Ga tàu lịch sử Oakridge?* — Câu cuối nêu: *"Council members will meet next month to decide whether the restored depot will serve as a **regional history museum** or a **community arts center**."*
- **Giải thích đáp án đúng:** **`may eventually be used as a cultural or historical venue`** paraphrase hoàn hảo cho `decide whether ... will serve as a regional history museum [historical] or a community arts center [cultural]` → **(D)**.
- **Loại trừ phương án nhiễu:**
  - **(A) `Apex Retail Properties plans to convert it into an arts center`:** Bẫy **đảo chủ thể** — Apex muốn *thay thế nó bằng nhà để xe nhiều tầng* (`replacing it with a multilevel parking garage`), chính hội đồng thành phố mới xem xét biến thành trung tâm nghệ thuật!
  - **(B) `Restoration funding is still short of its initial target`:** Bẫy **đọc ngược nghĩa** — bài viết nói rõ chiến dịch quyên góp trực tuyến *đã vượt qua mục tiêu $150,000* (`has already surpassed its $150,000 restoration goal`), trái ngược hoàn toàn với `still short of`!
  - **(C) `City officials have already finalized its future tenant`:** Sai thì & trạng thái — hội đồng *tháng sau mới họp để quyết định* (`will meet next month to decide`), chưa hề chốt.
- **Bẫy / Mẹo ghi nhớ:** Khi đọc bài báo ngắn Part 7 có 2 phe đối lập (nhà phát triển dự án vs cộng đồng/chính quyền), hãy gạch nhanh **Ai muốn làm gì** và kiểm tra kỹ các từ đảo nghĩa như **`surpassed` ≠ `short of`**, **`will meet to decide` ≠ `already finalized`**!

---

## III. Lệnh cập nhật SR sẵn sàng chạy (`sr_engine.py log`)

> **Hướng dẫn chuẩn:** Chỉ chạy lệnh bên dưới **SAU KHI** bạn đã tự làm xong `sr_review_pack_exercises.md` và chấm điểm xong. Thay `--result correct` thành `--result wrong` cho bất kỳ câu nào bạn vẫn làm sai!

### 1. Cập nhật lỗi tái phạm `★★` `A1_Q112` (Bắt buộc có cờ `--sister`!)
- Nếu bạn đúng **3/3 câu** Phần 1 (`SR_SIS_A1Q112_01..03`) → chạy lệnh này để tắt cờ `needs_sister_question` và nâng bậc SR cho `A1_Q112`:
```bash
python3 /home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py log \
  --log /home/quang/toeic_study/toeic_plan/error_log.json \
  --id A1_Q112 --result correct --sister --date 2026-12-24
```
- Nếu bạn sai **≥ 1 câu** ở Phần 1 → chạy lệnh ghi nhận sai (giữ nguyên cờ `needs_sister_question=true` và tăng mức cảnh báo `★★★`):
```bash
python3 /home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py log \
  --log /home/quang/toeic_study/toeic_plan/error_log.json \
  --id A1_Q112 --result wrong --sister --date 2026-12-24
```

### 2. Cập nhật 14 câu SR đến hạn ngày `2026-12-24` (Phần 2: `SR_DUE_01` → `SR_DUE_14`)
*(Ví dụ mẫu khi làm đúng — đổi `correct` thành `wrong` ở dòng ID nào bạn làm sai tương ứng!)*
```bash
LOG=/home/quang/toeic_study/toeic_plan/error_log.json
SR=/home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py

python3 $SR log --log $LOG --id A1_Q104 --result correct --sister --date 2026-12-24  # SR_DUE_01
python3 $SR log --log $LOG --id A1_Q120 --result correct --sister --date 2026-12-24  # SR_DUE_02
python3 $SR log --log $LOG --id A1_Q125 --result correct --sister --date 2026-12-24  # SR_DUE_03
python3 $SR log --log $LOG --id A1_Q126 --result correct --sister --date 2026-12-24  # SR_DUE_04
python3 $SR log --log $LOG --id A1_Q127 --result correct --sister --date 2026-12-24  # SR_DUE_05
python3 $SR log --log $LOG --id A3_Q103 --result correct --sister --date 2026-12-24  # SR_DUE_06
python3 $SR log --log $LOG --id A3_Q105 --result correct --sister --date 2026-12-24  # SR_DUE_07
python3 $SR log --log $LOG --id A3_Q107 --result correct --sister --date 2026-12-24  # SR_DUE_08
python3 $SR log --log $LOG --id A3_Q108 --result correct --sister --date 2026-12-24  # SR_DUE_09
python3 $SR log --log $LOG --id A3_Q111 --result correct --sister --date 2026-12-24  # SR_DUE_10
python3 $SR log --log $LOG --id A3_Q116 --result correct --sister --date 2026-12-24  # SR_DUE_11
python3 $SR log --log $LOG --id A3_Q118 --result correct --sister --date 2026-12-24  # SR_DUE_12
python3 $SR log --log $LOG --id A3_Q123 --result correct --sister --date 2026-12-24  # SR_DUE_13
python3 $SR log --log $LOG --id A3_Q124 --result correct --sister --date 2026-12-24  # SR_DUE_14
```

### 3. Ghi chú về Phần 3 (`SR_HIST_01..07` — Kho lưu trữ cũ `2024–2025`)
- 7 lỗi kho cũ này hiện đang ở trạng thái **lưu trữ (`active: false`)** để không làm nhiễu trọng số 2026.
- Nếu bạn làm **đúng**, **không cần** chạy `log` để tránh đưa lại kho cũ vào hàng đợi 2026.
- Nếu bạn làm **sai** câu nào ở Phần 3, hãy nạp chính mã biến thể `SR_HIST_0x` thành một lỗi mới trong hệ thống SR (ví dụ nếu sai `SR_HIST_04`):
```bash
python3 /home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py log \
  --log /home/quang/toeic_study/toeic_plan/error_log.json \
  --id SR_HIST_04 --result wrong --date 2026-12-24 --part "Part 7" \
  --dang-cau "Tìm thông tin chi tiết (Detail)" --cause "bẫy" \
  --chosen "C" --answer "D" --de-bai "Workshop registration deadline arithmetic (March 4 + 10 days = March 14)"
```

### 4. Kiểm chứng lại bảng điều khiển sau khi cập nhật
```bash
python3 /home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py summary --log /home/quang/toeic_study/toeic_plan/error_log.json --date 2026-12-24
```
