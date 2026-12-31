# BÀI TẬP 02 – COMMUNICATION & NAMING LAB (RPC & CHORD DHT)

## 1. Thông tin chung

| Mục | Thông tin |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông – Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 – Hệ thống Phân tán (Nhóm 2) |
| Giảng viên hướng dẫn | Lê Hà Thanh |
| Họ và tên | Trần Ngọc Tiến |
| Mã sinh viên | N23DCCN062 |
| Lớp | D23CQCNPM01-N |
| Email trường | n23dccn062@student.ptithcm.edu.vn |

**[Trả lời ba câu hỏi cuối Lecture 02 (PDF)](Cau_hoi_Lecture02.pdf)**

## 2. Mô tả bài tập

### Đề bài gốc

> Lecture 02, trang 38, *Synthesis & Practical Assignment* & Bảng bài tập *Communication & Naming Lab (RPC / DNS)*
>
> Architecture & Core Technical Task:
> Configure a basic RPC client-server stub or test DNS hierarchical zone and record resolution.
>
> Key Deliverables:
> - RPC stub or DNS zone config.
> - Query trace output.
> - Short verification summary.
>
> 1. Dùng Socket hoặc MPI để thiết lập liên lạc giữa các node.
> 2. Xây dựng Finger Table cho việc phân giải tên phẳng với mục tiêu tra cứu O(log N).
> 3. Client phải tìm và gửi được tin nhắn khi dịch vụ đổi IP. Hệ thống cần có cơ chế chịu lỗi.

### Diễn giải và phương án thực hiện

Bài tập được triển khai theo hướng **RPC qua TCP kết hợp Mini-DHT trên vòng Chord 5 bit** (8 node: `1, 5, 9, 13, 18, 22, 26, 30`). Người dùng gọi hàm từ xa thông qua Client Stub và Server Stub tự xây dựng, thực hiện tra cứu lặp tên dịch vụ phẳng (`chat.ptit`) để lấy địa chỉ IP/cổng hiện hành, cập nhật địa chỉ mới (từ IPv4 sang IPv6) và vượt qua sự cố ngắt node trung gian lẫn node chủ sở hữu nhờ bản sao dự phòng.

## 3. Cơ sở lý thuyết

| Khái niệm | Vai trò trong bài |
|---|---|
| RPC Client Stub & Server Stub | `call` đóng gói lời gọi tại client; `ServerStub` và `dispatch` giải mã, kiểm tra chữ ký và thực thi hàm tại server. |
| Marshalling & Framing | Đóng gói JSON UTF-8 kèm phần đầu 4 byte độ dài không dấu (big-endian) truyền qua kết nối TCP. |
| Flat Naming & Consistent Hashing | Tên dịch vụ `chat.ptit` được băm bằng SHA-256 lấy phần dư cho 32 ra khóa `17`, tách rời tên khỏi địa chỉ IP. |
| Chord Ring & Finger Table | Mỗi node lưu bảng `m = 5` mục `successor((n + 2^i) % 32)` giúp thu hẹp khoảng tìm kiếm với độ phức tạp kỳ vọng O(log N). |
| Iterative Resolution | Client lần lượt hỏi từng node nên đi tiếp tới node nào cho đến khi gặp node giữ khóa (owner). |
| Fault Tolerance & Replica | Bản ghi lưu ở cả owner (`18`) và successor kế tiếp (`22`); nếu node trung gian lỗi thì chuyển sang liên kết kế tiếp trong `NEXT`. |

## 4. Thiết kế kiến trúc hệ thống

### Sơ đồ kiến trúc

```mermaid
flowchart LR
    C[Client] --> R[Registry]
    R --> S[Client stub]
    S -->|TCP, step| D[Server stub tại các node Chord]
    S -->|TCP, put và get| O[Owner 18]
    S -->|TCP, put và get dự phòng| B[Replica 22]
    C -->|RPC message sau khi phân giải| M[Dịch vụ chat.ptit]
    C -->|RPC add| A[Máy tính]
```

### Trình tự tra cứu lặp và gửi tin nhắn

```mermaid
sequenceDiagram
    participant C as Client / Registry
    participant N1 as Node 1
    participant N9 as Node 9
    participant N13 as Node 13
    participant N18 as Owner 18
    participant S as Dịch vụ chat.ptit
    C->>N1: step(17)
    N1-->>C: finger[3] -> 9
    C->>N9: step(17)
    N9-->>C: finger[2] -> 13
    C->>N13: step(17)
    N13-->>C: successor -> 18
    C->>N18: get("chat.ptit")
    N18-->>C: ["127.0.0.1", port, 1]
    C->>S: message("Xin chào từ client")
    S-->>C: ACK
```

