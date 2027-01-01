"""Exercise the Mac launcher with a disposable home, dummy secret and stub CLI."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_preview_reader_file(tmp_path):
    # A read-only Compose service cannot materialise an environment secret.
    overlay = (ROOT / "compose.preview-groq.yaml").read_text()
    base = (ROOT / "compose.public-groq.yaml").read_text()
    assert "secrets:" not in overlay
    assert "file: ${DEMO_GROQ_FILE:" in base and "read_only: true" in base
    assert "secrets: [groq_key]" in base
    models = tmp_path / "cached"
    models.mkdir()
    docker = tmp_path / "docker"
    docker.write_text(
        """#!/usr/bin/env bash
set -eu
test -z "${GROQ_API_KEY+x}"
if [[ " $* " == *' compose '* && " $* " == *' up '* && " $* " == *' groq-reader '* ]]; then
  test -s "$DEMO_GROQ_FILE"
  test -r "$DEMO_GROQ_FILE"
  test "${!#}" = groq-reader
  echo "reader restarted"
fi
"""
    )
    curl = tmp_path / "curl"
    curl.write_text(
        "#!/usr/bin/env bash\necho '"
        + json.dumps({"publicDemo": True, "pdfUploads": True, "groqReader": True})
        + "'\n"
    )
    for cli in (docker, curl):
        cli.chmod(0o700)
    env = {
        "PATH": str(tmp_path) + os.pathsep + os.defpath,
        "HOME": str(tmp_path),
        "PROOFLINE_DECIDE_DIR": str(models),
        "PROOFLINE_BGE_DIR": str(models),
    }
    script = ["bash", str(ROOT / "preview-demo.sh")]
    secret = tmp_path / ".config/proofline-preview/preview.secret"
    for supplied in (False, True):
        token = "gsk_" + ("q" if supplied else "r") * 32
        result = subprocess.run(
            script + ["groq"],
            env={**env, **({"GROQ_API_KEY": token} if supplied else {})},
            input="" if supplied else token + "\n",
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        assert "reader restarted" in result.stdout
        assert token not in result.stdout + result.stderr
        assert secret.parent.stat().st_mode & 0o777 == 0o700
        assert secret.stat().st_mode & 0o777 == 0o444
        assert secret.read_text() == token
        assert not list(secret.parent.glob(".reader.*"))
    subprocess.run(script + ["down"], env=env, check=True, timeout=10)
    assert not secret.exists()
