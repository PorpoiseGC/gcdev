"""A stand-in for a console running Swiss: receives a program the way Swiss's wiiload.c does, then runs it in a Dolphin with a network adapter. Everything after that is the real path."""
import socket, struct, threading, zlib


class FakeSwiss:
    def __init__(self, project, sd=None):
        self.project, self.sd, self.machine, self.problem = project, sd, None, None
        self.server = socket.create_server(('127.0.0.1', 0)); self.port = self.server.getsockname()[1]; threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        from .session import Dolphin
        try:
            c, _ = self.server.accept(); f = c.makefile('rb'); magic, version, args, deflated, inflated = struct.unpack('>4sHHII', f.read(16))
            if magic != b'HAXX' or version != 5: self.problem = 'wrong header'; return
            body = zlib.decompress(f.read(deflated)); argv = f.read(args); c.close()
            if len(body) != inflated or len(argv) != args or not argv.endswith(b'\0'): self.problem = 'sizes do not match'; return
            path = self.project.out / 'rehearsal'; path.mkdir(parents=True, exist_ok=True); path /= 'received.elf'; path.write_bytes(body)
            self.machine = Dolphin(self.project, path, label='rehearsal-machine', video=False, quiet=True, bba=True, sd=self.sd); self.machine.start()
        except Exception as e: self.problem = repr(e)

    def close(self):
        self.server.close()
        if self.machine: self.machine.stop(); self.machine.pump(); self.machine.report(None, 0)
