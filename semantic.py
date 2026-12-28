"""Local-only BGE and scoped passage retrieval. Queries are never cached in SQL."""

import atexit
import hashlib
import json
import os
import select
import subprocess
import threading
from pathlib import Path

import numpy as np
from sqlalchemy import bindparam, text

from bge_worker import DIM, REVISION


class Encoder:
    """Serial CPU sidecar. Keep model dependencies and credentials out of the worker."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.folder = None

    def close(self):
        if self.process:
            proc, self.process = self.process, None
            proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()

    def encode(self, query, docs):
        if not self.lock.acquire(timeout=4):
            raise TimeoutError
        try:
            folder = (
                Path(os.environ["PROOFLINE_BGE_DIR"]).expanduser().resolve(strict=True)
            )
            if folder.name != "bge":
                raise ValueError("Expected isolated bge directory")
            if self.folder != folder:
                self.close()
                self.folder = folder
            if not self.process:
                self.process = subprocess.Popen(
                    [
                        str(folder.parent / "bin/python"),
                        "-I",
                        str(Path(__file__).with_name("bge_worker.py")),
                        str(folder),
                    ],
                    env={
                        "PATH": os.defpath,
                        "HF_HUB_OFFLINE": "1",
                        "HF_HUB_DISABLE_TELEMETRY": "1",
                        "TOKENIZERS_PARALLELISM": "false",
                        "OMP_NUM_THREADS": "2",
                        "MKL_NUM_THREADS": "2",
                    },
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
            pipe = self.process
            results = []
            for start in range(0, max(1, len(docs)), 48):
                subset = docs[start : start + 48]
                pipe.stdin.write(
                    json.dumps([query[:512], [s[:1600] for s in subset]]).encode()
                    + b"\n"
                )
                pipe.stdin.flush()
                if not select.select([pipe.stdout], [], [], 40)[0]:
                    raise TimeoutError
                vectors = checked(
                    json.loads(pipe.stdout.readline(2_000_000)), len(subset) + 1
                )
                results.extend(vectors if start == 0 else vectors[1:])
            return np.asarray(results)
        except Exception:
            self.close()
            raise
        finally:
            self.lock.release()


worker = Encoder()
atexit.register(worker.close)


def checked(data, n):
    a = np.array(data, dtype=np.float32)
    if (
        a.shape != (n, DIM)
        or not np.isfinite(a).all()
        or not np.allclose(np.linalg.norm(a, axis=1), 1, atol=0.001)
    ):
        raise ValueError("Expected unit-length BGE vectors")
    return a


def digest(doc):
    return hashlib.sha256(doc.encode()).hexdigest()


def indexed(c):
    return c.dialect.name == "postgresql" and bool(
        c.execute(text("select to_regclass('retrieval_vectors')")).scalar()
    )


def scores(c, org, corpus, query, passages, model):
    """Only the caller's eligible fingerprints may be returned. Never index invoice text."""
    documents = {digest(t): t for t in passages}
    if not query.strip() or not documents:
        return {}, "empty"
    params = dict(org=org, corpus=corpus, model=REVISION)
    where = "org=:org and corpus=:corpus and model=:model and fingerprint in :ids"
    ids = bindparam("ids", expanding=True)
    use_pg = indexed(c)
    cached = set()
    if use_pg:
        cached = set(
            c.execute(
                text(
                    "select fingerprint from retrieval_vectors where " + where
                ).bindparams(ids),
                dict(params, ids=list(documents)),
            ).scalars()
        )
    missing = [k for k in documents if k not in cached]
    array = checked(
        model.encode(query, [documents[k] for k in missing]), len(missing) + 1
    )
    if not use_pg:
        values = dict(zip(missing, (array[1:] @ array[0]).tolist(), strict=True))
        backend = "local-cosine"
    else:
        if missing:
            c.execute(
                text("""insert into retrieval_vectors(org,corpus,model,fingerprint,embedding)
                values(:org,:corpus,:model,:key,cast(:v as vector)) on conflict do nothing"""),
                [
                    dict(params, key=k, v=json.dumps(a.tolist()))
                    for k, a in sorted(zip(missing, array[1:], strict=True))
                ],
            )
        args = dict(params, ids=list(documents), v=json.dumps(array[0].tolist()))
        distance = "embedding <=> cast(:v as vector)"
        sql = f"select fingerprint,1-({distance}) as similarity from retrieval_vectors where {where}"
        # Small filtered groups: exact cosine. HNSW may underfill a selective filter.
        top = len(documents)
        rows = c.execute(
            text(sql + f" order by {distance} limit :k").bindparams(ids),
            dict(args, k=top),
        ).all()
        if len(rows) < top:
            rows = c.execute(
                text(
                    sql + " order by similarity desc, fingerprint limit :k"
                ).bindparams(ids),
                dict(args, k=top),
            ).all()
        values = dict(rows)
        backend = "pgvector"
    if not all(np.isfinite(v) and abs(v) <= 1.0001 for v in values.values()):
        raise ValueError("Malformed stored embedding")
    return {documents[k]: round(float(v), 5) for k, v in values.items()}, backend
