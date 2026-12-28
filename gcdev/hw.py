"""Talking to Swiss on a console: the wiiload protocol, version 5, as Swiss's receiver reads it."""
import socket, struct, time, zlib

PORT = 4299


def my_ip(peer):
    """The address the console should call back: the one this Mac uses to reach it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect((peer or '192.0.2.1', 9)); return s.getsockname()[0]
    finally: s.close()


def send(host, data, name, args=(), port=PORT, wait=20):
    """Send a program and run it. Swiss may still be starting, so keep knocking for a while."""
    if not host: raise SystemExit("Where is the console? Set it once with `gcdev hw set ADDRESS`; Swiss shows the address under Device Info.")
    end = time.time() + wait
    while True:
        try: s = socket.create_connection((host, port), timeout=3); break
        except OSError as e:
            if time.time() > end: raise SystemExit(f'No answer from Swiss at {host}:{port} ({e}). Is it on its menu, with the network connected?')
            time.sleep(.5)
    s.settimeout(30); body = zlib.compress(data, 9); argv = b'\0'.join(a.encode() for a in (name, *args)) + b'\0'
    with s: s.sendall(b'HAXX' + struct.pack('>HHII', 5, len(argv), len(body), len(data)) + body + argv); s.shutdown(socket.SHUT_WR); 
    return len(body)
