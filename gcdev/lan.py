"""A private network of two: the Mac and an emulated GameCube. Dolphin's own network emulation cannot accept incoming connections, which Swiss needs to receive programs, so this answers the raw Ethernet frames that Dolphin can pass to a socket. It gives the console an address and carries TCP both ways, to this Mac only: nothing here can reach the internet."""
import os, random, select, socket, struct, threading, time

MAC = b'\x02gcdev'; US, THEM = '192.168.77.1', '192.168.77.2'; MSS = 1460; FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16
ip = socket.inet_aton
less = lambda a, b: (a - b) & 0x80000000 != 0                                                      # sequence numbers wrap around


def checksum(b):
    b += b'\0' * (len(b) % 2); s = sum(struct.unpack(f'>{len(b) // 2}H', b))
    while s >> 16: s = (s & 0xffff) + (s >> 16)
    return ~s & 0xffff


def packet(proto, src, dst, body): h = struct.pack('>BBHHHBBH4s4s', 0x45, 0, 20 + len(body), 0, 0x4000, 64, proto, 0, ip(src), ip(dst)); return h[:10] + struct.pack('>H', checksum(h)) + h[12:] + body


class Link:
    """One TCP connection, with a real socket on this side and the console on the other."""
    def __init__(self, sock, ours, theirs): self.sock, self.ours, self.theirs = sock, ours, theirs; self.una = self.nxt = random.getrandbits(32); self.rcv = 0; self.out = b''; self.window = MSS; self.up = self.eof = self.fin_sent = self.their_fin = False; self.sent_at = 0; self.repeat = []


