"""Single-head LangGraph threads. Only the control plane enters the graph.

Each graph invocation uses a fresh scratch saver. Export its native checkpoint
and interrupt writes into the *caller's* SQL transaction, never a second commit.
No pickle, invoice, command body, credentials or callable in the stored state.
"""

import hashlib
import json
import time
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Interrupt, RetryPolicy, interrupt
from sqlalchemy import text

VERSION = 1
MAX_LOSSES = 3


class Cursor(TypedDict):
    binding: str
    stage: str
    revision: int


def _wire(value):
    if not isinstance(value, Interrupt) or value.value != "review":
        raise ValueError("Unsupported checkpoint write")
    return dict(value=value.value, id=value.id)


def _restore(memory, cfg, snapshot):
    saved = json.loads(snapshot)
    if saved["version"] != VERSION:
        raise ValueError("Unsupported workflow version")
    ck = saved["checkpoint"]
    ref = memory.put(cfg, ck, saved["metadata"], ck["channel_versions"])
    for task, channel, values in saved["pending"]:
        if (
            channel != "__interrupt__"
            or len(values) != 1
            or values[0]["value"] != "review"
        ):
            raise ValueError("Unexpected pending write")
        memory.put_writes(ref, [(channel, tuple(Interrupt(**v) for v in values))], task)


def head(c, org, r):
    row = (
        c.execute(
            text("""select stage,revision,seq,snapshot from workflow_runs
                          where org=:org and job=:job"""),
            dict(org=org, job=r["id"]),
        )
        .mappings()
        .first()
    )
    expected = r.get("workflow_seq", 0)
    if (row["seq"] if row else 0) != expected or (
        row and row["revision"] != len(r["reviews"])
    ):
        raise ValueError("Mismatched workflow cursor")
    return row


def _route(state):
    return "wait" if state["stage"] == "wait" else END


def advance(org, r, previous, execute, *, review=False):
    """Advance exactly one business boundary. Only an authorised review can resume."""
    token = hashlib.sha256(json.dumps([org, r["id"], r["digest"]]).encode()).hexdigest()
    revision = len(r["reviews"])
    stage = previous["stage"] if previous else ("wait" if review else "parse")
    if stage not in (("wait",) if review else ("parse", "match", "post")):
        raise ValueError("Unexpected workflow step")
    memory = InMemorySaver()
    cfg = {"configurable": {"thread_id": token, "checkpoint_ns": ""}}
    builder = StateGraph(Cursor)

    def work(state):
        if (
            state["binding"] != token
            or state["stage"] != stage
            or state["revision"] != revision
        ):
            raise ValueError("Foreign or stale cursor")
        execute()
        return {
            "stage": {"parse": "match", "match": "post"}.get(stage, _destination(r)),
            "revision": len(r["reviews"]),
        }

    def gate(state):
        if interrupt("review") != "validated":
            raise ValueError("Missing review")
        return work(state)

    # Only retry transport failures on non-posting nodes. Business holds,
    # uncertain commits and validation failures are never retried in the graph.
    retry = RetryPolicy(
        initial_interval=0.05, max_attempts=3, jitter=False, retry_on=ConnectionError
    )
    builder.add_node("parse", work, retry_policy=retry)
    builder.add_node("match", work, retry_policy=retry)
    builder.add_node("post", work)
    builder.add_node("wait", gate)
    builder.add_conditional_edges(START, lambda s: s["stage"])
    builder.add_edge("parse", "match")
    builder.add_edge("match", "post")
    for node in ("post", "wait"):
        builder.add_conditional_edges(node, _route)
    graph = builder.compile(checkpointer=memory, interrupt_after=["parse", "match"])
    arg = None
    if previous:
        _restore(memory, cfg, previous["snapshot"])
        before = graph.get_state(cfg)
        if (
            before.next != (stage,)
            or before.values != dict(binding=token, stage=stage, revision=revision)
            or bool(before.interrupts) != review
        ):
            raise ValueError("Checkpoint does not match job")
    else:
        # First invocation, including a pre-migration REVIEW with no prior thread.
        arg = dict(binding=token, stage=stage, revision=revision)
    if review:
        if not previous:
            graph.invoke(arg, cfg, durability="sync")
        arg = Command(resume="validated")
    graph.invoke(arg, cfg, durability="sync")
    state = graph.get_state(cfg)
    saved = memory.get_tuple(cfg)
    dest = state.values["stage"]
    if state.next != (() if dest == "done" else (dest,)) or bool(state.interrupts) != (
        dest == "wait"
    ):
        raise ValueError("Invalid boundary")
    snapshot = json.dumps(
        dict(
            version=VERSION,
            checkpoint=saved.checkpoint,
            metadata=saved.metadata,
            pending=saved.pending_writes,
        ),
        default=_wire,
        allow_nan=False,
    )
    return dest, snapshot


def _destination(r):
    return "wait" if r["status"] == "REVIEW" else "done"


def save(c, org, r, result):
    stage, snapshot = result
    seq = r.get("workflow_seq", 0) + 1
    params = dict(
        org=org,
        job=r["id"],
        seq=seq,
        stage=stage,
        revision=len(r["reviews"]),
        snapshot=snapshot,
        attempt=r.get("attempt", 0),
        occurred=time.time(),
    )
    written = c.execute(
        text("""insert into workflow_runs(org,job,seq,stage,revision,snapshot)
             values(:org,:job,:seq,:stage,:revision,:snapshot)
             on conflict(org,job) do update set seq=:seq,stage=:stage,
             revision=:revision,snapshot=:snapshot where workflow_runs.seq=:seq-1"""),
        params,
    )
    if written.rowcount != 1:
        raise ValueError("Workflow advanced elsewhere")
    c.execute(
        text("""insert into workflow_events(org,job,seq,stage,revision,attempt,occurred)
                      values(:org,:job,:seq,:stage,:revision,:attempt,:occurred)"""),
        params,
    )
    r["workflow_seq"] = seq
