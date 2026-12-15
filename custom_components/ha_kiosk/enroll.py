"""One TLS session per enrollment. No reusable key in the QR code."""
import asyncio
import hashlib
import hmac
import json
import re
import ssl
from .client import PORT, PairingError, receive


class Pending:
    writer = None
    timer = None

    async def begin(self, host, method, expected=None, port=PORT):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        # tls-unique is specified for TLS 1.2. Normal pinned sessions negotiate freely.
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.set_ciphers("ECDHE+AESGCM")
        try:
            async with asyncio.timeout(9):
                self.reader, self.writer = await asyncio.open_connection(
                    host, port, ssl=ctx, server_hostname="ha-kiosk")
                tls = self.writer.get_extra_info("ssl_object")
                self.pin = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
                if expected and self.pin != expected:
                    raise PairingError
                binding = tls.get_channel_binding()
                if not binding:
                    raise PairingError
                self.sid = hashlib.sha256(b"ha-kiosk-v2" + binding).hexdigest()
                self.code = f"{int(self.sid, 16) % 100000000:08d}"
                self.writer.write(json.dumps({"enroll": method}).encode() + b"\n")
                await self.writer.drain()
                result = await receive(self.reader)
                if not result.get("ready"):
                    raise PairingError
                self.timer = asyncio.get_running_loop().call_later(300, self.close)
        except BaseException:
            self.close()
            raise

    async def finish(self, secret=""):
        try:
            if not self.writer or self.writer.is_closing():
                raise PairingError
            if secret and not re.fullmatch(r"[0-9]{8}|[0-9a-f]{32}", secret):
                raise PairingError
            proof = hmac.new(secret.encode(), self.sid.encode(), hashlib.sha256).hexdigest()
            self.writer.write(json.dumps({"proof": proof}).encode() + b"\n")
            await self.writer.drain()
            result = await receive(self.reader)
            token = result.get("token")
            if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token):
                raise PairingError
            return self.pin + "." + token
        finally:
            self.close()

    def close(self):
        if self.timer:
            self.timer.cancel()
        if self.writer:
            self.writer.close()
