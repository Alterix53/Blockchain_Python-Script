# Blockchain Lab 2 — Bitcoin Script (P2PKH & 2-of-2 Multisig P2SH)

Dự án thực hành ngôn ngữ kịch bản **Bitcoin Script** trên mạng **Bitcoin Testnet** (mặc định **Testnet3** qua `blockstream.info`, hỗ trợ dự phòng & chuyển sang **Testnet4** qua `mempool.space`), sử dụng thư viện `python-bitcoinlib` và REST API chuẩn Esplora.

---

## 1. Cấu trúc dự án

```text
Code/
├── config.py             # (TV 1) Bootstrap OpenSSL trên Windows, SelectParams('testnet'), cấu hình Testnet3/Testnet4
├── testnet_api.py        # (TV 1) REST API Client: lấy UTXO, balance, phí, chi tiết tx, broadcast_tx
├── wallet_utils.py       # (TV 1) Lưu/tải ví JSON an toàn (wallets/), đổi đơn vị sat/BTC, kiểm tra địa chỉ Testnet
├── tx_helpers.py         # (TV 1: tx_to_hex | TV 2: create_txin/txout | TV 3 & 4: tính phí & tiền thối)
├── task1_p2pkh.py        # (TV 2) Tạo ví P2PKH, ký SIGHASH_ALL và chi tiêu UTXO P2PKH
├── task2_multisig.py     # (TV 3 & TV 4) Tạo ví Multisig 2-of-2 (P2SH), ký 2 khóa + OP_0 và chi tiêu UTXO
├── main.py               # (TV 1) CLI thống nhất (subcommands + menu tương tác)
├── tests/
│   ├── test_core_api.py     # (TV 1) Unit tests cho Core, Helpers, API Client và CLI
│   ├── test_scripts.py      # (TV 5) Offline VerifyScript tests (P2PKH & Multisig 2-of-2)
│   ├── test_task2_setup.py  # (TV 3) Unit tests cho tạo ví Multisig 2-of-2, kiểm chứng & tính phí
│   └── test_task2_spend.py  # (TV 4) Unit tests cho ký & chi tiêu Multisig 2-of-2
├── docs/
│   ├── member1_notes.md     # (TV 1) Ghi chú báo cáo phần Core Architecture & Testnet API
│   ├── member2_notes.md     # (TV 2) Ghi chú báo cáo phần Task 1 (P2PKH)
│   ├── member3_notes.md     # (TV 3) Ghi chú báo cáo phần Task 2A (Multisig Setup & Funding)
│   ├── member4_notes.md     # (TV 4) Ghi chú báo cáo phần Task 2B (Multisig Spend & Verify)
│   └── task2_handover.json  # Dữ liệu bàn giao công khai (không chứa private key) của Task 2
├── requirements.txt
├── pytest.ini
├── .env.example
└── .gitignore
```

---

## 2. Cài đặt môi trường

Yêu cầu **Python 3.10+** (đã kiểm chứng trên **Windows + Python 3.13**; `config.py` tự động nạp `libcrypto` OpenSSL cho `python-bitcoinlib` mà không cần copy DLL thủ công).

### Windows (PowerShell)
```powershell
cd Code
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # (Tùy chọn) Chỉnh sửa BITCOIN_NETWORK nếu muốn đổi sang testnet4
```

### macOS / Linux
```bash
cd Code
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

---

## 3. Danh sách các lệnh có thể sử dụng (CLI `main.py`)

> **Tùy chọn toàn cục:** Mọi lệnh đều hỗ trợ `--network {testnet3,testnet4}` (mặc định `testnet3`) và `-h` / `--help` để xem hướng dẫn tham số.
> *(Lưu ý: nếu nhà mạng chặn `mempool.space`, hãy bật Cloudflare WARP/VPN khi dùng `--network testnet4`.)*

### Bảng tóm tắt lệnh

| Lệnh | Trạng thái | Công dụng |
| :--- | :---: | :--- |
| `python main.py` | ✅ Sẵn sàng | Mở menu tương tác (chọn mục `0`–`7`) |
| `python main.py status` | ✅ Sẵn sàng | Kiểm tra kết nối Testnet, chiều cao block, phí khuyến nghị & link Faucet |
| `python main.py utxos <addr> [--confirmed-only]` | ✅ Sẵn sàng | Tra cứu số dư (`confirmed`/`unconfirmed`) và danh sách UTXO của địa chỉ |
| `python main.py tx <txid>` | ✅ Sẵn sàng | Xem chi tiết giao dịch (trạng thái, size/weight, phí, số input/output, script) |
| `python main.py broadcast <raw_tx_hex>` | ✅ Sẵn sàng | Phát sóng (broadcast) chuỗi giao dịch đã ký lên mạng Testnet |
| `python main.py wallets` | ✅ Sẵn sàng | Liệt kê các tệp ví JSON đã lưu trong `wallets/` |
| `python main.py task1 generate / spend` | ✅ Sẵn sàng | Tạo ví P2PKH và chi tiêu UTXO P2PKH |
| `python main.py task2 generate / spend` | ✅ Sẵn sàng | Tạo ví Multisig 2-of-2 P2SH và chi tiêu UTXO Multisig |

### Ví dụ câu lệnh chi tiết

#### 3.1. Chế độ menu tương tác & trợ giúp
```powershell
# Mở menu tương tác (mặc định testnet3)
python main.py

