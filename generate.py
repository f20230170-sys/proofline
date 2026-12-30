"""Paths and schema for the active synthetic register."""

from pathlib import Path

root = Path(__file__).parent / "samples"
header = "vendor_id,vendor,status,po,po_status,currency,sku,description,quantity,price,prior_qty,prior_net".split(
    ","
)

if __name__ == "__main__":
    from tools.dock import build

    build(root)
