"""Local HTTPS exercise. Run python -B scripts/https_concurrency.py with dev deps and cryptography.
All traffic stays on loopback. Real ASGI app and routing, offline pipeline dependencies.
"""
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time


def certificate():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]), False)
            .sign(key, hashes.SHA256()))
    Path("local.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    Path("local.key").write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                  serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


async def exercise(base, cases):
    import httpx
    context = ssl.create_default_context(cafile="local.pem")
    rows = []
    async with AsyncExitStack() as stack:
        clients = [await stack.enter_async_context(httpx.AsyncClient(
            base_url=base, verify=context, trust_env=False, timeout=15)) for _ in range(10)]
        pages = await asyncio.gather(*(client.get("/ui") for client in clients))
        assert all(p.status_code == 200 and "Secure" in p.headers["set-cookie"] for p in pages)
        assert len({c.cookies["arsha_quota"] for c in clients}) == 10
        for path, mime in [("/static/app.js", "javascript"), ("/static/style.css", "text/css")]:
            asset = await clients[0].get(path)
            assert asset.status_code == 200 and mime in asset.headers["content-type"]
        ready = await clients[0].get("/health/ready")
        assert ready.status_code == 503 and ready.json()["structured_data_ready"]
        tls = pages[0].extensions["network_stream"].get_extra_info("ssl_object")
        print("HTTPS", tls.version(), "10 unique sessions, assets OK, offline readiness", ready.status_code)

        async def ask(i):
            question, language, capability, fragment = cases[i]
            start = time.perf_counter()
            result = await clients[i].post("/ask", json={"question": question, "language": "auto"})
            elapsed = round((time.perf_counter() - start) * 1000)
            body = result.json()
            if result.status_code == 200:
                assert body["capability"] == capability and body["metadata"]["language"] == language
                assert fragment.lower() in body["answer"].lower()
            else:
                assert result.status_code == 503 and body["metadata"]["error_type"] == "inference_busy"
                assert result.headers["retry-after"] == "5"
            rows.append((result.headers["x-request-id"], result.status_code))
            return i, result.status_code, elapsed

        async def wave(ids):
            pending = asyncio.gather(*(ask(i) for i in ids))
            await asyncio.sleep(.15)
            live = await clients[0].get("/health/live")
            assert live.status_code == 200
            results = await pending
            busy = [i for i, status, ms in results if status == 503]
            print("concurrent", len(ids), "success", len(ids)-len(busy), "busy", len(busy),
                  "live_ms", round(live.elapsed.total_seconds()*1000),
                  "success_ms", [ms for _,status,ms in results if status == 200],
                  "busy_ms", [ms for _,status,ms in results if status == 503])
            return busy

        assert not await wave([0])
        assert not await wave([1, 2])
        third = await wave(range(3))
        assert len(third) == 1
        await asyncio.sleep(5)
        assert not await wave(third)
        five = await wave(range(5))
        assert len(five) == 3
        await asyncio.sleep(5)
        waiting = await wave(range(10))
        assert len(waiting) == 8
        await asyncio.sleep(5)
        for pair in range(0, len(waiting), 2):
            assert not await wave(waiting[pair:pair+2])
        return rows


def local():
    assert Path.cwd() == Path(os.environ["ARSHA_AUDIT_COPY"]) and Path.cwd().name.startswith(".audit-")
    import uvicorn
    from scripts.bootstrap import prepare_structured
    from src import api, request_timing
    from tests.test_chat_report_separation import CASES, offline_chat_pipeline
    prepare_structured(False)
    certificate()

    def answer(question, language, request_id, user_context):
        time.sleep(.75)  # Controlled overlap, not an estimate of model latency.
        return offline_chat_pipeline(question).answer(question, language, request_id=request_id,
                                                      user_context=user_context)

    api._answer_with_pipeline = answer
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(api.app, ssl_keyfile="local.key", ssl_certfile="local.pem",
                                               access_log=False, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            rows = asyncio.run(exercise("https://127.0.0.1:" + str(sock.getsockname()[1]), CASES))
        finally:
            server.should_exit = True
            thread.join(10)
    logs = [json.loads(line) for line in request_timing._LOG.read_text().splitlines()]
    assert len(rows) == len(logs) == len(set(key for key, _ in rows))
    assert all(row["response_complete"] for row in logs)
    assert dict(rows) == {row["request_id"]: row["status"] for row in logs}
    print("Matched HTTP outcomes:", len(rows))


if __name__ == "__main__":
    if sys.argv[1:] == ["--isolated"]:
        local()
    else:
        from deployment_audit import ROOT, stage
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as name:
            env = stage(Path(name))
            env["ARSHA_PRELOAD_PIPELINE"] = "0"
            sys.exit(subprocess.call([sys.executable, "-B", "-m", "scripts.https_concurrency",
                                      "--isolated"], cwd=name, env=env))
