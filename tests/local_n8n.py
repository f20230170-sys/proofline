"""Opt-in smoke: installed n8n CLI + synthetic MIME + disposable loopback API only."""

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from test_batch import mail


def flow(name, url):
    spec = json.loads(Path(f"automation/{name}.json").read_text())
    assert not spec["active"]
    source = spec["nodes"][0]
    manual = dict(
        id="start",
        name="Synthetic replay",
        type="n8n-nodes-base.manualTrigger",
        typeVersion=1,
        parameters={},
        position=[-260, 0],
    )
    target = spec["nodes"][2 if name == "invoice" else 1]
    target["parameters"]["url"] = target["parameters"]["url"].replace(
        "http://api:8000/", url + "/"
    )
    assert target["parameters"]["url"].startswith(url + "/api/v1/")
    target["credentials"] = {
        "httpHeaderAuth": {"id": "proofLocalKey", "name": "Local test"}
    }
    if name == "invoice":
        msg, parts = mail()
        fake = dict(
            json=dict(messageId=msg),
            binary={
                f"attachment_{i}": dict(
                    fileName=filename,
                    mimeType=mime,
                    data=base64.b64encode(data).decode(),
                )
                for i, (filename, data, mime) in enumerate(parts)
            },
        )
        source.update(
            type="n8n-nodes-base.code",
            name=source["name"],
            typeVersion=2,
            parameters=dict(jsCode="return " + json.dumps([fake]) + ";"),
        )
        spec["nodes"].insert(0, manual)
        spec["connections"][manual["name"]] = {
            "main": [[dict(node=source["name"], type="main", index=0)]]
        }
    else:
        spec["connections"][manual["name"]] = spec["connections"].pop(source["name"])
        spec["nodes"][0] = manual
    spec["id"] = "proofLocal" + name
    return spec


def main():
    cli = shutil.which("n8n")
    if not cli:
        raise SystemExit("Install n8n separately and put its CLI on PATH")
    with TemporaryDirectory() as home:
        env = {
            k: os.environ[k]
            for k in ("PATH", "LANG", "LC_ALL", "TMPDIR")
            if k in os.environ
        }
        env.update(
            HOME=home,
            N8N_USER_FOLDER=home,
            N8N_DIAGNOSTICS_ENABLED="false",
            N8N_VERSION_NOTIFICATIONS_ENABLED="false",
            N8N_COMMUNITY_PACKAGES_ENABLED="false",
            N8N_TEMPLATES_ENABLED="false",
            N8N_PERSONALIZATION_ENABLED="false",
            N8N_LISTEN_ADDRESS="127.0.0.1",
            N8N_RUNNERS_BROKER_LISTEN_ADDRESS="127.0.0.1",
            N8N_RUNNERS_MODE="internal",
            N8N_LOG_LEVEL="info",
            N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS="true",
        )

        def call(*args):
            result = subprocess.run(
                [cli, *args],
                env=env,
                cwd=home,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=120,
            )
            if result.returncode:
                print(result.stdout[-1250:])
                raise RuntimeError("n8n failed")
            return result.stdout

        with closing(socket.socket()) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        key = "synthetic-local-only-not-a-credential"
        web = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "error",
            ],
            env={
                **env,
                "DATABASE_URL": f"sqlite:///{home}/flow.db",
                "WORKSPACE_KEY": key,
                "OMP_THREAD_LIMIT": "1",
            },
        )
        try:
            with httpx.Client(
                base_url=url, headers={"X-Workspace-Key": key}, trust_env=False
            ) as h:
                for _ in range(100):
                    try:
                        if h.get("/health").is_success:
                            break
                    except httpx.TransportError:
                        time.sleep(0.2)
                else:
                    raise RuntimeError("No loopback API")

                def load(command, data):
                    p = Path(home) / "fixture.json"
                    p.write_text(json.dumps(data))
                    call("import:" + command, "--input=" + str(p))

                load(
                    "credentials",
                    [
                        dict(
                            id="proofLocalKey",
                            name="Local test",
                            type="httpHeaderAuth",
                            data=dict(name="X-Workspace-Key", value=key),
                        )
                    ],
                )
                for name in ["invoice", "operations"]:
                    spec = flow(name, url)
                    load("workflow", spec)
                    for n in range(2):
                        output = call("execute", "--rawOutput", "--id=" + spec["id"])
                        data = json.loads(output[output.index("{\n") :])
                        result = data["data"]["resultData"]
                        name_last = spec["nodes"][-2 if name == "invoice" else -1][
                            "name"
                        ]
                        assert result["lastNodeExecuted"] == name_last
                        body = result["runData"][name_last][-1]["data"]["main"][0][0][
                            "json"
                        ]
                        if name == "invoice":
                            assert body["REUSED" if n else "ACCEPTED"] == 2
                            assert body["INVALID"] == body["needsAttention"] == 1
                        else:
                            assert body["localReceipts"].get("notification", 0) == (
                                0 if n else 2
                            )
                        print(name, n + 1, body, flush=True)
                rows = h.get("/api/v1/overview").raise_for_status().json()["jobs"]
                assert sorted(r["status"] for r in rows) == ["APPROVED", "REVIEW"]
                receipts = (
                    h.get("/api/v1/automation/receipts").raise_for_status().json()
                )
                assert sum(a["category"] == "notification" for a in receipts) == 2
                assert sum(a["category"] == "accounting" for a in receipts) == 1
                print(
                    "OK: two jobs, two notifications and one simulated accounting entry"
                )
        finally:
            web.terminate()
            web.wait(timeout=15)


if __name__ == "__main__":
    main()
