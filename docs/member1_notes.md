# Ghi chú bàn giao Báo cáo — Thành viên 1 (Core Architecture & Testnet API)

> **Lưu ý cho Thành viên 5:** Tài liệu này tuân thủ quy định của Lab 2 (**không chèn mã nguồn**). Bạn có thể trực tiếp tích hợp nội dung bên dưới vào các mục *Project Structure*, *Design & Implementation Remarks*, *System Operation*, *Challenges Encountered* và *Lessons Learned* trong `Report.pdf`.

---

## 1. Kiến trúc và Cấu trúc Dự án (Project Structure & Design Remarks)

Hệ thống được thiết kế theo mô hình **phân tầng mô-đun (layered modular architecture)** nhằm tách biệt rõ tầng hạ tầng mạng, tầng tiện ích giao dịch, tầng nghiệp vụ kịch bản Bitcoin Script (Task 1 & Task 2) và tầng giao diện dòng lệnh (CLI):

1. **Tầng cấu hình & khởi tạo mạng (`config.py`):**
   - Quản lý tập trung thông số của hai mạng thử nghiệm công khai là **Bitcoin Testnet4** (mặc định) và **Bitcoin Testnet3** (hỗ trợ chuyển đổi linh hoạt qua biến môi trường hoặc tham số dòng lệnh).
   - Kích hoạt chế độ mạng Testnet cho thư viện mật mã ngay khi khởi chạy để đảm bảo địa chỉ sinh ra mang đúng tiền tố Testnet (`m`/`n` cho P2PKH, `2` cho P2SH) và ngăn ngừa nhầm lẫn với mạng chính (Mainnet).
   - Tích hợp cơ chế tự động định vị thư viện OpenSSL trên hệ điều hành Windows để mọi thành viên chạy được ngay sau khi cài đặt gói phụ thuộc.

2. **Tầng giao tiếp mạng Testnet (`testnet_api.py`):**
   - Thay vì yêu cầu cài đặt nút mạng đầy đủ (Bitcoin Core Full Node) tốn hàng chục gigabyte lưu trữ, hệ thống giao tiếp với mạng Testnet thông qua giao diện lập trình REST chuẩn **Esplora** (sử dụng máy chủ `mempool.space` và máy chủ dự phòng `blockstream.info` cho Testnet3).
   - Cung cấp đầy đủ các tác vụ mạng cần thiết: kiểm tra chiều cao khối hiện tại, truy vấn danh sách đầu ra chưa tiêu (UTXO), tính số dư đã xác nhận và chưa xác nhận, lấy mức phí khuyến nghị theo đơn vị sat/vB, và phát sóng (broadcast) giao dịch đã ký lên mạng.
   - Hỗ trợ cơ chế tự động chuyển sang máy chủ dự phòng khi gặp lỗi kết nối hoặc lỗi phía máy chủ (HTTP 5xx/429), nhưng lập tức trả về thông báo gốc từ nút Bitcoin nếu giao dịch vi phạm quy tắc đồng thuận (HTTP 400) để lập trình viên dễ dàng gỡ lỗi.

3. **Tầng tiện ích giao dịch & quản lý ví (`tx_helpers.py`, `wallet_utils.py`):**
   - Hiện thực hóa các hàm tạo đầu vào/đầu ra giao dịch vốn chỉ được nêu ở mức mã giả trong đề bài, đồng thời tự động hóa các bước dễ gây sai sót như đảo thứ tự byte của mã giao dịch (`txid`), kiểm tra tính hợp lệ của địa chỉ Testnet, ước lượng kích thước ảo (vB) để tính phí miner, và tự động xử lý đầu ra tiền thối (change output) theo ngưỡng bụi (dust threshold = 546 satoshis).
   - Lưu trữ khóa bí mật và kịch bản quy đổi (redeem script) dưới dạng tệp JSON cục bộ trong thư mục được loại trừ khỏi Git nhằm tránh thất lạc khóa sau khi nhận tBTC từ Faucet và ngăn rò rỉ khóa lên kho lưu trữ chung.

4. **Tầng điều phối & hợp đồng giao diện (`main.py`, `task1_p2pkh.py`, `task2_multisig.py`):**
   - Cung cấp giao diện dòng lệnh (CLI) thống nhất hỗ trợ cả tham số dòng lệnh trực tiếp và trình đơn tương tác cho buổi demo.
   - Định nghĩa rõ ràng hợp đồng giao diện (tên hàm, tham số đầu vào, cấu trúc kết quả trả về) giữa Thành viên 1 với Thành viên 2 (P2PKH), Thành viên 3 (Multisig 2-of-2) và Thành viên 4 (Kiểm thử kịch bản), cho phép cả nhóm làm việc song song trên các nhánh Git độc lập.

