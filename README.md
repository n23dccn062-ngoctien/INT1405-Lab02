# Lab 02 · Communication and Naming

| Thông tin | Nội dung |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông - Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 Hệ thống Phân tán |
| Nhóm học phần | Nhóm 2 |
| Sinh viên | Trần Ngọc Tiến |
| MSSV | N23DCCN062 |
| Lớp | D23CQCNPM01-N |
| Email | n23dccn062@student.ptithcm.edu.vn |
| Giảng viên | Lê Hà Thanh |

**[Trả lời ba câu hỏi cuối Lecture 02](Cau_hoi_Lecture02.pdf)**

## 1. Đề bài chương 2

Lecture 02, trang 38, *Synthesis & Practical Assignment*. Xây dựng một mini-DHT để đăng ký dịch vụ và một client để tìm dịch vụ, gửi tin nhắn.

1. Dùng Socket hoặc MPI để thiết lập liên lạc giữa các node.
2. Xây dựng Finger Table cho việc phân giải tên phẳng với mục tiêu tra cứu O(log N).
3. Client phải tìm và gửi được tin nhắn khi dịch vụ đổi IP. Hệ thống cần có cơ chế chịu lỗi.

Em chọn hướng RPC trong bài Communication & Naming Lab. Bài gồm client stub, server stub, nhật ký gọi hàm từ đầu đến cuối và quá trình tra cứu trên vòng Chord.

## 2. Chạy thử

