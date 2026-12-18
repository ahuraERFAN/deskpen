import ipaddress
import http.client
import time


def endpoint(value):
    host, sep, port = value.strip().partition(":")
    address = ipaddress.IPv4Address(host)
    if not any(
        address in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("local address required")
    port = int(port) if sep else 4747
    if not 1 <= port <= 65535:
        raise ValueError("port")
    return str(address), port


def frames(source, closed):
    buf = bytearray()
    while not closed():
        block = source.read1(65536)
        if not block:
            return
        buf.extend(block)
        end = buf.rfind(b"\xff\xd9")
        if end >= 0:
            start = buf.rfind(b"\xff\xd8", 0, end)
            if start >= 0:
                yield (time.monotonic(), bytes(buf[start : end + 2]))
            del buf[: end + 2]
        if len(buf) > 3000000:
            raise ValueError("Invalid MJPEG stream")


def stream(addr, closed):
    conn = http.client.HTTPConnection(*addr, timeout=5)
    try:
        conn.request("GET", "/video/640x480", headers={"Connection": "close"})
        with conn.getresponse() as resp:
            if resp.status != 200:
                raise OSError(resp.status, resp.reason)
            yield from frames(resp, closed)
    finally:
        conn.close()
