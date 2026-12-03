# Hướng Dẫn Thực Hành Chi Tiết — Blockchain Lab 2 (Bitcoin Script)

Tài liệu này hướng dẫn từng bước cách chạy trọn vẹn **Kịch bản 1 (P2PKH)**, **Kịch bản 2 (2-of-2 Multisig P2SH)** và **Kịch bản 3 (Kiểm thử `VerifyScript` ngoại tuyến)** bằng giao diện dòng lệnh `main.py` trên mạng **Bitcoin Testnet3** (mặc định).

> **Lưu ý chung:**
> - Tất cả các lệnh bên dưới được chạy từ thư mục `Code/`.
> - Để chuyển sang **Testnet4**, thêm `--network testnet4` ngay sau `main.py` (ví dụ: `python main.py --network testnet4 status`).
> - Không chia sẻ hoặc commit các tệp trong thư mục `wallets/` vì chúng chứa khóa bí mật (WIF).

---

## Phần 0: Chuẩn bị môi trường & kiểm tra mạng

### Bước 0.1 — Kích hoạt môi trường ảo Python
Mở PowerShell tại thư mục `Code/`:

```powershell
cd "e:\DISK_D\MDUY\Nam4\4.1 Blockchain\Lab2\Code"
..\.venv\Scripts\Activate.ps1
```

*(Nếu dùng `.venv` nằm trong `Code/`, thay bằng `.\.venv\Scripts\Activate.ps1`.)*

### Bước 0.2 — Kiểm tra kết nối Testnet & phí hiện tại
```powershell
python main.py status
```
Kết quả trả về chiều cao block hiện tại (`Tip Height`), mức phí khuyến nghị (`sat/vB`) và danh sách Faucet.

### Bước 0.3 — Kiểm tra các ví đã có sẵn
```powershell
python main.py wallets
```
Nếu đã có ví nguồn (ví dụ `faucet_wallet`), kiểm tra số dư và danh sách UTXO khả dụng:
```powershell
python main.py utxos <DIA_CHI_VI_NGUON>
```
> Nếu chưa có tBTC, hãy tạo ví ở **Bước 1.1** rồi lấy tBTC miễn phí từ một trong các Faucet hiển thị ở `python main.py status`.

---

## Kịch bản 1: Giao dịch P2PKH (Pay-to-Public-Key-Hash)

**Mục tiêu:** Tạo ví đơn chữ ký P2PKH (`m...`/`n...`), khóa tBTC vào địa chỉ đó, sau đó dùng khóa bí mật ký (`SIGHASH_ALL`) để mở khóa và chuyển tiền đi.

### Bước 1.1 — Tạo ví P2PKH mới
```powershell
python main.py task1 generate --name task1_p2pkh
```
Lệnh sẽ in ra JSON chứa `address` (bắt đầu bằng `m` hoặc `n`), `public_key_hex`, `script_pubkey_hex` và lưu tệp tại `wallets/task1_p2pkh.json`.

- Ghi lại địa chỉ vừa tạo là **`<ADDR_T1>`**.

### Bước 1.2 — Khóa (Lock) tBTC vào `<ADDR_T1>`
Chọn **1 trong 2 cách**:

- **Cách A (Nhận từ Faucet):** Dán `<ADDR_T1>` vào Faucet Testnet3 (ví dụ `https://coinfaucet.eu/en/btc-testnet/`) để nhận tBTC.
- **Cách B (Chuyển từ ví nguồn `faucet_wallet` có sẵn):**
  ```powershell
  python main.py task1 spend `
    --wallet faucet_wallet `
    --txid <TXID_NGUON> `
    --vout <VOUT_NGUON> `
    --utxo-value <GIA_TRI_SATS_NGUON> `
    --to <ADDR_T1> `
    --amount 50000
  ```
  → Ghi lại `txid` trả về là **`<TXID_LOCK_T1>`**.

### Bước 1.3 — Kiểm tra UTXO của `<ADDR_T1>`
```powershell
python main.py utxos <ADDR_T1>
```
Xác nhận đã thấy UTXO với `txid=<TXID_LOCK_T1>`, `vout` (thường là `0`) và `value` (ví dụ `50,000 sats`).

### Bước 1.4 — Mở khóa & chi tiêu (Spend) UTXO P2PKH
Chuyển tiền từ `task1_p2pkh` đến một địa chỉ đích `<ADDR_DICH>` (bạn có thể đặt `<ADDR_DICH>` chính là địa chỉ Multisig `<ADDR_T2>` của **Kịch bản 2** để vừa hoàn thành Task 1, vừa nạp tiền cho Task 2):

