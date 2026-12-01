# Ghi chú Báo cáo — Thành viên 4 (Task 2, phần B)

> Em phụ trách ký và chi tiêu UTXO của ví P2SH multisig 2-of-2, tích hợp lệnh chi tiêu và kiểm thử offline.

---

## 1. Phạm vi công việc

Phần B tiếp nhận ví cục bộ và thông tin UTXO do Thành viên 3 bàn giao. Phần A cung cấp khóa công khai, redeem script, địa chỉ ví và outpoint. Tệp bàn giao chỉ chứa dữ liệu công khai. Hai khóa bí mật vẫn ở máy Thành viên 3.

## 2. Ý tưởng và nguyên lý hoạt động

P2SH khóa UTXO bằng HASH160 của redeem script. Khi chi tiêu, giao dịch công bố script gốc và hai chữ ký tương ứng với hai khóa công khai. Trình xác minh so HASH160 của script được cung cấp với hash đã khóa trong UTXO, sau đó chạy redeem script để xác minh hai chữ ký. [BIP 16 — Pay to Script Hash](https://bips.dev/16/)

## 3. Quy trình tạo và ký giao dịch

1. Giải mã hai WIF Testnet nén, kiểm tra giá trị khóa và dựng lại redeem script chuẩn từ hai khóa công khai theo đúng thứ tự. So sánh từng byte với redeem script được cung cấp.
2. Dựng input từ TXID và VOUT. Dùng các hàm chung để tính phí, dựng đầu ra nhận tiền và xử lý tiền thối. Nếu bỏ qua địa chỉ thối, tiền thối đủ ngưỡng quay về ví multisig nguồn.
3. Với phí tự động, dự toán hai đầu ra chỉ được dùng khi giữ được ít nhất 546 satoshi tiền thối. Nếu chỉ đủ cho một đầu ra, số dư còn lại được tính vào phí. Với phí chỉ định, tiền thối dưới 546 satoshi cũng được gộp vào phí.
4. Tính digest trên giao dịch đã dựng, ký ECDSA bằng mỗi khóa, gắn byte cờ vào từng chữ ký và đặt hai chữ ký theo thứ tự khóa công khai.

## 4. SignatureHash và SIGHASH_ALL

Đầu vào là P2SH legacy nên script dùng để tính digest là redeem script. Hai khóa ký cùng digest vì cùng xác thực một input với cùng chế độ SIGHASH_ALL. Chế độ này cam kết các input và toàn bộ output. Đổi số tiền hoặc địa chỉ của output làm chữ ký mất hiệu lực. Giá trị UTXO legacy được đối chiếu riêng khi tra cứu. [Bitcoin Developer Guide — Signature Hash Types](https://developer.bitcoin.org/devguide/transactions.html#signature-hash-types)

## 5. Cấu trúc scriptSig và vai trò của OP_0

Script mở khóa đẩy lần lượt phần tử rỗng, chữ ký thứ nhất, chữ ký thứ hai và redeem script. OP_CHECKMULTISIG có hành vi lịch sử lấy thêm một phần tử trên stack. OP_0 cung cấp phần tử rỗng cần thiết, đáp ứng quy tắc NULLDUMMY. [BIP 147 — Dummy stack element malleability](https://bips.dev/147/)

## 6. Xác minh Script

VerifyScript kiểm tra giao dịch đã ký với scriptPubKey P2SH suy ra từ redeem script. Các cờ P2SH, NULLDUMMY và CLEANSTACK kiểm tra việc thực thi redeem script, phần tử rỗng và stack cuối cùng. Việc chấp nhận vào mempool còn phụ thuộc trạng thái UTXO và chính sách của nút vào lúc gửi.

## 7. Quy trình broadcast

Hàm chi tiêu chọn endpoint theo mạng được chỉ định. Nó tra cứu giao dịch trước để so giá trị và locking script, rồi tra danh sách UTXO của địa chỉ nguồn để xác nhận đúng outpoint còn chưa chi tiêu. Sau khi ký và kiểm chứng cục bộ, hàm chuyển giao dịch thành raw hex, gửi qua API hiện có và trả TXID, raw hex cùng liên kết Explorer. Lỗi truy vấn hoặc lỗi broadcast được chuyển lên CLI. Một giao dịch khác có thể chi tiêu UTXO giữa hai thời điểm tra cứu và gửi. [Esplora HTTP API](https://github.com/Blockstream/esplora/blob/master/API.md)

## 8. Tích hợp CLI

Tham số --wallet nhận tên ví trong thư mục wallets và đọc hai WIF cùng redeem script. Nếu ví có thông tin địa chỉ hoặc khóa công khai, CLI kiểm tra tính nhất quán của metadata. CLI cũng nhận bộ ba --private-key1, --private-key2, --redeem-script khi được cung cấp đủ và riêng biệt với --wallet. Nên dùng tệp ví để WIF không xuất hiện trong lịch sử shell hoặc danh sách tiến trình.

## 9. Kết quả kiểm thử

| Lần chạy | Passed | Skipped |
| :--- | ---: | ---: |
| Baseline trước khi chỉnh sửa | 57 | 6 |
| Sau khi tích hợp Part B | 108 | 6 |

51 ca mới phủ ký, xác minh Script, dữ liệu đầu vào, phí và dust, kiểm tra UTXO, serialization, broadcast giả lập và CLI. Ví kiểm thử dùng khóa tạo riêng và tệp tạm. Sáu ca skip có từ baseline thuộc tệp kiểm thử của Thành viên 5. Trạng thái demo Testnet3 **Pending**. Chưa có TXID chi tiêu, block height xác nhận hoặc trạng thái giao dịch chi tiêu thực tế.

## 10. Khó khăn và cách giải quyết

- **Lỗi activate.** Python 3.12.3 và tệp activate có sẵn khi kiểm tra từ thư mục gốc của repo. Dùng trực tiếp trình thông dịch trong .venv để chạy pip và pytest.
- **Ranh giới tiền thối.** Với phần dư nằm giữa ngưỡng của hai mức phí dự toán, dùng phí một đầu ra có thể khiến helper tạo thêm output. Quy tắc chọn phí theo khả năng tạo tiền thối xử lý trường hợp này.
- **Trạng thái bàn giao có thể cũ.** Kiểm tra outpoint bằng dữ liệu API lúc chi tiêu. Trạng thái confirmed trong tệp bàn giao là ghi nhận của Part A.
- **Giới hạn của phần dùng chung.** Mô hình phí giả định output legacy 34 byte, trong khi output P2WSH dài 43 byte. Mức sat/vB thực tế có thể lệch dự toán với kiểu đầu ra này. Khi nhóm mở rộng mô hình phí, có thể lấy kích thước theo scriptPubKey thực tế. Client broadcast hiện chỉ kiểm tra độ dài TXID trả về. Có thể cải thiện bằng cách đối chiếu với TXID tính từ giao dịch đã ký.

## 11. Bài học kinh nghiệm

Xác minh đúng khóa và thứ tự ngay trước khi ký giúp phát hiện sai ví nhanh hơn. Kiểm thử script bị sửa giúp thấy rõ ràng chữ ký ràng buộc các output như thế nào. Phí được suy ra từ chênh lệch giữa đầu vào và đầu ra, nên test cần kiểm tra cả trường hợp có thối và gộp phần dư làm phí.

## 12. Hướng dẫn demo trên Testnet3

1. Cùng Thành viên 3 mở repo trên máy đang giữ ví gốc, kiểm tra tên tệp ví và đối chiếu địa chỉ với tệp bàn giao.
2. Chạy lệnh tra UTXO của repo với mạng testnet3 để đối chiếu TXID, VOUT và số tiền. Nếu không còn đúng outpoint 50.000 satoshi, dừng demo và kiểm tra giao dịch funding trên Explorer.
3. Thống nhất địa chỉ đích, số tiền, phí và nơi nhận tiền thối. Thành viên 3 chạy lệnh task2 spend với --network testnet3 và --wallet khi nhóm sẵn sàng gửi. Lệnh sẽ broadcast sau khi kiểm tra và ký.
4. Ghi lại TXID do API trả về rồi tra Explorer để lấy trạng thái và block height thực tế. Chỉ đưa thông tin công khai vào báo cáo. Giữ WIF và tệp ví trên máy đang lưu ví.

## 13. Tài liệu tham khảo

- [BIP 16 — Pay to Script Hash](https://bips.dev/16/)
- [BIP 147 — Dealing with dummy stack element malleability](https://bips.dev/147/)
- [Bitcoin Developer Guide — Transactions](https://developer.bitcoin.org/devguide/transactions.html)
- [Esplora HTTP API](https://github.com/Blockstream/esplora/blob/master/API.md)
