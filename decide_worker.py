"""Offline CPU worker. Only receives descriptions; never accesses the ledger or HTTP."""

import hashlib
import json
import sys
from pathlib import Path

# Only the published runtime files; do not execute code from a model snapshot.
REPOSITORY = "fastino/GLiNER2.5-Decide"
REVISION = "9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90"
ARTIFACTS = {
    "config.json": "501c6579278518e72dbba5a1f248b421dd5bfb13600db45d86c94c224368670b",
    "encoder_config/config.json": "bd32f1484ba5a199f7a63df44df3814b839fffcf6e64478323c4689868ef6015",
    "model.safetensors": "40a5a23ff860dc3dff426cecd1048cacdd29c648c96db209dad818e9686dc997",
    "special_tokens_map.json": "84ea70143f533d7e99b393d87f20010887a9ac2cba955828ef313886e4e83f4f",
    "tokenizer.json": "3ad87d9ffe669147063e70850927dd2da90249e2acc5c8527f1eb65df467bcc8",
    "tokenizer_config.json": "323199a4e946039410899f3779f2aa3eaef1500213c512727ad0f623d4f21309",
}


def verify_snapshot(directory):
    root = Path(directory)
    for name, expected in ARTIFACTS.items():
        with (root / name).open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError(f"Wrong model revision: {name}")


def load_model(directory):
    verify_snapshot(directory)
    import torch
    from gliner2 import AutoExtractor

    torch.set_num_threads(2)
    return (
        AutoExtractor.from_pretrained(directory, local_files_only=True).to("cpu").eval()
    )


def classify(model, text, products):
    # Single-label softmax over this request's distinct descriptions and a reject class.
    labels = products + ["none of these products"]
    result = model.classify_text(
        text,
        {"matching product": labels},
        include_confidence=True,
    )["matching product"]
    index = labels.index(result["label"])
    return dict(index=index, score=result["confidence"])


if __name__ == "__main__":
    # Reserve stdout for bounded responses, not library diagnostics.
    from contextlib import redirect_stdout

    with redirect_stdout(sys.stderr):
        if sys.argv[1:] == ["--install"]:
            from huggingface_hub import snapshot_download

            target = Path(sys.prefix) / "decide"
            snapshot_download(
                REPOSITORY,
                revision=REVISION,
                local_dir=target,
                allow_patterns=list(ARTIFACTS),
                token=False,
            )
            verify_snapshot(target)
            print("Verified", REPOSITORY, REVISION, target, file=sys.stderr)
            sys.exit(0)
        model = load_model(sys.argv[1])
    for request in sys.stdin:
        with redirect_stdout(sys.stderr):
            answer = classify(model, **json.loads(request))
        print(json.dumps(answer, allow_nan=False), flush=True)