```powershell
python main.py task1 spend `
  --wallet task1_p2pkh `
  --txid <TXID_LOCK_T1> `
  --vout 0 `
  --utxo-value 50000 `
  --to <ADDR_DICH> `
  --amount 40000
```

> **Tham số tùy chọn:**
> - `--fee <sats>`: chỉ định phí thợ đào thủ công (nếu bỏ qua, chương trình tự tính theo kích thước giao dịch và ngưỡng dust `546 sats`).
> - `--change-address <addr>`: địa chỉ nhận tiền thối (mặc định quay về chính địa chỉ nguồn).
> - `--private-key <wif>`: truyền trực tiếp WIF thay vì `--wallet`.

→ Ghi lại `txid` trả về là **`<TXID_SPEND_T1>`** cùng `explorer_url`.

### Bước 1.5 — Kiểm tra & thu thập bằng chứng giao dịch Task 1
```powershell
python main.py tx <TXID_SPEND_T1>
```
**Điểm cần kiểm tra trong kết quả:**
- `Status`: `confirmed @ block ...` (sau khi có block mới) hoặc `unconfirmed (mempool)`.
- `Inputs [0] → scriptSig ASM`: gồm đúng 2 phần tử `<Signature + 0x01> <PublicKey 33 bytes>`.
- `Outputs`: gồm output gửi tới `<ADDR_DICH>` và output tiền thối (nếu phần dư `>= 546 sats`).

---

## Kịch bản 2: Giao dịch Multisig 2-of-2 (P2SH)

**Mục tiêu:** Tạo ví đa chữ ký 2-of-2 P2SH (`2...`) gồm 2 cặp khóa độc lập và `redeemScript`, khóa tBTC vào địa chỉ P2SH, sau đó ký bằng **cả 2 khóa** kèm phần tử rỗng `OP_0` để mở khóa và chi tiêu.

### Bước 2.1 — Tạo ví Multisig 2-of-2 P2SH
```powershell
python main.py task2 generate --name task2_multisig
```
Lệnh sẽ tạo 2 cặp khóa ngẫu nhiên, dựng `redeemScript` (`OP_2 <pk1> <pk2> OP_2 OP_CHECKMULTISIG`), tính địa chỉ P2SH (bắt đầu bằng `2...`) và lưu vào `wallets/task2_multisig.json`.

> **Bảo mật:** Để tránh lộ khóa khi chụp ảnh màn hình, `private_key1_wif` và `private_key2_wif` được hiển thị là `<hidden - see wallet_file>` trên terminal (nhưng đã lưu đầy đủ trong tệp JSON). Nếu đặt trùng `--name` với ví đã tồn tại, lệnh sẽ từ chối để tránh ghi đè làm mất khóa.

- Ghi lại địa chỉ vừa tạo là **`<ADDR_T2>`**.

### Bước 2.2 — Khóa (Lock) tBTC vào `<ADDR_T2>`
- Nếu ở **Bước 1.4** bạn đã đặt `--to <ADDR_T2>`, bạn đã có sẵn UTXO khóa trong `<ADDR_T2>` với `txid=<TXID_SPEND_T1>`, `vout=0`, `value=40000` sats.
- Nếu muốn nạp riêng từ `faucet_wallet`, chạy:
  ```powershell
  python main.py task1 spend `
    --wallet faucet_wallet `
    --txid <TXID_NGUON> `
    --vout <VOUT_NGUON> `
    --utxo-value <GIA_TRI_SATS_NGUON> `
    --to <ADDR_T2> `
    --amount 40000
  ```
  → Ghi lại `txid` là **`<TXID_LOCK_T2>`**.

### Bước 2.3 — Kiểm tra UTXO đang khóa tại `<ADDR_T2>`
```powershell
python main.py utxos <ADDR_T2>
```
Xác nhận UTXO đã xuất hiện với đúng `txid`, `vout`, `value`.

### Bước 2.4 — Mở khóa & chi tiêu (Spend) UTXO Multisig 2-of-2
Chương trình sẽ tự đối chiếu UTXO trên mạng, ký `SIGHASH_ALL` trên `redeemScript` bằng cả 2 khóa theo đúng thứ tự, đóng gói `scriptSig = [OP_0, sig1, sig2, redeemScript]`, xác thực cục bộ bằng `VerifyScript` (với cờ `P2SH`, `NULLDUMMY`, `CLEANSTACK`) rồi mới broadcast:

```powershell
python main.py task2 spend `
  --wallet task2_multisig `
  --txid <TXID_LOCK_T2> `
  --vout 0 `
  --utxo-value 40000 `
  --to <ADDR_NHAN_LAI> `
  --amount 30000
```