---

## 2. Khó khăn kỹ thuật gặp phải & Cách giải quyết (Challenges & Solutions)

1. **Lỗi nạp thư viện OpenSSL của `python-bitcoinlib` trên Windows + Python 3.13:**
   - *Khó khăn:* Thư viện `python-bitcoinlib` tìm kiếm thư viện mật mã OpenSSL theo tên cũ (`ssl.35`, `ssl`, `libeay32`) thông qua cơ chế dò thư viện hệ thống của `ctypes`. Trên môi trường Windows cài đặt Python 3.13 hiện đại, các lệnh tìm kiếm này đều trả về rỗng khiến quá trình tạo khóa và ký ECDSA thất bại ngay khi khởi chạy.
   - *Giải pháp:* Qua khảo sát môi trường, nhận thấy tệp thư viện `libcrypto-3.dll` đi kèm sẵn trong bộ cài Python 3.13 (và `libcrypto-3-x64.dll` trong Git for Windows) vẫn xuất đầy đủ các hàm đường cong elliptic cần thiết (`EC_KEY_new_by_curve_name`, `ECDSA_sign`, `ECDSA_verify`). Nhóm đã xây dựng lớp khởi tạo tự động (bootstrap) trong tầng cấu hình để đăng ký thư mục DLL và ánh xạ đường dẫn hợp lệ trước khi nạp mô-đun khóa, giúp dự án chạy ổn định trên mọi máy thành viên mà không cần thao tác thủ công lên hệ điều hành.

2. **Chuyển dịch hệ sinh thái từ Testnet3 sang Testnet4 và tính ổn định của Faucet:**
   - *Khó khăn:* Nhiều vòi phát coin thử nghiệm (Faucet) của Testnet3 hiện đã ngừng hoạt động hoặc thường xuyên cạn nguồn, trong khi Testnet4 sử dụng chuỗi khối tách biệt hoàn toàn dù có cùng định dạng địa chỉ (`m`/`n` và `2...`).
   - *Giải pháp:* Thiết kế hệ thống hỗ trợ đồng thời cả Testnet4 (mặc định) và Testnet3 thông qua cấu hình tập trung, đồng thời tích hợp cơ chế dự phòng endpoint để đảm bảo quá trình tra cứu UTXO và phát sóng giao dịch không bị gián đoạn.

3. **Sự khác biệt thứ tự byte (Endianness) của mã giao dịch (`txid`) và ngưỡng bụi (Dust Threshold):**
   - *Khó khăn:* Mã `txid` hiển thị trên các trình khám phá chuỗi khối (như Mempool.space) được trình bày theo thứ tự big-endian, nhưng định dạng nhị phân trong đầu vào giao dịch Bitcoin yêu cầu thứ tự little-endian. Ngoài ra, nếu phần tiền thối nhỏ hơn 546 satoshis, nút mạng sẽ từ chối giao dịch do vi phạm chính sách chống bụi (dust policy).
   - *Giải pháp:* Đóng gói toàn bộ logic chuyển đổi thứ tự byte, kiểm tra tính hợp lệ của địa chỉ Testnet và xử lý ngưỡng bụi vào tầng tiện ích dùng chung, giúp các mô-đun P2PKH và Multisig tránh hoàn toàn lỗi định dạng khi phát sóng giao dịch thật.

---

## 3. Bài học rút ra (Lessons Learned)

- **Thiết kế hợp đồng giao diện sớm giúp tăng tốc làm việc nhóm:** Việc chốt cấu trúc dữ liệu (UTXO, định dạng kết quả ví, cấu trúc hàm ký/phát sóng) ngay từ giai đoạn đầu giúp 5 thành viên có thể phát triển và kiểm thử độc lập song song mà không xảy ra xung đột mã nguồn.
- **Tầm quan trọng của kiểm thử tự động cục bộ trước khi giao dịch trên mạng thật:** Xây dựng bộ kiểm thử đơn vị giả lập HTTP (mocking) kết hợp xác thực mật mã cục bộ giúp phát hiện sớm các lỗi định dạng, lỗi thiếu phí hoặc lỗi phân giải thư viện mà không làm lãng phí tBTC trên Testnet.
- **Hiểu sâu cách Bitcoin quản lý UTXO và phí giao dịch:** Thực hành trực tiếp giúp nắm vững bản chất mô hình UTXO (phí giao dịch là phần chênh lệch ngầm giữa tổng đầu vào và tổng đầu ra, không có trường phí tường minh trong giao dịch thô) và vai trò của các tiêu chuẩn định dạng địa chỉ giữa Mainnet và Testnet.
