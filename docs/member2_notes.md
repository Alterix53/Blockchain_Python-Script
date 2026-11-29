# Ghi chú Báo cáo — Thành viên 2 (Task 1: Kịch bản P2PKH)

> **Lưu ý:** Tài liệu này là phần báo cáo của Thành viên 2 (phụ trách Task 1), tuân thủ quy định của Lab 2 (**không chèn mã nguồn**). Mỗi thành viên khác tự viết phần báo cáo tương ứng cho công việc mình thực hiện trước khi ghép vào `Report.pdf`.

---

## 1. Nguyên lý hoạt động của kịch bản P2PKH (Pay-to-Public-Key-Hash)

Kịch bản **P2PKH (Pay-to-Public-Key-Hash)** là dạng giao dịch tiêu chuẩn phổ biến nhất trong mạng lưới Bitcoin truyền thống, cho phép khóa một khoản tiền (UTXO) vào hàm băm của khóa công khai thay vì khóa công khai thô. Thiết kế này giúp rút ngắn kích thước khóa nhận tiền và bảo vệ khóa công khai thật (chỉ công khai lên mạng tại thời điểm chủ sở hữu chi tiêu UTXO).

1. **Cấu trúc kịch bản khóa (`scriptPubKey`):**
   - Kịch bản khóa gắn ở đầu ra giao dịch trước gồm chuỗi lệnh: `OP_DUP OP_HASH160 <PubKeyHash> OP_EQUALVERIFY OP_CHECKSIG` (độ dài chuẩn 25 byte đối với địa chỉ nén).
   - Trong đó, `<PubKeyHash>` là giá trị băm 20 byte (`HASH160 = RIPEMD160(SHA256(PublicKey))`), đồng thời chính là thành phần cốt lõi tạo nên địa chỉ Testnet dạng `m...` hoặc `n...`.

2. **Cấu trúc kịch bản mở khóa (`scriptSig`):**
   - Để chi tiêu UTXO P2PKH, người gửi phải cung cấp kịch bản mở khóa gồm hai dữ liệu đẩy lên ngăn xếp (stack): `<Signature + SIGHASH_ALL> <PublicKey>`.

3. **Luồng thực thi trên máy ảo ngăn xếp (Stack-based Execution):**
   - Nút mạng Bitcoin nối `scriptSig` vào trước `scriptPubKey` và thực thi lần lượt từ trái sang phải:
     1. Đẩy `<Signature + SIGHASH_ALL>` và `<PublicKey>` từ `scriptSig` lên đỉnh ngăn xếp.
     2. `OP_DUP` nhân bản khóa công khai ở đỉnh ngăn xếp.
     3. `OP_HASH160` tính giá trị băm `HASH160` của bản sao khóa công khai.
     4. Đẩy `<PubKeyHash>` (từ `scriptPubKey`) lên ngăn xếp.
     5. `OP_EQUALVERIFY` kiểm tra hai giá trị băm có trùng khớp hay không; nếu khác nhau, giao dịch lập tức bị từ chối.
     6. `OP_CHECKSIG` kiểm tra chữ ký ECDSA đối với thông điệp băm giao dịch (`SIGHASH_ALL`) bằng `<PublicKey>` còn lại trên ngăn xếp; nếu hợp lệ, kết quả trả về `TRUE` và UTXO được phép chi tiêu.

---

## 2. Thiết kế & Quy trình triển khai (Design & Workflow)

Phần triển khai của Thành viên 2 được tổ chức theo các mô-đun chức năng rõ ràng, bám sát hợp đồng giao diện do Thành viên 1 thiết lập:

1. **Tạo đầu vào và đầu ra giao dịch (`tx_helpers.py`):**
   - **Hàm tạo đầu vào (`create_txin`):** Tiếp nhận mã giao dịch (`txid`), chỉ số đầu ra (`output_index`) và giá trị `sequence` (mặc định `0xFFFFFFFF`). Hàm kiểm tra nghiêm ngặt `txid` phải là chuỗi thập lục phân đúng 64 ký tự, `output_index` và `sequence` là số nguyên không dấu 32 bit hợp lệ (loại trừ kiểu `bool`), sau đó đảo thứ tự byte từ dạng hiển thị big-endian sang thứ tự nội bộ little-endian thông qua `lx(...)` để tạo `CMutableTxIn`.
   - **Hàm tạo đầu ra (`create_txout`):** Kiểm tra số lượng satoshi là số nguyên dương và xác thực địa chỉ đích thuộc mạng Testnet (`is_valid_testnet_address`) nhằm ngăn ngừa nhầm lẫn với địa chỉ Mainnet, sau đó chuyển đổi địa chỉ sang `scriptPubKey` chuẩn để tạo `CMutableTxOut`.

