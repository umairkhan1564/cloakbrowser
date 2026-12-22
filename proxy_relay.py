"""
Local SOCKS5 relay — Chromium SOCKS5-auth support nahi karta, is liye hum ek
local (127.0.0.1) no-auth SOCKS5 listener chalate hain jo upstream authenticated
SOCKS5 proxy ko forward karta hai. Chromium socks5://127.0.0.1:<port> use karta
hai (koi auth nahi) -> full SOCKS5 + IPv6 support, fast. (Nstbrowser/AdsPower jaisa.)
"""

import asyncio
import socket
import threading


class Socks5Relay:
    def __init__(self, up_host: str, up_port: int, up_user: str = "", up_pass: str = ""):
        self.up = (up_host, int(up_port))
        self.up_user = up_user or ""
        self.up_pass = up_pass or ""
        self.loop = None
        self.server = None
        self.port = None
        self._thread = None

    def start(self, timeout: float = 5.0) -> int:
        ready = threading.Event()

        def run():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            try:
                self.server = self.loop.run_until_complete(
                    asyncio.start_server(self._handle, "127.0.0.1", 0))
                self.port = self.server.sockets[0].getsockname()[1]
            finally:
                ready.set()
            if self.server:
                self.loop.run_forever()

        self._thread = threading.Thread(target=run, name="socks-relay", daemon=True)
        self._thread.start()
        ready.wait(timeout)
        return self.port

    def stop(self):
        try:
            if self.loop and self.loop.is_running():
                self.loop.call_soon_threadsafe(self.loop.stop)
        except Exception:
            pass

    async def _handle(self, creader, cwriter):
        uwriter = None
        try:
            # ---- local SOCKS5 handshake (no auth) ----
            data = await creader.readexactly(2)
            nmethods = data[1]
            await creader.readexactly(nmethods)
            cwriter.write(b"\x05\x00")
            await cwriter.drain()

            # ---- client request: ver, cmd, rsv, atyp ----
            hdr = await creader.readexactly(4)
            atyp = hdr[3]
            if atyp == 1:
                a = await creader.readexactly(4); raw = b"\x01" + a
            elif atyp == 3:
                ln = (await creader.readexactly(1))[0]
                a = await creader.readexactly(ln); raw = b"\x03" + bytes([ln]) + a
            elif atyp == 4:
                a = await creader.readexactly(16); raw = b"\x04" + a
            else:
                cwriter.close(); return
            port_b = await creader.readexactly(2)

            # ---- connect upstream SOCKS5 + auth ----
            ureader, uwriter = await asyncio.open_connection(*self.up)
            uwriter.write(b"\x05\x01\x02")   # offer user/pass auth
            await uwriter.drain()
            resp = await ureader.readexactly(2)
            if resp[1] == 2:
                u = self.up_user.encode(); p = self.up_pass.encode()
                uwriter.write(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
                await uwriter.drain()
                ar = await ureader.readexactly(2)
                if ar[1] != 0:
                    cwriter.close(); uwriter.close(); return
            elif resp[1] not in (0, 2):
                cwriter.close(); uwriter.close(); return

            # ---- forward CONNECT to upstream ----
            uwriter.write(b"\x05\x01\x00" + raw + port_b)
            await uwriter.drain()
            ur = await ureader.readexactly(4)
            if ur[3] == 1:
                await ureader.readexactly(4)
            elif ur[3] == 3:
                ln = (await ureader.readexactly(1))[0]; await ureader.readexactly(ln)
            elif ur[3] == 4:
                await ureader.readexactly(16)
            await ureader.readexactly(2)
            ok = (ur[1] == 0)

            # ---- reply to client ----
            rep = 0 if ok else 5
            cwriter.write(bytes([5, rep, 0, 1, 0, 0, 0, 0, 0, 0]))
            await cwriter.drain()
            if not ok:
                cwriter.close(); uwriter.close(); return

            # ---- pipe both ways; jaise hi ek side khatam ho, dono band ----
            t1 = asyncio.ensure_future(self._pipe(creader, uwriter))
            t2 = asyncio.ensure_future(self._pipe(ureader, cwriter))
            await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
            for t in (t1, t2):
                if not t.done():
                    t.cancel()
        except Exception:
            pass
        finally:
            for w in (cwriter, uwriter):
                try:
                    if w:
                        w.close()
                except Exception:
                    pass

    async def _pipe(self, reader, writer):
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass
