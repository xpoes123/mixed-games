"""A free port for a server that a tool starts, so that several can run on one computer. No other modules, as the tools run with different Pythons."""
import random
import socket


def free_port(many: int = 1) -> int:
    """The first of so many in a row. Below the range that outgoing connections use, so it is still free when a killed server wants it back."""
    while True:
        port = random.randrange(20000, 32000)
        if not any(_used(port + i) for i in range(many)):
            return port


def _used(port: int) -> bool:
    with socket.socket() as s:
        return not s.connect_ex(("127.0.0.1", port))
