"""A loopback heartbeat receiver and separate Postfix SMTP capture for disaster rehearsal."""

import asyncio
import json
import shutil
import sys
import time
import uuid
from datetime import UTC, datetime
from email import message_from_bytes
from pathlib import Path
from urllib.request import urlopen

base = Path("ops/.local")
last = 0.0
sent = False
reported = ""


async def smtp(reader, writer):
    writer.write(b"220 sink.yont-io.invalid ESMTP\r\n")
    await writer.drain()
    try:
        while line := await reader.readline():
            upper = line.upper()
            if upper.startswith((b"EHLO", b"HELO")):
                resp = b"250 sink.yont-io.invalid"
            elif upper.startswith(b"MAIL FROM:"):
                resp = b"250 OK"
            elif upper.startswith(b"RCPT TO:"):
                resp = (
                    b"250 OK"
                    if any(
                        recipient in upper for recipient in (b"<WATCH@YONT-IO.INVALID>", b"<WATCH@YONT-IO.TEST>")
                    )
                    else b"550 test destination only"
                )
            elif upper.startswith(b"DATA"):
                writer.write(b"354 End with dot\r\n")
                await writer.drain()
                raw = bytearray()
                while (chunk := await reader.readline()) not in (b".\r\n", b""):
                    if len(raw) > 65536:
                        raise ValueError("unexpected mail size")
                    raw.extend(chunk)
                msg = message_from_bytes(raw)
                with (base / "heartbeat-mail.ndjson").open("a") as f:
                    f.write(
                        json.dumps(
                            {
                                "observed_at": datetime.now(UTC).isoformat(),
                                "subject": msg["Subject"],
                                "message_id": msg["Message-ID"],
                            }
                        )
                        + "\n"
                    )
                resp = b"250 captured"
            elif upper.startswith(b"QUIT"):
                writer.write(b"221 bye\r\n")
                await writer.drain()
                break
            else:
                resp = b"250 OK"
            writer.write(resp + b"\r\n")
            await writer.drain()
    finally:
        writer.close()


async def beat(reader, writer):
    global last, sent
    try:
        if await reader.readline() == b"yont.io synthetic heartbeat\n":
            last = time.monotonic()
            sent = False
            writer.write(b"ok\n")
            await writer.drain()
    finally:
        writer.close()


async def watchdog():
    global sent
    ttl = 5
    while True:
        await asyncio.sleep(0.5)
        if last and not sent and time.monotonic() - last > ttl:
            mid = f"<{uuid.uuid4()}@watcher.yont-io.invalid>"
            mail = f"To: watch@yont-io.invalid\nFrom: watchdog@yont-io.invalid\nSubject: yont.io missed independent heartbeat\nMessage-ID: {mid}\n\nNo synthetic service heartbeat for {ttl}s.\n"
            docker = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
            process = await asyncio.create_subprocess_exec(
                docker,
                "exec",
                "-i",
                "yont-io-private-utility-postfix-1",
                "sendmail",
                "-i",
                "-f",
                "watchdog@yont-io.invalid",
                "watch@yont-io.invalid",
                stdin=asyncio.subprocess.PIPE,
            )
            await process.communicate(mail.encode())
            if process.returncode == 0:
                sent = True
                (base / "heartbeat-sent.json").write_text(
                    json.dumps({"message_id": mid, "ttl": ttl, "after_seconds": time.monotonic() - last})
                    + "\n"
                )


async def run():
    async with (
        await asyncio.start_server(smtp, "127.0.0.1", 59125),
        await asyncio.start_server(beat, "127.0.0.1", 59126),
    ):
        await watchdog()


async def emit(duration):
    for _ in range(duration):
        with urlopen("http://127.0.0.1:58100/health/ready", timeout=2) as response:
            assert response.status == 200
        reader, writer = await asyncio.open_connection("127.0.0.1", 59126)
        writer.write(b"yont.io synthetic heartbeat\n")
        await writer.drain()
        assert await reader.readline() == b"ok\n"
        writer.close()
        await writer.wait_closed()
        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(emit(int(sys.argv[2])) if sys.argv[1] == "emit" else run())
