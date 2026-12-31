"""Vòng Chord cố định, tra cứu lặp qua RPC."""
import hashlib
import ipaddress
from contextlib import ExitStack

from rpc import Endpoint, call

BITS = 5
SIZE = 2 ** BITS
IDS = (1, 5, 9, 13, 18, 22, 26, 30)


def key_of(name):
    return int.from_bytes(hashlib.sha256(name.encode()).digest(), "big") % SIZE


def successor(key):
    return next((node for node in IDS if node >= key), IDS[0])


class Node:
    def __init__(self, number):
        self.number = number
        self.fingers = [successor((number + 2 ** i) % SIZE) for i in range(BITS)]
        self.records = {}

    def step(self, key):
        if not 0 <= key < SIZE:
            raise ValueError("key outside ring")
        distance = (key - self.number) % SIZE
        if distance == 0:
            return ["owner", self.number]
        following = self.fingers[0]
        if distance <= (following - self.number) % SIZE:
            return ["successor", following]
        for i in reversed(range(BITS)):
            finger = self.fingers[i]
            if 0 < (finger - self.number) % SIZE < distance:
                return [f"finger[{i}]", finger]
        raise ValueError("no preceding finger")

    def put(self, name, host, port, version):
        if not ipaddress.ip_address(host).is_loopback or not 1 <= port <= 65535:
            raise ValueError("invalid endpoint")
        record = [host, port, version]
        old = self.records.get(name)
        if version < 1 or (old and version <= old[2] and old != record):
            raise ValueError("stale or conflicting record")
        self.records[name] = record
        return record


class Registry:
    def __init__(self, log=print):
        self.log = log
        self.nodes = {n: Node(n) for n in IDS}
        self.servers = {}
        self.stack = ExitStack()
        try:
            for n, node in self.nodes.items():
                server = Endpoint({"step": node.step, "put": node.put, "get": node.records.get})
                self.stack.callback(server.close)
                self.servers[n] = server
        except Exception:
            self.close()
            raise

    def close(self):
        self.stack.close()

    def rpc(self, node, method, *args):
        return call(self.servers[node].address, method, *args)

    def route(self, key, entry=1):
        seen = set()
        current = entry
        while current not in seen and current in self.servers:
            seen.add(current)
            reason, target = self.rpc(current, "step", key)
            self.log(f"key={key} | node {current} --{reason}--> {target}")
            if reason in ("successor", "owner"):
                return target
            current = target
        raise RuntimeError("routing loop or invalid node")

    def register(self, name, address, version):
        owner = self.route(key_of(name))
        backup = self.nodes[owner].fingers[0]
        for node in (owner, backup):
            stored = self.rpc(node, "put", name, *address, version)
            self.log(f"PUT {name} at {node}: {stored}")
        return owner

    def resolve(self, name, entry=1):
        key = key_of(name)
        try:
            owner = self.route(key, entry)
        except OSError:
            # Với một node hỏng, thử lại từ điểm vào kế tiếp trên vòng tĩnh.
            alternate = self.nodes[entry].fingers[0]
            self.log(f"Route failed, retry from {alternate}")
            owner = self.route(key, alternate)
        source = owner
        try:
            record = self.rpc(owner, "get", name)
        except OSError as error:
            source = self.nodes[owner].fingers[0]
            self.log(f"GET owner {owner}: {type(error).__name__} -> replica {source}")
            record = self.rpc(source, "get", name)
        if record is None:
            raise LookupError(name)
        self.log(f"GET {name} from {source}: {record}")
        return tuple(record[:2])

    def send(self, name, text):
        address = self.resolve(name)
        ack = call(address, "message", text)
        self.log(f"ACK from {address}: {ack}")
        return ack