> **Tùy chọn truyền khóa tường minh** *(không khuyến khích nếu cần chụp màn hình)*:
> Thay `--wallet task2_multisig` bằng bộ ba `--private-key1 <wif1> --private-key2 <wif2> --redeem-script <hex>`.

→ Ghi lại `txid` trả về là **`<TXID_SPEND_T2>`** cùng `explorer_url`.

### Bước 2.5 — Kiểm tra & thu thập bằng chứng giao dịch Task 2
```powershell
python main.py tx <TXID_SPEND_T2>
```
**Điểm cần kiểm tra trong kết quả:**
- `Inputs [0] → scriptSig ASM`: bắt đầu bằng **`OP_0`** (khắc phục lỗi off-by-one của `OP_CHECKMULTISIG`), theo sau là **2 chữ ký DER** và **`redeemScript` 71 bytes**.
- `Inputs [0] → redeemScript`: hiển thị `OP_PUSHNUM_2 <pk1> <pk2> OP_PUSHNUM_2 OP_CHECKMULTISIG`.
- `Outputs`: gồm output chuyển tới `<ADDR_NHAN_LAI>` và output tiền thối (mặc định quay lại `<ADDR_T2>` nếu `>= 546 sats`).

---

## Kịch bản 3: Kiểm thử `VerifyScript` ngoại tuyến & bộ test tự động

Để kiểm chứng các trường hợp hợp lệ và các trường hợp tấn công/lỗi kịch bản mà không tốn tBTC trên mạng:

```powershell
# Chạy toàn bộ bộ kiểm thử (Core, API, Task 1, Task 2, VerifyScript)
pytest -v

# Chạy riêng 6 kịch bản VerifyScript (P2PKH & Multisig 2-of-2)
pytest tests/test_scripts.py -v
```

6 kịch bản trong `tests/test_scripts.py` bao gồm:
1. P2PKH chữ ký hợp lệ → **PASS**
2. P2PKH ký bằng sai private key → **FAIL** (`ValidationError`)
3. Multisig 2-of-2 đủ `[OP_0, sig1, sig2, redeemScript]` → **PASS**
4. Multisig 2-of-2 thiếu chữ ký thứ 2 → **FAIL**
5. Multisig 2-of-2 thiếu `OP_0` ở đầu `scriptSig` → **FAIL**
6. Multisig 2-of-2 đảo thứ tự chữ ký `[OP_0, sig2, sig1, redeemScript]` → **FAIL**

---

## Xử lý lỗi thường gặp

| Thông báo lỗi | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| `Invalid Bitcoin Testnet address` | Truyền nhầm địa chỉ Mainnet (`1...`, `3...`, `bc1...`) hoặc gõ thiếu ký tự | Chỉ dùng địa chỉ Testnet (`m...`, `n...`, `2...`, `tb1...`). |
| `Wallet '...' already exists` | Chạy `task2 generate` với `--name` đã có trong `wallets/` | Đổi sang `--name` khác để không ghi đè mất khóa cũ. |
| `amount_to_send ... is below dust limit` | Số tiền gửi nhỏ hơn `546 sats` | Đặt `--amount` tối thiểu `546` satoshis. |
| `Insufficient UTXO value` | `amount + fee > utxo_value` | Giảm `--amount` hoặc kiểm tra lại `--utxo-value` bằng `main.py utxos`. |
| `The referenced output is missing from the unspent set or already spent` | UTXO đã bị tiêu trước đó hoặc truyền sai `--vout` | Chạy lại `python main.py utxos <addr>` để lấy đúng UTXO chưa tiêu. |
| `All API endpoints failed` | Mất mạng hoặc nhà mạng chặn endpoint | Kiểm tra Internet; nếu dùng `testnet4`, bật Cloudflare WARP/VPN. |

---

## Checklist bằng chứng cần lưu cho `Report.pdf`

- [ ] Địa chỉ ví P2PKH (`m...`/`n...`) và địa chỉ ví Multisig 2-of-2 (`2...`) — **không** đưa private key vào báo cáo.
- [ ] TXID + link Explorer của giao dịch **Lock** và **Spend** cho **Task 1 (P2PKH)**.
- [ ] TXID + link Explorer của giao dịch **Lock** và **Spend** cho **Task 2 (Multisig 2-of-2 P2SH)**.
- [ ] Ảnh chụp hoặc trích xuất kết quả `python main.py tx <TXID>` thể hiện rõ `scriptSig ASM`, `scriptPubKey ASM` và `redeemScript`.
- [ ] Kết quả chạy `pytest -v` (`115 passed`).
