"""Pinned BGE-small CPU runtime, separate from the API environment."""

import hashlib
import json
import sys
from pathlib import Path

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
DIM = 384
PREFIX = "Represent this sentence for searching relevant passages: "
ARTIFACTS = {
    "1_Pooling/config.json": "d1caf60c96f5fba2157c0c26b76d80818fad6cf0b8eb5e73ec372ff9818eba5c",
    "config.json": "094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750",
    "config_sentence_transformers.json": "940d5f50db195fa6e5e6a4f122c095f77880de259d74b14a65779ed48bdd7c56",
    "model.safetensors": "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad",
    "modules.json": "84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf",
    "sentence_bert_config.json": "84e39fda68ccbff05bfa723ae9c0e70e23e2ec373b76e0f8c6e71af72a693cbf",
    "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}


def verify(directory):
    for name, expected in ARTIFACTS.items():
        with (Path(directory) / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("Unverified file: " + name)


def install():
    from huggingface_hub import snapshot_download

    target = Path(sys.prefix) / "bge"
    snapshot_download(
        MODEL,
        revision=REVISION,
        allow_patterns=list(ARTIFACTS),
        local_dir=target,
        token=False,
    )
    verify(target)
    print("Verified", MODEL, REVISION, target, file=sys.stderr)


def serve(folder):
    verify(folder)
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(
        folder, local_files_only=True, trust_remote_code=False, device="cpu"
    )
    if model.get_embedding_dimension() != DIM:
        raise ValueError("Unexpected embedding width")
    for request in sys.stdin:
        query, passages = json.loads(request)
        texts = [PREFIX + query, *passages]
        vectors = model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False, batch_size=32
        )
        print(json.dumps(vectors.tolist(), allow_nan=False), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    else:
        serve(sys.argv[1])
