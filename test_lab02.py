import socket
import unittest
from unittest.mock import patch

from chord import BITS, IDS, SIZE, Registry, key_of, successor
from rpc import Endpoint, RPCError, call, encode, receive


class RPCTest(unittest.TestCase):
    def setUp(self):
        self.server = Endpoint({"add": lambda a, b: a + b, "message": str})
        self.addCleanup(self.server.close)
        self.address = self.server.address

    def test_add(self):
        self.assertEqual(call(self.address, "add", 7, 5), 12)

    def test_rejected_calls(self):
        for args in [("other",), ("add", 1), ("add", "7", 5), ("add", True, 5)]:
            with self.subTest(args=args), self.assertRaises(RPCError):
                call(self.address, *args)

    def test_unicode(self):
        self.assertEqual(call(self.address, "message", "Chào Tiến"), "Chào Tiến")

    def test_invalid_json_and_frame(self):
        for frame in [b"\0\0\0\1{", b"\0\0\0\0", encode([]), encode({"method": "add"})]:
            with socket.create_connection(self.address, timeout=2) as sock:
                sock.sendall(frame)
                self.assertIn("error", receive(sock))

    def test_partial_reads(self):
        frame = encode(["Tiến"])

        class Fragmented:
            def __init__(self):
                self.data = bytearray(frame)

            def recv(self, size):
                return bytes([self.data.pop(0)])

        self.assertEqual(receive(Fragmented()), ["Tiến"])

    def test_disconnect_and_timeout(self):
        left, right = socket.socketpair()
        with left, right:
            left.settimeout(0.1)
            with self.assertRaises(TimeoutError):
                receive(left)
            right.sendall(b"\0\0")
            right.close()
            with self.assertRaises(ConnectionError):
                receive(left)


class ChordTest(unittest.TestCase):
    def setUp(self):
        self.ring = Registry(log=lambda line: None)
        self.addCleanup(self.ring.close)
        self.name = "chat.ptit"

    def test_tables(self):
        for n in IDS:
            expected = [successor((n + 2**i) % SIZE) for i in range(BITS)]
            self.assertEqual(self.ring.nodes[n].fingers, expected, n)

    def test_all_keys_from_all_entries(self):
        for entry in IDS:
            for key in range(SIZE):
                expected = min(IDS, key=lambda n: (n - key) % SIZE)
                self.assertEqual(self.ring.route(key, entry), expected, (entry, key))

    def test_wrap_and_limits(self):
        self.assertEqual(self.ring.route(0, 30), 1)
        self.assertEqual(self.ring.route(31, 22), 1)
        for key in [-1, SIZE]:
            with self.assertRaises(RPCError):
                self.ring.route(key)

    def test_loop_guard(self):
        with patch.object(self.ring, "rpc", return_value=["finger[0]", 1]):
            with self.assertRaises(RuntimeError):
                self.ring.route(17)

    def test_unknown_name(self):
        with self.assertRaises(LookupError):
            self.ring.resolve("missing")

    def test_versions(self):
        address = ("127.0.0.1", 8000)
        self.ring.register(self.name, address, 2)
        self.assertEqual(self.ring.register(self.name, address, 2), 18)
        for port, version in [(8001, 2), (8000, 1)]:
            with self.assertRaises(RPCError):
                self.ring.register(self.name, ("127.0.0.1", port), version)
        for node in (18, 22):
            self.assertEqual(self.ring.rpc(node, "get", self.name), [*address, 2])

    def test_key_collision(self):
        self.assertEqual(key_of("room11"), key_of(self.name))
        first, second = ("127.0.0.1", 8000), ("127.0.0.1", 8001)
        self.ring.register(self.name, first, 1)
        self.ring.register("room11", second, 1)
        self.assertEqual(self.ring.resolve(self.name), first)
        self.assertEqual(self.ring.resolve("room11"), second)

    def test_intermediate_failure(self):
        service = Endpoint({"message": str})
        self.addCleanup(service.close)
        self.ring.register(self.name, service.address, 1)
        self.ring.servers[9].close()
        trace = []
        self.ring.log = trace.append
        self.assertEqual(self.ring.send(self.name, "Chào"), "Chào")
        self.assertTrue(any(line.startswith("STEP 9:") for line in trace))
        self.assertTrue(any("GET chat.ptit from 18:" in line for line in trace))

    def test_both_copies_unavailable(self):
        self.ring.register(self.name, ("127.0.0.1", 8000), 1)
        for node in (18, 22):
            self.ring.servers[node].close()
        with self.assertRaisesRegex(ConnectionError, "owner 18 and replica 22"):
            self.ring.resolve(self.name)

    def test_ip_change_and_failover(self):
        inbox = []

        def accept(msg):
            inbox.append(msg)
            return msg

        first = Endpoint({"message": accept})
        self.addCleanup(first.close)
        second = Endpoint({"message": accept}, "::1")
        self.addCleanup(second.close)
        self.assertEqual(key_of(self.name), 17)
        owner = self.ring.register(self.name, first.address, 1)
        self.assertEqual(owner, 18)
        self.assertEqual(self.ring.resolve(self.name), first.address)
        self.assertEqual(self.ring.send(self.name, "Một"), "Một")
        self.ring.register(self.name, second.address, 2)
        first.close()
        for n in (18, 22):
            self.assertEqual(self.ring.rpc(n, "get", self.name), [*second.address, 2])
        with self.assertRaises(RPCError):
            self.ring.register(self.name, first.address, 1)
        self.assertEqual(self.ring.resolve(self.name), second.address)
        self.ring.send(self.name, "Hai")
        self.ring.servers[owner].close()
        self.assertEqual(self.ring.send(self.name, "Ba"), "Ba")
        self.assertEqual(inbox, ["Một", "Hai", "Ba"])
