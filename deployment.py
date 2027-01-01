"""Local synthetic deployment contracts and offline, operator-only preflight."""

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx

import bge_worker
import decide_worker
import local_readers as readers

ROOT = Path(__file__).resolve().parent
PROFILES = {"lightweight", "recommended", "evaluation"}


def validate(records, dialect):
    profile = os.getenv("PROOFLINE_DEPLOYMENT")
    if profile is None:  # Existing native modes have their own configuration.
        return
    if profile not in PROFILES or not records:
        raise RuntimeError("Deployment requires a known profile and individual sign-in")
    if any(
        os.getenv(k)
        for k in (
            "OPENAI_API_KEY",
            "GROQ_API_KEY",
            "TYPESAFE_API_KEY",
            "NOTIFY_URL",
            "LANGSMITH_API_KEY",
            "LANGCHAIN_API_KEY",
            "WORKSPACE_KEY",
            "MANAGER_KEY",
        )
    ):
        raise RuntimeError(
            "Local profiles do not accept shared keys or external integrations"
        )
    if any(
        os.getenv(name, "").lower() not in ("", "false", "0")
        for name in (
            "LANGSMITH_TRACING",
            "LANGCHAIN_TRACING_V2",
        )
    ):
        raise RuntimeError("Disable tracing before starting a synthetic profile")
    light = profile == "lightweight"
    reader = os.getenv("PROOFLINE_READER", "off")
    expected_ocr = "mobile" if profile == "evaluation" else "tesseract"
    if (
        os.getenv("PROOFLINE_READER_BUDGET", "1") != "1"
        or readers.ocr_backend() != expected_ocr
    ):
        raise RuntimeError("Check OCR and the single-call reader budget")
    external = os.getenv("EXTERNAL_WORKER", "0")
    embeddings = os.getenv("EMBEDDINGS", "0")
    if light:
        valid = (
            dialect == "sqlite"
            and external == "0"
            and embeddings == "0"
            and reader == "off"
            and not os.getenv("PROOFLINE_DECIDE_DIR")
        )
    else:
        valid = (
            dialect == "postgresql"
            and external == "1"
            and embeddings == "1"
            and reader in (readers.TEXT, readers.VISION)
            and os.getenv("PROOFLINE_DECIDE_DIR")
            and os.getenv("PROOFLINE_BGE_DIR")
        )
    if not valid:
        raise RuntimeError(
            "Check database, worker and local models for this deployment"
        )


def ollama():
    # Same loopback and exact model as the reader. Never pull, generate or follow redirects.
    response = httpx.get(
        readers.CHAT.rsplit("/", 1)[0] + "/tags",
        timeout=3,
        trust_env=False,
        follow_redirects=False,
    )
    response.raise_for_status()
    return any(
        item.get("name") == readers.NUEXTRACT for item in response.json()["models"]
    )


def packages(python, *names):
    result = subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            "import sys; from importlib.metadata import version; "
            "[version(name) for name in sys.argv[1:]]",
            *names,
        ],
        timeout=10,
        capture_output=True,
    )
    return result.returncode == 0


def checkpoint(variable, name, verify, package):
    directory = Path(os.environ[variable]).expanduser().resolve(strict=True)
    if directory.name != name or not packages(
        directory.parent / "bin/python", package, "torch"
    ):
        return False
    verify(directory)
    return True


def tesseract():
    result = subprocess.run(
        ["tesseract", "--list-langs"], timeout=5, capture_output=True
    )
    return result.returncode == 0 and b"eng" in result.stdout.splitlines()


def inspect_models():
    checks = {"tesseract": tesseract}
    if readers.ocr_backend() == "mobile":
        checks["mobile"] = lambda: packages(
            ROOT / ".venv-ocr/bin/python", "rapidocr-onnxruntime", "onnxruntime"
        )
    if os.getenv("PROOFLINE_READER") in (readers.TEXT, readers.VISION):
        checks["ollama"] = ollama
    if os.getenv("EMBEDDINGS") == "1":
        checks["bge"] = lambda: checkpoint(
            "PROOFLINE_BGE_DIR", "bge", bge_worker.verify, "sentence-transformers"
        )
    if os.getenv("PROOFLINE_DECIDE_DIR"):
        checks["decide"] = lambda: checkpoint(
            "PROOFLINE_DECIDE_DIR", "decide", decide_worker.verify_snapshot, "gliner2"
        )
    status = {}
    for name, probe in checks.items():
        try:
            status[name] = "available" if probe() else "missing"
        except Exception:
            status[name] = "unavailable"
    return status


if __name__ == "__main__":
    checks = inspect_models()
    print(json.dumps(checks))
    sys.exit(int(any(v != "available" for v in checks.values())))