| Thành phần | Mã nguồn | Trách nhiệm |
|---|---|---|
| Giao thức RPC qua TCP | `rpc.py` (`call`, `ServerStub`, `dispatch`, `Endpoint`) | Đóng gói/giải mã khung 4-byte + JSON, kiểm tra bảng chữ ký `SIGNATURES`, hỗ trợ cả IPv4 và IPv6. |
| Vòng Chord & Registry | `chord.py` (`Node`, `Registry`, `key_of`, `successor`) | Tính Finger Table 5 mục, định tuyến lặp `route`, ghi/đọc có kiểm tra phiên bản (`put`, `get`) và xử lý failover. |
| Kịch bản minh họa | `demo.py` | Chạy tuần tự 6 bước từ gọi `add(7, 5)` đến định tuyến, đổi IP và tắt node lỗi. |
| Bộ kiểm thử | `test_lab02.py` | 16 kiểm thử tự động cho tầng RPC và tầng Chord. |

## 5. Thiết kế giao tiếp RPC và bảng định tuyến

Mỗi kết nối TCP xử lý một cặp request/response. Khung truyền gồm 4 byte độ dài big-endian (tối đa `65536` byte) theo sau bởi chuỗi JSON UTF-8. Thời gian chờ mặc định là 2 giây.

| Phương thức | Tham số theo thứ tự | Kết quả |
|---|---|---|
| `add` | hai số nguyên | tổng hai số |
| `step` | khóa nguyên `0..31` | lý do chọn bước và ID node đích |
| `put` | tên, IP loopback, cổng, phiên bản | `[IP, cổng, phiên bản]` |
| `get` | tên dịch vụ | bản ghi hoặc `null` |
| `message` | chuỗi Unicode | nội dung xác nhận |

Ví dụ thông điệp gọi hàm và phản hồi lỗi khi thiếu tham số:

```json
{"method": "add", "args": [7, 5]}
```
```json
{"result": 12}
```
```json
{"error": "wrong argument count"}
```

Với khóa `17` (`chat.ptit`), bảng Finger của node `1` là `[5, 5, 5, 9, 18]`. Khi tra `17`, node `1` chọn `9` vì `18` đã vượt khóa; node `9` chọn `13`; node `13` thấy `17` thuộc `(13, 18]` nên trả về owner `18` (giảm bớt một bước qua node `5` so với đi tuần tự theo successor). Bản ghi lưu theo tên đầy đủ nên hai tên trùng khóa như `chat.ptit` và `room11` (cùng ra khóa `17`) vẫn phân biệt được.

## 6. Công nghệ sử dụng

- **Python 3.10+ (thư viện chuẩn):** `socket`, `socketserver`, `threading`, `json`, `hashlib`, `ipaddress`, `contextlib`, `unittest`.
- Sử dụng cả hai địa chỉ loopback `127.0.0.1` (IPv4) và `::1` (IPv6).
- **GitHub Actions:** Chạy kiểm thử và demo bằng Python 3.12 trên Ubuntu (`ubuntu-latest`) qua `.github/workflows/macos.yml`.

## 7. Cấu trúc thư mục

```text
INT1405-Lab02/
├── rpc.py                   # Client stub, Server stub và TCP framing
├── chord.py                 # Vòng Chord 5 bit, Finger Table, Registry và failover
├── demo.py                  # Kịch bản chạy thử toàn bộ 6 bước
├── test_lab02.py            # 16 kiểm thử đơn vị và tích hợp
├── results/
│   ├── demo_trace.txt       # Nhật ký chạy thực tế của demo.py
│   └── unit_tests.txt       # Nhật ký chạy 16 kiểm thử
├── screenshots/             # 7 ảnh chụp màn hình terminal
├── Cau_hoi_Lecture02.pdf    # Trả lời ba câu hỏi cuối Lecture 02
├── .github/workflows/macos.yml
└── README.md
```

## 8. Hướng dẫn cài đặt

