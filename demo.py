from contextlib import ExitStack

from chord import Registry, key_of
from rpc import Endpoint, call


def add(a, b):
    print(f"Server executes add({a}, {b})")
    return a + b


def demo():
    name = "chat.ptit"
    inbox = []

    def accept(text):
        inbox.append(text)
        print("Service received:", text)
        return text

    with ExitStack() as stack:
        print("1. RPC Call Trace")
        calculator = Endpoint({"add": add}, trace=True)
        stack.callback(calculator.close)
        answer = call(calculator.address, "add", 7, 5, trace=True)
        print("add(7, 5) =", answer)

        print("\n2. Chord Ring / Finger Table")
        registry = Registry()
        stack.callback(registry.close)
        for n, node in registry.nodes.items():
            print(f"Node {n:2} | TCP {registry.servers[n].address} | fingers {node.fingers}")
        print("DHT Name Resolution:", name, "->", key_of(name))
        first = Endpoint({"message": accept})
        stack.callback(first.close)
        owner = registry.register(name, first.address, 1)

        print("\n3. Message Delivery")
        messages = ["Xin chào từ client", "Đã đổi IP", "Đi vòng qua node 9", "Đọc từ bản sao"]
        registry.send(name, messages[0])

        print("\n4. Service IP Change")
        second = Endpoint({"message": accept}, "::1")
        stack.callback(second.close)
        print(first.address, "->", second.address)
        registry.register(name, second.address, 2)
        first.close()
        registry.send(name, messages[1])

        print("\n5. Intermediate Node Failure")
        registry.servers[9].close()
        print("Stopped node 9")
        registry.send(name, messages[2])

        print("\n6. Owner Failure / Replica Fallback")
        registry.servers[owner].close()
        print("Stopped node", owner)
        registry.send(name, messages[3])
        if answer != 12 or inbox != messages:
            raise RuntimeError("Unexpected result")
        print(f"\nSummary: add={answer}, key={key_of(name)}, received={len(inbox)} messages")


if __name__ == "__main__":
    demo()
