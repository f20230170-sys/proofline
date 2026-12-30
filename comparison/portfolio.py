"""Summarise recorded paths, not expected outcomes or inferred provider success."""

from collections import Counter


def coverage(rows):
    def reader_calls(row):
        return [
            call
            for call in row["calls"]
            if call.get("model") in ("nuextract3", "nuextract3-image")
        ]

    def count(condition):
        return sum(bool(condition(row)) for row in rows)

    def order_advice(row):
        return any(call.get("model") == "GLiNER2.5-Decide" for call in row["calls"])

    return {
        "invoices": len(rows),
        "decisions": dict(Counter(row["status"] for row in rows)),
        "cacheHits": count(lambda row: row["cached"]),
        "ocr": count(lambda row: not row["cached"] and row["insights"]["ocr"]),
        "readerAttempts": sum(len(reader_calls(row)) for row in rows),
        "readerResponses": sum(
            call.get("status") == 200 for row in rows for call in reader_calls(row)
        ),
        "semanticOrders": count(
            lambda row: row["insights"]["retrieval"] in ("local-cosine", "pgvector")
        ),
        "orderAdviceAttempts": count(order_advice),
        "readerAndAdvice": count(lambda row: reader_calls(row) and order_advice(row)),
        "semanticPolicy": count(lambda row: row["insights"]["semantic_citations"] > 0),
    }