2. **Khởi tạo ví P2PKH (`task1_p2pkh.py` — `generate_p2pkh_wallet`):**
   - Khởi tạo cấu hình mạng Testnet (`init_bitcoin_network`), sinh khóa bí mật ngẫu nhiên 32 byte bằng nguồn ngẫu nhiên an toàn của hệ điều hành (`os.urandom`), mã hóa dưới dạng Testnet WIF và suy xuất khóa công khai nén (33 byte).
   - Từ khóa công khai, hệ thống tạo địa chỉ P2PKH Testnet (`m...` hoặc `n...`) cùng `scriptPubKey` 25 byte tương ứng.
   - Khi có tên tệp lưu trữ (`save_name`), thông tin ví được lưu thành tệp JSON cục bộ thông qua `save_wallet_data` vào thư mục `wallets/` (đã được loại trừ khỏi Git).

3. **Xây dựng giao dịch, ký `SIGHASH_ALL` và kiểm chứng cục bộ (`task1_p2pkh.py` — `create_signed_p2pkh_tx`):**
   - **Kiểm tra dữ liệu đầu vào:** Giải mã khóa bí mật WIF Testnet (từ chối khóa sai định dạng hoặc khóa Mainnet), kiểm tra tính hợp lệ của số dư UTXO, số tiền cần gửi và địa chỉ nhận tiền thối (`change_address`, mặc định quay về chính địa chỉ nguồn).
   - **Ước lượng phí và xử lý tiền thối chống bụi:** Khi người dùng không chỉ định phí tường minh (`fee_sats`), hệ thống ước lượng kích thước giao dịch P2PKH chuẩn (10 vB phần đầu + 148 vB cho 1 đầu vào + 34 vB cho mỗi đầu ra) và đối chiếu phần dư với ngưỡng bụi `DUST_THRESHOLD_SATS = 546` satoshis. Nếu tiền thối đạt từ 546 satoshis trở lên sau khi trừ phí cho giao dịch 2 đầu ra, đầu ra tiền thối được tạo tự động; nếu phần dư nằm dưới ngưỡng bụi, phần tiền lẻ này được gộp vào phí thợ đào để tránh tạo đầu ra bụi bị mạng từ chối.
   - **Ký số `SIGHASH_ALL` và tự kiểm chứng:** Tạo giao dịch thô `CMutableTransaction`, tính giá trị băm cần ký bằng `SignatureHash(..., SIGHASH_ALL)` trên `scriptPubKey` của UTXO nguồn (cam kết toàn bộ đầu vào và tất cả đầu ra), ký ECDSA rồi ghép thêm 1 byte cờ `0x01` (`SIGHASH_ALL`) vào cuối chữ ký trước khi đóng gói vào `scriptSig`. Trước khi trả về, giao dịch được kiểm chứng cục bộ bằng `VerifyScript` với cờ `SCRIPT_VERIFY_P2SH` để bảo đảm hợp lệ 100% trước khi phát sóng.

4. **Phát sóng giao dịch & tích hợp CLI (`task1_p2pkh.py` — `spend_p2pkh_funds`, `main.py` — `cmd_task1`):**
   - Hàm `spend_p2pkh_funds` gọi quy trình tạo và ký giao dịch, tuần tự hóa giao dịch thành chuỗi hex (`tx_to_hex`), gửi lên mạng Testnet3/Testnet4 qua `TestnetAPIClient.broadcast_tx` và trả về `txid`, `raw_tx_hex` cùng liên kết Explorer công khai.
   - Trong giao diện dòng lệnh `main.py`, hàm `cmd_task1` điều phối hai lệnh con `task1 generate` (tạo ví mới) và `task1 spend` (hỗ trợ truyền khóa trực tiếp qua `--private-key` với độ ưu tiên cao hơn hoặc đọc từ tệp ví JSON qua `--wallet`), xuất kết quả dạng JSON và bắt lỗi xác thực/mạng rõ ràng với mã thoát phù hợp.

---

## 3. Khó khăn kỹ thuật gặp phải & Cách giải quyết (Challenges & Solutions)

1. **Khác biệt thứ tự byte của `txid` và kiểm soát chặt dữ liệu đầu vào trong Python:**
   - *Khó khăn:* Mã `txid` sao chép từ trình khám phá blockchain có thứ tự big-endian, trong khi cấu trúc `COutPoint` của Bitcoin yêu cầu thứ tự little-endian. Ngoài ra, trong Python kiểu `bool` kế thừa từ `int` (`isinstance(True, int)` trả về `True`), và hàm chuẩn `bytes.fromhex` tự động bỏ qua khoảng trắng bên trong chuỗi, dễ dẫn đến bỏ lọt lỗi nhập liệu nếu kiểm tra sơ sài.
   - *Giải pháp:* Sử dụng biểu thức chính quy chặt chẽ cho chuỗi 64 ký tự hex sau khi cắt khoảng trắng đầu/cuối, loại trừ tường minh kiểu `bool` ở mọi tham số số nguyên (`output_index`, `sequence`, `amount_sats`, `utxo_value`, `fee_sats`), và chuẩn hóa chuyển đổi `lx(txid)` tại tầng trợ giúp dùng chung `tx_helpers.py`.