# Mở menu tương tác trên testnet4
python main.py --network testnet4

# Xem danh sách lệnh và tham số hỗ trợ
python main.py --help
python main.py task1 spend --help
python main.py task2 spend --help
```

#### 3.2. Các lệnh tra cứu & thao tác mạng (đã chạy hoàn chỉnh)
```powershell
# Kiểm tra kết nối Testnet3 (mặc định), chiều cao block, phí khuyến nghị & link Faucet
python main.py status

# Chuyển sang kiểm tra Testnet4
python main.py --network testnet4 status

# Tra cứu số dư và toàn bộ UTXO (cả confirmed lẫn unconfirmed) của một địa chỉ
python main.py utxos <testnet_address>

# Chỉ hiển thị các UTXO đã được xác nhận trong block
python main.py utxos <testnet_address> --confirmed-only

# Xem chi tiết một giao dịch theo TXID (64 ký tự hex)
python main.py tx <txid>

# Phát sóng một chuỗi raw transaction hex đã ký lên mạng
python main.py broadcast <raw_tx_hex>

# Liệt kê các ví đã lưu trong thư mục wallets/
python main.py wallets
```

#### 3.3. Tạo nhanh ví nhận tBTC từ Faucet (khi Task 1 chưa hoàn thiện)
```powershell
python -c "import os; from config import init_bitcoin_network; from wallet_utils import save_wallet_data; init_bitcoin_network(); from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress; pk = CBitcoinSecret.from_secret_bytes(os.urandom(32)); addr = P2PKHBitcoinAddress.from_pubkey(pk.pub); path = save_wallet_data('faucet_wallet', {'private_key_wif': str(pk), 'public_key_hex': pk.pub.hex(), 'address': str(addr), 'script_pubkey_hex': addr.to_scriptPubKey().hex()}); print('Address:', addr); print('Saved to:', path)"
```

#### 3.4. Lệnh Task 1 — P2PKH (`task1_p2pkh.py`)
```powershell
# Tạo ví P2PKH mới và lưu vào wallets/task1_p2pkh.json
python main.py task1 generate --name task1_p2pkh

# Chi tiêu UTXO P2PKH bằng ví đã lưu (--fee và --change-address là tùy chọn)
python main.py task1 spend --wallet task1_p2pkh --txid <txid> --vout 0 --utxo-value 10000 --to <dest_addr> --amount 8000

# Hoặc chỉ định rõ phí, địa chỉ nhận tiền thối và truyền trực tiếp WIF private key
python main.py task1 spend --private-key <wif_key> --txid <txid> --vout 0 --utxo-value 10000 --to <dest_addr> --amount 8000 --fee 500 --change-address <change_addr>
```

#### 3.5. Lệnh Task 2 — 2-of-2 Multisig P2SH (`task2_multisig.py`)
```powershell
# Tạo ví Multisig 2-of-2 P2SH mới và lưu vào wallets/task2_multisig.json
python main.py task2 generate --name task2_multisig

# Chi tiêu UTXO Multisig bằng ví đã lưu (--fee và --change-address là tùy chọn)
python main.py task2 spend --wallet task2_multisig --txid <txid> --vout 0 --utxo-value 8000 --to <dest_addr> --amount 6000

# Hoặc truyền trực tiếp 2 khóa WIF và redeemScript hex
python main.py task2 spend --private-key1 <wif_1> --private-key2 <wif_2> --redeem-script <redeem_hex> --txid <txid> --vout 0 --utxo-value 8000 --to <dest_addr> --amount 6000 --fee 700 --change-address <change_addr>
```

---

## 4. Chạy kiểm thử tự động (`pytest`)

```powershell
# Từ trong thư mục Code/ — chạy toàn bộ test suite
.\.venv\Scripts\python.exe -m pytest -v

# Hoặc khi đã kích hoạt .venv
pytest -v