Cài đặt [Python 3.10 trở lên](https://www.python.org/downloads/). Chương trình chỉ dùng thư viện chuẩn nên không cần cài gói bên ngoài.

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab02.git
cd INT1405-Lab02
```

## 9. Hướng dẫn chạy chương trình

| Mục đích | Windows | macOS và Linux |
|---|---|---|
| Chạy toàn bộ demo | `py demo.py` | `python3 demo.py` |
| Chạy kiểm thử | `py -m unittest -v` | `python3 -m unittest -v` |

Mỗi lệnh tự mở các TCP server trên cổng loopback trống do hệ điều hành cấp, thực hiện xong sẽ tự dừng luồng và đóng socket.

## 10. Kết quả thực nghiệm

Các ảnh dưới đây ghi lại cùng một lần chạy `demo.py` và `unittest` trên Windows (bản text đầy đủ ở [demo_trace.txt](results/demo_trace.txt)).

### Gọi hàm từ xa (`add(7, 5)`)

Hai stub trao đổi qua TCP: khung yêu cầu dài `37` byte, khung phản hồi dài `18` byte, client giải mã được kết quả `12`.

![Trace RPC add](screenshots/01_rpc_trace.png)

### Đăng ký tên và định tuyến Finger Table

Client lần lượt hỏi `node 1 -> 9 -> 13 -> 18`, sau đó ghi bản ghi phiên bản `1` lên owner `18` và bản sao `22`.

![Vòng và các bước chọn finger](screenshots/02_dht_routing.png)

### Gửi tin lần đầu qua IPv4

Client đọc địa chỉ `127.0.0.1` cổng `51860`, gửi chuỗi Unicode và nhận lại đúng nội dung ACK.

![Gửi qua IPv4](screenshots/03_message_delivery.png)

### Đổi địa chỉ dịch vụ sang IPv6

Dịch vụ chuyển sang địa chỉ `::1` cổng `51871`, cập nhật phiên bản `2` lên cả node `18` và `22` rồi tắt địa chỉ cũ. Nhờ tra lại tên trước khi gửi, tin nhắn thứ hai đến đúng địa chỉ IPv6 mới.

![Cập nhật phiên bản 2](screenshots/04_ip_change.png)

### Dừng node trung gian 9

Khi tắt node `9`, node `1` vẫn trỏ tới `9` nhưng gặp hết thời gian chờ; client tự chuyển tiếp theo liên kết `NEXT` sang node `13`, tìm đến owner `18` và gửi thành công tin thứ ba.

![Bỏ qua node 9, đọc bản chính ở node 18](screenshots/05_intermediate_failure.png)

### Dừng tiếp owner 18 (chuyển sang bản sao 22)

Giữ node `9` ở trạng thái dừng và tắt thêm owner `18`: lần `GET` ở `18` bị timeout, client tự động chuyển sang đọc bản ghi phiên bản `2` ở replica `22` và gửi thành công tin thứ tư.

![Đọc bản sao và gửi lại qua địa chỉ mới](screenshots/06_owner_failover.png)

### Kết quả unittest

![Kết quả unittest](screenshots/07_unit_tests.png)

## 11. Kiểm thử và xử lý ngoại lệ

Bộ [16 kiểm thử](test_lab02.py) kiểm tra toàn bộ 40 mục Finger Table (`8 node × 5 mục`), toàn bộ 256 trường hợp định tuyến (`8 điểm vào × 32 khóa`) cùng các lỗi RPC và chịu lỗi ([log kiểm thử](results/unit_tests.txt) · [Workflow CI trên Ubuntu](.github/workflows/macos.yml)):

| Nhóm | Nội dung kiểm thử | Mong đợi | Trạng thái |
|---|---|---|---|
| `RPCTest` (6 test) | `add`, từ chối sai hàm/số lượng/kiểu (`bool` không nhận là `int`), Unicode, JSON/khung hỏng, đọc phân mảnh từng byte, timeout và ngắt kết nối | Trả kết quả đúng hoặc ném `RPCError`, `TimeoutError`, `ConnectionError` | Đạt |
| `ChordTest` (10 test) | Bảng Finger 40 mục, định tuyến 256 cặp `(entry, key)`, khóa vòng qua `0` (`30 -> 1`), chặn vòng lặp vô hạn, tên chưa có (`LookupError`), kiểm tra phiên bản cũ/xung đột, trùng khóa `chat.ptit`/`room11`, tắt node `9`, tắt cả `18` & `22` (`ConnectionError`), đổi IPv4→IPv6 và failover | Đạt toàn bộ 16/16 test trong `15.6s` | Đạt |

*Phạm vi mô phỏng:* Vòng Chord dùng danh sách node tĩnh và dữ liệu lưu trên bộ nhớ; hai lần ghi `put` lên `owner` và `replica` là hai RPC tuần tự nên nếu ngắt giữa chừng có thể gửi lại cùng phiên bản để đồng bộ nốt. Mỗi lần tra cứu chỉ thử `step` tối đa một lần trên mỗi node nhằm ngăn lặp vô hạn.

## 12. Kết luận

Khi gọi hàm từ xa, Client Stub và Server Stub giúp ẩn hoàn toàn việc đóng gói khung 4-byte, chuyển đổi JSON và truyền qua TCP socket, đồng thời chặn được các lời gọi sai kiểu/số tham số ngay ở tầng stub. Trên vòng Chord, Finger Table rút ngắn đường tra cứu khóa `17` xuống 3 bước (`1 -> 9 -> 13 -> 18`), còn việc tách tên dịch vụ khỏi địa chỉ vật lý giúp client thích ứng được cả khi dịch vụ đổi từ IPv4 sang IPv6, đi vòng qua node trung gian lỗi `9` và tự chuyển sang replica `22` khi owner `18` ngừng hoạt động.
