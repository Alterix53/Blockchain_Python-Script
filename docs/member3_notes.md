# Ghi chú Báo cáo — Thành viên 3 (Task 2, phần A)

> Task 2 được chia làm hai phần. Em làm phần A: tạo ví multisig 2-of-2, viết hàm tính phí và khóa tiền vào ví. Phần ký và tiêu tiền do Thành viên 4 làm. Ghi chú này không chèn mã nguồn.

---

## 1. Ý tưởng

Ở Task 1, ai giữ khóa bí mật thì người đó tiêu được tiền. Với multisig 2-of-2, muốn tiêu phải có đủ hai chữ ký từ hai khóa khác nhau. Có thể hình dung như một cái két hai ổ khóa: lộ một chìa thì chưa mất tiền, nhưng mất một chìa thì cũng không mở được nữa.

Điều kiện này được viết trong redeem script: `OP_2 <PubKey1> <PubKey2> OP_2 OP_CHECKMULTISIG`. Số 2 đầu là số chữ ký cần có, số 2 sau là số khóa công khai. Cả script dài 71 byte.

Lúc nhận tiền, blockchain không lưu 71 byte này mà chỉ lưu mã băm 20 byte của nó (HASH160). Kiểu này gọi là P2SH, địa chỉ testnet bắt đầu bằng số 2. Vì vậy nhìn vào giao dịch nạp tiền thì chưa biết đây là ví multisig. Đến lúc tiêu, redeem script mới lộ ra, các nút mạng băm lại để so với mã đã lưu rồi mới kiểm tra chữ ký.

---

## 2. Cách làm

**Tạo redeem script.** Hàm nhận hai khóa công khai, kiểm tra từng khóa có hợp lệ không rồi mới ghép lại. Hai khóa giống nhau bị từ chối, vì khi đó một người ký hai lần là đủ. Thứ tự hai khóa cũng quan trọng, đổi chỗ là ra địa chỉ khác.

**Tạo ví.** Chương trình sinh hai khóa bí mật, tạo script và địa chỉ, rồi tự kiểm tra xem tất cả có khớp nhau không trước khi lưu. Bước này cần thiết vì nếu nạp tiền vào địa chỉ không khớp khóa thì tiền kẹt luôn. Tên ví đã có thì báo lỗi chứ không ghi đè. Khóa bí mật không in ra màn hình để tránh lộ khi chụp ảnh.

**Tính phí.** Một input multisig nặng khoảng 260 byte, trong khi input P2PKH là 148 byte, vì phải chứa hai chữ ký và cả redeem script. Với mức 2 sat/vB, giao dịch một input hai output tốn 676 satoshi. Tiền thối dưới 546 satoshi thì gộp vào phí, vì output nhỏ quá sẽ không được các nút mạng chuyển tiếp.

**Bàn giao.** Để Thành viên 4 làm tiếp, em xuất một tệp chỉ có thông tin công khai: địa chỉ, redeem script, hai khóa công khai và khoản tiền đã khóa. Khóa bí mật vẫn ở máy em.

**Kiểm thử.** Phần này có 44 ca kiểm thử, chạy không cần mạng và không đụng tới ví thật. Tính cả dự án thì 57 ca đạt, 6 ca bỏ qua là phần của Thành viên 5.

---

## 3. Kết quả trên Testnet3

| Mục | Giá trị |
| :--- | :--- |
| Địa chỉ multisig | `2MyKgaeZAkt8Me3gpZNPuD23THWUkD2FS1q` |
| Giao dịch khóa tiền | `d24c788369db04401c6742440e9ef5602ad9bb7d2b8abbb79cddc85e9dc96569` |
| Số tiền đã khóa | 50.000 satoshi (output 0) |
| Xác nhận | block 5.394.381, ngày 30/11/2026 |
| Phí | 452 satoshi |

Tiền được xin từ faucet coinfaucet.eu về ví P2PKH của Task 1, sau đó chuyển từ ví này sang địa chỉ multisig. Lúc khóa chỉ cần chữ ký của ví P2PKH, hai khóa multisig đến khi tiêu mới dùng tới.

---

## 4. Khó khăn và cách giải quyết

**Máy chủ bị kẹt.** Máy chủ mặc định blockstream.info dừng ở block 5.379.951, trong khi mạng đã tới hơn 5.394.000. Nó vẫn trả lời bình thường nên chương trình không chuyển sang máy chủ dự phòng. Em so số block của hai máy chủ rồi đổi sang dùng mempool.space trước.

**Nguy cơ mất khóa.** Hàm lưu ví có sẵn ghi đè mà không hỏi, lại có một test cũ gọi thẳng lệnh tạo ví. Nếu để vậy thì chỉ cần chạy test là ví thật có thể bị thay khóa mới. Em sửa test đó trước rồi mới viết lệnh tạo ví, và chặn luôn việc tạo trùng tên.

**Con số 297.** Tài liệu ban đầu ghi input multisig nặng 297 vB. Cộng lại từng phần thì 297 là của 2-of-3, còn 2-of-2 chỉ 260. Dùng 297 vẫn chạy được nhưng trả dư phí.

**Gõ sai khóa làm chương trình dừng đột ngột.** Lỗi sai checksum của thư viện không nằm trong nhóm lỗi đang được bắt. Em bắt đúng loại lỗi đó và báo lại bằng một câu dễ hiểu.

**Nạp tiền xong thấy unconfirmed.** Số dư đã hiện nhưng chưa được xác nhận, lúc đầu em tưởng bị lỗi. Thật ra giao dịch đang chờ trong mempool, khoảng mười phút sau có block mới thì được xác nhận. Hàm tìm tiền vì vậy chỉ lấy khoản đã xác nhận.
