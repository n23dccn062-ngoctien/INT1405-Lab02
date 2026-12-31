import socket
import unittest
from unittest.mock import patch

from chord import IDS, SIZE, Registry, key_of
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
        self.assertEqual(self.ring.nodes[1].fingers, [5, 5, 5, 9, 18])
        self.assertEqual(self.ring.nodes[30].fingers, [1, 1, 5, 9, 18])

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
