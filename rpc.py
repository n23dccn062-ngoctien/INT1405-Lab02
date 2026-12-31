"""Một kết nối TCP cho mỗi cặp request/response."""
import json
import socket
import socketserver
import threading

LIMIT = 65536
TIMEOUT = 2
SIGNATURES = {
    "add": (int, int),
    "step": (int,),
    "put": (str, str, int, int),
    "get": (str,),
    "message": (str,),
}


class RPCError(Exception):
    pass


def encode(value):
    payload = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    if len(payload) > LIMIT:
        raise ValueError("frame too large")
    return len(payload).to_bytes(4, "big") + payload


def read_exact(sock, count):
    data = bytearray()
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise ConnectionError("incomplete frame")
        data.extend(part)
    return bytes(data)


def receive(sock):
    size = int.from_bytes(read_exact(sock, 4), "big")
    if not 0 < size <= LIMIT:
        raise ValueError("bad frame length")
    return json.loads(read_exact(sock, size).decode("utf-8"))


def call(address, method, *args, trace=False, timeout=TIMEOUT):
    """Client stub."""
    request = {"method": method, "args": list(args)}
    frame = encode(request)
    if trace:
        print("Client stub ->", request, "| frame:", len(frame), "bytes")
    with socket.create_connection(address, timeout=timeout) as sock:
        if trace:
            print("TCP connected:", sock.getpeername())
        sock.sendall(frame)
        reply = receive(sock)
    if trace:
        print("Client stub decoded:", reply)
    if not isinstance(reply, dict) or set(reply) not in ({"result"}, {"error"}):
        raise RPCError("invalid reply")
    if "error" in reply:
        raise RPCError(reply["error"])
    return reply["result"]


def dispatch(request, methods):
    if not isinstance(request, dict) or set(request) != {"method", "args"}:
        raise ValueError("invalid request")
    method, args = request["method"], request["args"]
    if not isinstance(method, str) or method not in methods or method not in SIGNATURES:
        raise ValueError("unknown method")
    types = SIGNATURES[method]
    if not isinstance(args, list) or len(args) != len(types):
        raise ValueError("wrong argument count")
    if any(type(a) is not t for a, t in zip(args, types)):
        raise ValueError("wrong argument type")
    return methods[method](*args)


class ServerStub(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(TIMEOUT)
        try:
            request = receive(self.request)
            if self.server.trace:
                print("Server stub decoded:", request)
            result = dispatch(request, self.server.methods)
            reply = encode({"result": result})
            if self.server.trace:
                print("Server stub -> result:", result, "| frame:", len(reply), "bytes")
        except (ValueError, RecursionError) as exc:
            reply = encode({"error": str(exc)})
        except OSError:
            return
        try:
            self.request.sendall(reply)
        except OSError:
            return  # Client đã đóng kết nối.


class IPv6Server(socketserver.TCPServer):
    address_family = socket.AF_INET6


class Endpoint:
    def __init__(self, methods, host="127.0.0.1", trace=False):
        server_type = IPv6Server if ":" in host else socketserver.TCPServer
        self.server = server_type((host, 0), ServerStub)
        self.server.methods = methods
        self.server.trace = trace
        self.address = self.server.server_address[:2]
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        self.thread.start()

    def close(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.thread.join()
        self.server.server_close()