# Chạy riêng từng nhóm test
pytest tests/test_core_api.py -v    # Tests tầng Core, Helpers, API Client & CLI (TV 1)
pytest tests/test_scripts.py -v     # Tests VerifyScript offline cho P2PKH & Multisig (TV 5)
```

---

## 5. Phân công & Hợp đồng giao diện (Interface Contract)

### Phân công công việc & viết báo cáo (`Report.pdf`)
> **Quy tắc chung:** Mỗi thành viên **tự viết phần báo cáo cho nội dung mình thực hiện** (mô tả thiết kế, luồng hoạt động, khó khăn gặp phải, bài học rút ra; **không chèn mã nguồn** vào `Report.pdf` theo quy định Lab 2).

| Thành viên | Nhánh Git | Phạm vi Code phụ trách | Phần Báo cáo tự viết |
| :--- | :--- | :--- | :--- |
| **TV 1** | `main` | Core (`config.py`, `testnet_api.py`, `wallet_utils.py`, `tx_helpers.py: tx_to_hex`, `main.py` khung CLI + `status`/`utxos`/`broadcast`/`wallets`, `tests/test_core_api.py`) | Kiến trúc hệ thống, Testnet API, bảo mật ví & khung CLI (`docs/member1_notes.md`) |
| **TV 2** | `feat/task1-p2pkh` | `tx_helpers.py` (`create_txin`, `create_txout`), `task1_p2pkh.py`, `main.py` (`cmd_task1`) | Nguyên lý & quy trình tạo input/output, tạo ví, ký `SIGHASH_ALL` và chi tiêu P2PKH |
| **TV 3 & TV 4** | `feat/task2-multisig` | `tx_helpers.py` (`estimate_tx_vbytes`, `calculate_fee`, `build_outputs_with_change`), `task2_multisig.py`, `main.py` (`cmd_task2`) | Nguyên lý P2SH 2-of-2 Multisig, ước lượng phí/tiền thối chống dust, `redeemScript`, xử lý `OP_0` cho `OP_CHECKMULTISIG` |
| **TV 5** | `feat/script-tests` | `tests/test_scripts.py` (6 kịch bản `VerifyScript` offline), `main.py` (`cmd_tx`) | Kiểm thử `VerifyScript`, tra cứu & phân tích giao dịch on-chain, tổng hợp & rà soát `Report.pdf` |

- **Tuyệt đối không commit** thư mục `wallets/` hoặc file `.env` (đã được chặn trong `.gitignore`).

### Hàm dùng chung từ Thành viên 1
| Module | Hàm / Lớp chính | Công dụng |
| :--- | :--- | :--- |
| `config.py` | `init_bitcoin_network(network=None)` | Bootstrap OpenSSL, gọi `SelectParams('testnet')`, trả về `NetworkConfig` |
| `tx_helpers.py` | `create_txin(txid, output_index)` | Tạo `CMutableTxIn` (tự động đảo `txid` sang little-endian `lx`) |
| `tx_helpers.py` | `create_txout(amount_sats, destination_address)` | Tạo `CMutableTxOut` kèm kiểm tra địa chỉ Testnet |
| `tx_helpers.py` | `calculate_fee(...)`, `build_outputs_with_change(...)` | Tính phí giao dịch và tự động thêm output tiền thối vượt ngưỡng dust (`546 sats`) |
| `wallet_utils.py` | `save_wallet_data(name, data)`, `load_wallet_data(name)` | Lưu/đọc private key & redeem script ra `wallets/<name>.json` |
| `testnet_api.py` | `TestnetAPIClient`, `get_utxos(...)`, `broadcast_tx(tx)` | Tra cứu UTXO/số dư và broadcast giao dịch lên Testnet3/Testnet4 |

### Trạng thái hoàn thiện theo thành viên
- **TV 1:** ✅ Core (`config.py`, `testnet_api.py`, `wallet_utils.py`, `tx_helpers.py: tx_to_hex`, `main.py`, `tests/test_core_api.py`).
- **TV 2:** ✅ `create_txin`, `create_txout` (`tx_helpers.py`); `generate_p2pkh_wallet`, `create_signed_p2pkh_tx`, `spend_p2pkh_funds` (`task1_p2pkh.py`); `cmd_task1` (`main.py`).
- **TV 3 & TV 4:** ✅ `estimate_tx_vbytes`, `calculate_fee`, `build_outputs_with_change` (`tx_helpers.py`); `generate_multisig_2of2_wallet`, `create_signed_multisig_tx`, `spend_multisig_funds` (`task2_multisig.py`); `cmd_task2` (`main.py`); `tests/test_task2_setup.py`, `tests/test_task2_spend.py`.
- **TV 5:** ✅ `cmd_tx` (`main.py`); 6 kịch bản `VerifyScript` offline cho P2PKH & Multisig 2-of-2 (`tests/test_scripts.py`).