2. **Xử lý vùng biên giữa giao dịch 1 đầu ra và 2 đầu ra khi tính phí tự động:**
   - *Khó khăn:* Giao dịch 1 đầu ra (192 vB) và giao dịch 2 đầu ra (226 vB) có mức phí khuyến nghị khác nhau. Nếu phần chênh lệch `utxo_value - amount_to_send` vừa đủ trả phí 1 đầu ra cộng ngưỡng bụi 546 satoshis nhưng chưa đủ trả phí 2 đầu ra cộng 546 satoshis, việc chọn máy móc mức phí 1 đầu ra sẽ vô tình sinh ra đầu ra tiền thối thứ 2, khiến giao dịch 2 đầu ra thực tế bị trả thiếu phí (tỉ lệ sat/vB thấp hơn cấu hình).
   - *Giải pháp:* Thiết kế quy tắc phân nhánh rõ ràng: chỉ tạo đầu ra tiền thối khi phần dư đạt tối thiểu `phí_2_đầu_ra + 546` satoshis; trong dải biên hẹp phía dưới ngưỡng đó (nhưng vẫn đạt ít nhất `phí_1_đầu_ra`), toàn bộ phần dư được gộp thành phí thợ đào cho giao dịch 1 đầu ra, vừa tránh lỗi bụi vừa bảo đảm không bao giờ trả thiếu phí.

3. **Phát triển song song trên nhiều nhánh Git khi các hàm tính phí thuộc sở hữu thành viên khác:**
   - *Khó khăn:* Theo phân công, hai hàm `calculate_fee` và `build_outputs_with_change` trong `tx_helpers.py` do Thành viên 3 & 4 phụ trách trên nhánh `feat/task2-multisig` và hiện vẫn đang ném `NotImplementedError`. Nếu sửa trực tiếp các hàm đó trên nhánh `feat/task1-p2pkh` sẽ gây xung đột (merge conflict) khi hợp nhất nhánh.
   - *Giải pháp:* Giữ nguyên phần khung của Thành viên 3 & 4 trong `tx_helpers.py` không chỉnh sửa; trong `task1_p2pkh.py`, xây dựng lớp bọc gọi `calculate_fee` và `build_outputs_with_change` trước và chỉ dùng logic dự phòng P2PKH khi bắt được `NotImplementedError`. Nhờ vậy Task 1 chạy hoàn chỉnh ngay lập tức mà vẫn tự động chuyển sang dùng hàm dùng chung khi Task 2 hợp nhất vào `main`.

4. **Đồng bộ kiểm thử CLI sau khi hoàn thiện `cmd_task1`:**
   - *Khó khăn:* Bộ kiểm thử `tests/test_core_api.py` ban đầu của Thành viên 1 kỳ vọng lệnh `task1 generate` trả về mã thoát `2` (trạng thái chờ). Khi `cmd_task1` đi vào hoạt động, lệnh này trả về mã `0` và nếu chạy trực tiếp trong kiểm thử sẽ tạo tệp thật vào thư mục `wallets/`.
   - *Giải pháp:* Cập nhật duy nhất ca kiểm thử stub tương ứng trong `tests/test_core_api.py` kết hợp giả lập (`patch`) hàm sinh ví để xác minh mã thoát `0` mà không ghi tệp rác vào `wallets/`.

---

## 4. Bài học rút ra (Lessons Learned)

- **Hiểu rõ bản chất mô hình ngăn xếp và cơ chế bảo vệ của `SIGHASH_ALL`:** Thực hành tự tay ghép `scriptSig`, tính `SignatureHash` với cờ `SIGHASH_ALL` và chạy `VerifyScript` giúp hiểu sâu cách Bitcoin bảo đảm chữ ký ràng buộc chặt chẽ với từng đầu vào lẫn danh sách đầu ra (mọi chỉnh sửa trái phép lên số tiền hoặc địa chỉ nhận đều làm hỏng chữ ký).
- **Tuân thủ quy tắc thực tế của mạng lưới ngay từ khâu xây dựng giao dịch:** Ngưỡng bụi 546 satoshis, phân biệt tiền tố mạng Testnet/Mainnet ở cả WIF lẫn địa chỉ, và chữ ký ECDSA chuẩn DER là những điều kiện tiên quyết để giao dịch được các nút Testnet chấp nhận vào mempool.
- **Tư duy phát triển độc lập nhưng sẵn sàng tích hợp:** Việc kiểm chứng mật mã cục bộ trước khi phát sóng giúp tránh lãng phí tBTC trên Testnet, đồng thời tôn trọng ranh giới sở hữu tệp và dùng cơ chế dự phòng sạch sẽ giúp các nhánh tính năng tiến triển song song mà không cản trở nhau.
