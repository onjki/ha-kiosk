"""HA Kiosk v1. Authenticate only after checking the out-of-band certificate pin."""
import asyncio
import hashlib
import hmac
import json
import re
import ssl

PORT = 8097


class PairingError(Exception):
    pass


async def connect(host, pairing, port=PORT):
    if not re.fullmatch(r"[a-f0-9]{64}\.[a-f0-9]{64}", pairing):
        raise PairingError
    pin, token = pairing.split(".")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # A self-signed, per-tablet leaf is pinned below before any secret is sent.
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    async with asyncio.timeout(10):
        r, w = await asyncio.open_connection(host, port, ssl=ctx, server_hostname="ha-kiosk")
        try:
            cert = w.get_extra_info("ssl_object").getpeercert(binary_form=True)
            if not hmac.compare_digest(hashlib.sha256(cert).hexdigest(), pin):
                raise PairingError
            w.write(json.dumps({"token": token}).encode() + b"\n")
            await w.drain()
            msg = await receive(r)
            if msg.get("error") == "auth":
                raise PairingError
            return r, w, msg["state"]
        except BaseException:
            w.close()
            raise


async def receive(reader):
    line = await asyncio.wait_for(reader.readline(), 40)
    if not line:
        raise ConnectionError("Tablet disconnected")
    return json.loads(line)