class Lan:
    def __init__(self, path, console_port=4299, log=None):
        self.path, self.console_port, self.log, self.mac, self.wire, self.buf = str(path), console_port, log or (lambda s: None), None, None, b''; self.links = {}; self.address = None; self.asked = self.opened = 0; self.stopping = False
        self.server = socket.socket(socket.AF_UNIX); self.server.bind(self.path); self.server.listen()
        self.door = socket.create_server(('127.0.0.1', 0)); self.port = self.door.getsockname()[1]      # connecting here is connecting to the console
        self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()

    def close(self):
        self.stopping = True; self.thread.join(2)
        for s in (self.server, self.door, self.wire, *(l.sock for l in self.links.values())): s and s.close()

    # ---- frames ----
    def frame(self, kind, body, to=None):
        f = (to or self.mac or b'\xff' * 6) + MAC + struct.pack('>H', kind) + body; f = f.ljust(60, b'\0')
        try: self.wire.sendall(struct.pack('<H', len(f)) + f)
        except (OSError, AttributeError): pass
    def segment(self, l, flags, data=b'', seq=None, syn=False):
        opts = struct.pack('>BBH', 2, 4, MSS) if syn else b''; h = struct.pack('>HHIIBBHHH', l.ours, l.theirs, (l.nxt if seq is None else seq) & 0xffffffff, l.rcv, (5 + len(opts) // 4) << 4, flags, 65535, 0, 0) + opts + data
        c = checksum(ip(US) + ip(THEM) + struct.pack('>BBH', 0, 6, len(h)) + h); self.frame(0x800, packet(6, US, THEM, h[:16] + struct.pack('>H', c) + h[18:]))
    def udp(self, sport, dport, data, dst): self.frame(0x800, packet(17, US, dst, struct.pack('>HHHH', sport, dport, 8 + len(data), 0) + data), b'\xff' * 6 if dst == '255.255.255.255' else None)

    def received(self, f):
        self.mac = f[6:12]; kind = struct.unpack('>H', f[12:14])[0]; b = f[14:]
        if kind == 0x806 and b[6:8] == b'\0\1' and b[24:28] == ip(US): self.frame(0x806, struct.pack('>HHBBH', 1, 0x800, 6, 4, 2) + MAC + ip(US) + b[8:14] + b[14:18])
        if kind != 0x800: return
        b = b[:struct.unpack('>H', b[2:4])[0]]; body = b[(b[0] & 15) * 4:]
        if b[9] == 17 and struct.unpack('>H', body[2:4])[0] == 67: self.dhcp(body[8:])
        elif b[9] == 1 and body[0] == 8: r = b'\0\0\0\0' + body[4:]; self.frame(0x800, packet(1, US, THEM, r[:2] + struct.pack('>H', checksum(r)) + r[4:]))
        elif b[9] == 6: self.tcp(body, b[16:20])

    def dhcp(self, q):
        i, opt = 240, {}
        while i < len(q) and q[i] != 255:
            if q[i]: opt[q[i]] = q[i + 2:i + 2 + q[i + 1]]; i += 2 + q[i + 1]
            else: i += 1
        kind = opt.get(53, b'\0')[0]
        if kind not in (1, 3): return
        r = struct.pack('>BBBB', 2, 1, 6, 0) + q[4:8] + bytes(8) + ip(THEM) + ip(US) + bytes(4) + q[28:44] + bytes(192) + b'\x63\x82\x53\x63'
        for k, v in ((53, bytes([2 if kind == 1 else 5])), (54, ip(US)), (51, struct.pack('>I', 86400)), (1, ip('255.255.255.0')), (3, ip(US)), (6, ip(US))): r += bytes([k, len(v)]) + v
        self.udp(67, 68, r + b'\xff', '255.255.255.255')
        if kind == 3: self.address = THEM; self.asked += 1; self.log(f'the console took the address {THEM}')

    # ---- TCP ----
    def tcp(self, b, dst):
        theirs, ours, seq, ack, off, flags, window = struct.unpack('>HHIIBBH', b[:16]); data = b[(off >> 4) * 4:]; key = ours, theirs; l = self.links.get(key)
        if flags & RST:
            if l: self.log(f'the console refused or reset port {theirs}'); self.drop(key)
            return
        if flags & SYN and not flags & ACK:                                                        # the console calls us
            if l: self.drop(key)
            l = Link(None, ours, theirs); l.rcv = (seq + 1) & 0xffffffff
            try:
                if dst != ip(US): raise OSError('only this Mac can be reached')
                l.sock = socket.create_connection(('127.0.0.1', ours), 2); l.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError as e: self.log(f'the console called {socket.inet_ntoa(dst)}:{ours}: {e}'); self.segment(l, RST | ACK); return
            self.links[key] = l; l.window = window; self.segment(l, SYN | ACK, syn=True); l.nxt += 1; l.sent_at = time.time(); return
        if not l:
            if not flags & RST: l = Link(None, ours, theirs); l.rcv = (seq + len(data) + bool(flags & FIN)) & 0xffffffff; self.segment(l, RST | ACK, seq=ack)
            return
        l.window = window
        if flags & SYN: l.rcv = (seq + 1) & 0xffffffff; l.una = l.nxt = ack; self.opened += not l.up; l.up = True; self.segment(l, ACK); self.push(l); return
        if flags & ACK and less(l.una, ack) and not less(l.nxt & 0xffffffff, ack):
            n = (ack - l.una) & 0xffffffff
            if not l.up: n -= 1; l.up = True                                                       # our SYN used one number
            l.out = l.out[n:]; l.una = ack; l.sent_at = time.time()
        fresh = seq == l.rcv
        if fresh and data:
            try: l.sock.sendall(data)
            except OSError: l.eof = True
            l.rcv = (l.rcv + len(data)) & 0xffffffff
        if fresh and flags & FIN and not l.their_fin:
            l.their_fin = True; l.rcv = (l.rcv + 1) & 0xffffffff
            try: l.sock.shutdown(socket.SHUT_WR)
            except OSError: pass
        if data or flags & FIN: self.segment(l, ACK); now = time.time(); l.repeat = [now + .06, now + .25]
        if l.their_fin and l.fin_sent and l.una == l.nxt & 0xffffffff: self.drop(key); return
        self.push(l)

    def push(self, l, again=False):
        """Send what fits in the console's window. `again` starts over from the first byte not confirmed."""
        if not l.up: return
        if again: l.nxt = l.una; l.fin_sent = False
        while (at := (l.nxt - l.una) & 0xffffffff) < min(len(l.out), l.window): d = l.out[at:min(at + MSS, l.window)]; self.segment(l, ACK | PSH, d); l.nxt = (l.nxt + len(d)) & 0xffffffff; l.sent_at = time.time()
        if l.eof and not l.fin_sent and (l.nxt - l.una) & 0xffffffff == len(l.out): self.segment(l, FIN | ACK); l.nxt = (l.nxt + 1) & 0xffffffff; l.fin_sent = True; l.sent_at = time.time()
    def drop(self, key): l = self.links.pop(key); l.sock and l.sock.close()

    def run(self):
        while not self.stopping:
            busy = {l.sock: l for l in self.links.values() if not l.eof and len(l.out) < 1 << 18}; r, _, _ = select.select([self.server, self.door, *([self.wire] if self.wire else []), *busy], [], [], .05)
            for s in r:
                if s is self.server:
                    if self.wire: self.wire.close()
                    self.wire, _ = s.accept(); self.buf = b''; [self.drop(k) for k in list(self.links)]; self.log('the network adapter came up')
                elif s is self.door:
                    c, _ = s.accept(); c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); port = random.randrange(49152, 65000); l = Link(c, port, self.console_port); self.links[port, self.console_port] = l; self.segment(l, SYN, syn=True); l.nxt += 1; l.sent_at = time.time()
                elif s is self.wire:
                    try: b = s.recv(65536)
                    except OSError: b = b''
                    if not b: self.wire.close(); self.wire = None; self.log('the network adapter went down'); continue
                    self.buf += b
                    while len(self.buf) > 1 and len(self.buf) >= 2 + (n := struct.unpack('<H', self.buf[:2])[0]): f = self.buf[2:2 + n]; self.buf = self.buf[2 + n:]; self.received(f)
                elif (l := busy.get(s)) and s.fileno() >= 0:
                    try: b = s.recv(65536)
                    except OSError: b = b''
                    if b: l.out += b
                    else: l.eof = True
                    self.push(l)
            for l in list(self.links.values()):                                                    # the console drops frames while its adapter is busy, so say it again
                if l.repeat and time.time() > l.repeat[0]: l.repeat.pop(0); self.segment(l, ACK)      # a lost confirmation would cost the console seconds; twice more is too few to look like a request to resend
                if l.up and l.out and not l.window and time.time() - l.sent_at > .3: self.segment(l, ACK | PSH, l.out[:1], seq=l.una); l.sent_at = time.time()   # is there room again?
                if l.una != l.nxt & 0xffffffff and time.time() - l.sent_at > .3:
                    if l.up: self.push(l, again=True)
                    else: self.segment(l, SYN | (ACK if l.rcv else 0), seq=l.una, syn=True); l.sent_at = time.time()
