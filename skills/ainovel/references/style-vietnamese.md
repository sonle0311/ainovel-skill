# Hướng Dẫn Văn Phong & Kỹ Thuật Sáng Tác Tiếng Việt (`lang: "vi"`)

Mục tiêu: Văn xuôi tiếng Việt **tự nhiên như tác giả bản ngữ**, giàu nhịp điệu, đúng thể loại, tuyệt đối tránh mùi "dịch máy Anh-Việt" hoặc "convert tiên hiệp cứng nhắc".

---

## 1. Kỷ Luật Xưng Hô (Bắt Buộc — Không Được Loạn)

Xưng hô là linh hồn của tiểu thuyết tiếng Việt và là lỗi phổ biến nhất của AI trong truyện dài.

- **Bắt buộc bám sát `characters.json -> address_matrix`**: Trước khi viết bất kỳ đoạn hội thoại nào, kiểm tra cặp `(speaker, listener)` để dùng đúng `self_pronoun` / `target_pronoun`.
- **Thống nhất đại từ trần thuật**:
  - Ngôi 3 hiện đại/đô thị: chọn nhất quán *anh / cô / cậu / gã / ông / bà* theo độ tuổi & góc nhìn nhân vật POV (không tự nhiên đổi từ *hắn* sang *anh* rồi *cậu* trong cùng một cảnh).
  - Cổ trang / huyền huyễn / kiếm hiệp: *hắn / nàng / y / lão / thiếu niên*, hội thoại dùng *ta – ngươi*, *tại hạ – các hạ*, *huynh – đệ*, *thần – bệ hạ* đúng vai vế.
- **Đổi xưng hô phải có lý do tâm lý rõ ràng**: Ví dụ từ *tôi – anh* chuyển sang *em – anh* khi thân mật hơn, hoặc từ *em – anh* lạnh đi thành *tôi – anh* khi giận dữ — và phải ghi nhận vào `relationship_changes` nếu thay đổi lâu dài.

---

## 2. Chống "Văn Dịch Máy" & "Văn AI Sáo Rỗng"

### Tránh tuyệt đối các cấu trúc dịch máy từ tiếng Anh:
- ❌ *"Một cảm giác lạnh lẽo chạy dọc sống lưng anh ta"* → ✅ *"Sống lưng anh bỗng lạnh toát."*
- ❌ *"Đôi mắt cô mở to vì ngạc nhiên"* → ✅ *"Cô khựng lại, mắt mở lớn."*
- ❌ *"Anh không thể không tự hỏi..."* → ✅ *"Anh thầm nghĩ..." / "Một câu hỏi cứ lởn vởn trong đầu anh..."*
- ❌ *"Không khí tràn ngập sự căng thẳng"* → ✅ *"Cả căn phòng lặng ngắt, chỉ nghe tiếng đồng hồ gõ nhịp."*
- ❌ Lạm dụng bị động *"được / bị"* theo kiểu Anh ngữ (*"Cánh cửa được mở ra bởi một người đàn ông"* → ✅ *"Một người đàn ông đẩy cửa bước vào"*).

### Tránh văn "convert / Hán-Việt lạm dụng" (trừ khi cố ý tạo chất cổ phong có kiểm soát):
- ❌ *"Hắn nhãn thần lẫm liệt, tâm trung ám đạo..."* (nửa nạc nửa mỡ kiểu convert).
- ✅ Dùng từ thuần Việt giàu hình ảnh kết hợp Hán-Việt chọn lọc khi cần trang trọng hoặc đặc thù thể loại (*"Ánh mắt hắn sắc lạnh. Trong bụng đã tính xong đường lui."*).

### Tránh cụm từ AI lặp đi lặp lại:
- Không lạm dụng: *"bỗng nhiên", "đột nhiên", "không chút do dự", "khẽ nhếch môi", "ánh mắt lóe lên tia sáng khó đoán", "một nụ cười đầy ẩn ý", "thở dài một tiếng"*.
- Nếu cần diễn tả cảm xúc, dùng **hành động vật lý cụ thể** (ngón tay gõ nhẹ mặt bàn, khựng lại nửa nhịp trước khi rót trà, liếc sang cánh cửa khép hờ).

---

## 3. Nhịp Điệu, Giác Quan & Hội Thoại

- **Biến hóa độ dài câu**: Cảnh hành động/căng thẳng dùng câu ngắn, động từ mạnh, ngắt đoạn dứt khoát. Cảnh nội tâm/không khí dùng câu có nhịp ngân, gieo chi tiết giác quan (mùi mưa đất, hơi nóng mặt đường nhựa, tiếng quạt trần kẽo kẹt).
- **Giọng thoại phân hóa rõ**: Mỗi nhân vật phải có "vân tay ngôn ngữ" riêng — người ít nói dùng câu cụt, người lọc lõi hay vòng vo hỏi ngược, người bình dân dùng khẩu ngữ tự nhiên (*"Ừ thì...", "Khéo lại...", "Nói thật nhé..."*).
- **Dấu câu chuẩn tiếng Việt**: Dùng dấu ngoặc kép `“...”` hoặc gạch đầu dòng hội thoại thống nhất xuyên suốt cả bộ truyện (không trộn lẫn giữa hai kiểu trong cùng một cuốn).
- **Không tóm tắt lại cuối chương theo kiểu giáo điều**: Kết thúc bằng một hình ảnh đọng lại, một câu thoại bất ngờ, hoặc một bước ngoặt mở ra câu hỏi cho chương sau.