Cài [Python 3.10 trở lên](https://www.python.org/downloads/). Chương trình dùng thư viện chuẩn và hai địa chỉ loopback IPv4, IPv6. Tải ZIP rồi giải nén hoặc dùng Git.

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab02.git
cd INT1405-Lab02
```

Mở terminal tại thư mục chứa [demo.py](demo.py). Mỗi lệnh tự mở các socket trên cổng trống, chạy xong thì dừng các luồng và đóng socket.

| Mục đích | Windows | macOS và Linux |
|---|---|---|
| Chạy toàn bộ demo | `py demo.py` | `python3 demo.py` |
| Chạy kiểm thử | `py -m unittest -v` | `python3 -m unittest -v` |

Dữ liệu mẫu đã nằm trong demo. Các số cổng bên dưới thuộc lần chạy ghi trong [demo_trace.txt](results/demo_trace.txt). Hệ điều hành có thể cấp cổng khác khi chạy lại.

## 3. Kiến trúc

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

[Registry](chord.py) điều phối tra cứu lặp. Mỗi node chạy một TCP server riêng, giữ Finger Table và từ điển bản ghi riêng. Client biết địa chỉ các node của vòng cố định. Ở mỗi bước, client hỏi node hiện tại nên đi tiếp đến đâu. Sau khi nhận được IP và cổng, client gửi nội dung trực tiếp tới dịch vụ. Bản ghi chỉ lưu địa chỉ và phiên bản.

## 4. RPC qua TCP

Trong [rpc.py](rpc.py), `call` là client stub, `ServerStub` nhận yêu cầu và `dispatch` chọn hàm. Hai phía dùng chung cấu trúc thông điệp, bảng chữ ký `SIGNATURES` mô tả kiểu tham số mà máy chủ chấp nhận. Đây là giao thức nhỏ do em viết cho bài lab. Nếu thứ tự hoặc kiểu tham số khác nhau, hai stub có thể đọc được JSON nhưng gọi sai hàm hoặc truyền sai dữ liệu.

Một kết nối xử lý một yêu cầu và một phản hồi. Mỗi khung gồm 4 byte độ dài không dấu, big-endian, rồi đến JSON UTF-8 dài 1–65536 byte. Hàm `encode` đóng gói, `receive` đọc đủ phần đầu và thân bằng vòng lặp `read_exact`, sau đó giải mã. Thời gian chờ mỗi thao tác socket mặc định là 2 giây.

| Phương thức | Tham số theo thứ tự | Kết quả |
|---|---|---|
| add | hai số nguyên | tổng |
| step | khóa nguyên từ 0 đến 31 | lý do chọn bước và ID đích |
| put | tên, IP loopback, cổng, phiên bản | [IP, cổng, phiên bản] |
| get | tên | bản ghi hoặc null |
| message | chuỗi Unicode | nội dung đã nhận để xác nhận |

Ví dụ phần JSON của hai chiều gọi hàm và phản hồi khi thiếu tham số

```json
{"method": "add", "args": [7, 5]}
```
```json
{"result": 12}
```
```json
{"error": "wrong argument count"}
```

Máy chủ từ chối phương thức ngoài danh sách, sai số lượng hoặc sai kiểu đối số. Khi tên chưa đăng ký, `get` trả null và client báo `LookupError`. Nếu kết nối đóng giữa khung, bên nhận dừng đọc và báo lỗi.

## 5. Từ tên đến địa chỉ

Em giữ nguyên tên `chat.ptit` và tính khóa bằng SHA-256 của tên mã hóa UTF-8, đọc theo big-endian rồi lấy dư cho 32. Khóa là **17**. Các bản ghi được lưu theo tên đầy đủ để hai tên có cùng khóa vẫn phân biệt được.

Vòng 5 bit gồm các node 1, 5, 9, 13, 18, 22, 26, 30. Successor của khóa là node đầu tiên có ID lớn hơn hoặc bằng khóa theo chiều kim đồng hồ. Qua 31 thì quay về 0. Với node n, mục i là `successor((n + 2**i) % 32)`, i từ 0 đến 4.

Ví dụ ở node 1, năm mốc 2, 3, 5, 9, 17 cho bảng **[5, 5, 5, 9, 18]**. Tra khóa 17, node 1 chọn 9 vì 18 đã vượt khóa. Node 9 chọn 13. Node 13 thấy 17 thuộc (13, 18] nên trả về owner 18. Nếu chỉ đi theo successor, client phải qua thêm node 5. Tập các node đã thăm giúp phát hiện vòng lặp.

Với m bit, mỗi bảng có m mục, tức O(m) bộ nhớ. Trong Chord với N node phân bố ngẫu nhiên đều và bảng được cập nhật, các bước nhảy lũy thừa hai giúp thu hẹp khoảng tìm kiếm, cho số bước tra cứu kỳ vọng O(log N). Vòng nhỏ này minh họa quy tắc định tuyến. Việc dựng bảng ban đầu trong bài dùng danh sách ID có sẵn và tìm tuyến tính.

## 6. Kết quả thực nghiệm

Ảnh dưới đây chụp các đoạn nhật ký của cùng một lần chạy demo và một lần kiểm thử trên Windows.

### Gọi hàm từ xa

Hai stub trao đổi qua TCP. Khung yêu cầu dài 37 byte, khung trả về dài 18 byte, gồm cả phần độ dài. Client nhận được 12.

![Trace RPC add](screenshots/01_rpc_trace.png)

### Đăng ký tên

Client lần lượt hỏi node 1, 9 và 13, sau đó ghi phiên bản 1 vào owner 18 và successor 22.

![Vòng và các bước chọn finger](screenshots/02_dht_routing.png)

### Gửi tin lần đầu

Client đọc địa chỉ 127.0.0.1 cổng 51860, gửi “Xin chào từ client” và nhận lại đúng nội dung.

![Gửi qua IPv4](screenshots/03_message_delivery.png)

### Đổi IP

Em mở dịch vụ trên ::1 cổng 51871, ghi phiên bản 2 lên cả hai node rồi tắt địa chỉ cũ. Tên và khóa vẫn là `chat.ptit` và 17. Client tra lại trước mỗi lần gửi nên tin tiếp theo đến địa chỉ IPv6.

![Cập nhật phiên bản 2](screenshots/04_ip_change.png)

### Dừng node trung gian 9

Em dừng node 9 trong khi 18 và 22 vẫn hoạt động. Node 1 chọn finger trỏ tới 9. Khi RPC tới 9 hết thời gian chờ, client dùng liên kết kế tiếp của vòng tĩnh để hỏi node 13. Node 13 trả về owner 18. Dòng `GET chat.ptit from 18` cho thấy client đọc bản chính và nhận ACK cho tin thứ ba.

![Bỏ qua node 9, đọc bản chính ở node 18](screenshots/05_intermediate_failure.png)

### Dừng owner

Em giữ node 9 ở trạng thái dừng và tắt tiếp node 18. Client vẫn qua được node 13, nhưng lần đọc ở 18 bị timeout. Client lấy bản ghi phiên bản 2 ở node 22 và nhận ACK cho tin thứ tư. Tùy hệ điều hành, kết nối tới cổng đã đóng cũng có thể bị từ chối ngay.

![Đọc bản sao và gửi lại qua địa chỉ mới](screenshots/06_owner_failover.png)

## 7. Kiểm thử và phạm vi chịu lỗi

[16 kiểm thử](test_lab02.py) đã chạy thành công trên Windows với Python 3.12.7. Em kiểm tra đủ 40 mục finger (8 node × 5 mục) theo công thức ở mục 5. Riêng phép thử định tuyến đối chiếu 32 khóa từ 8 điểm vào, tổng cộng 256 trường hợp. Các phép thử khác kiểm tra khóa vòng qua 0, chặn lặp, Unicode, khung bị chia nhỏ, JSON hỏng, lỗi RPC, mất kết nối, timeout, tên chưa có, đổi IP và dùng bản sao. [Nhật ký kiểm thử](results/unit_tests.txt) · [Workflow macOS](.github/workflows/macos.yml)

Hai tên `chat.ptit` và `room11` cùng có khóa 17. Khi đăng ký hai cổng khác nhau, mỗi tên vẫn trả về đúng địa chỉ riêng. Em cũng thử ghi lại cùng phiên bản và cùng địa chỉ, ghi xung đột, ghi phiên bản cũ, dừng node 9, dừng riêng owner và dừng cả hai nơi giữ bản ghi. Khi cả 18 và 22 đều mất kết nối, client báo `ConnectionError` kèm tên dịch vụ và hai ID.

![Kết quả unittest](screenshots/07_unit_tests.png)

Em mô phỏng các node bằng nhiều luồng trên một máy. TCP chạy thật trên loopback. Đây là vòng tĩnh, chưa có join, leave, stabilization hay tự xây dựng lại bảng khi topology đổi. Client lưu liên kết successor của từng node trong `NEXT`. Khi một bước `step` lỗi kết nối, client đi tiếp theo liên kết của chính node bị lỗi rồi dùng lại Finger Table ở node đang hoạt động. Nếu khóa nằm trong khoảng do successor giữ, client có thể xác định ngay owner. Mỗi lần tra cứu chỉ thử `step` tối đa một lần trên mỗi node (tối đa 8 lần), sau đó đọc bản chính và khi cần thử thêm một lần ở replica. Client không quét kho bản ghi. Bản sao bảo vệ trường hợp owner hỏng sau khi cả hai nơi đã ghi xong và còn đường tới replica.

Mỗi node từ chối phiên bản cũ hoặc cùng phiên bản nhưng khác địa chỉ. Hai lần ghi nối tiếp chưa có giao dịch nguyên tử. Nếu ngắt giữa hai lần ghi, bản sao có thể chậm hơn owner. Có thể gửi lại cùng bản ghi và phiên bản để hoàn tất khi cả hai node hoạt động. Dữ liệu nằm trong bộ nhớ và mất khi tắt chương trình.

Nhìn chung, qua bài thực hành em thấy rõ lợi ích của việc tách tên dịch vụ khỏi địa chỉ mạng vật lý: nhờ cơ chế gọi hàm từ xa (client/server stub qua TCP) kết hợp bảng định tuyến Finger Table trên vòng Chord, client tìm được node giữ bản ghi chỉ qua vài bước trung gian và vẫn gửi được tin khi dịch vụ đổi IP hay có node bị ngắt kết nối.
