"""Shared-request replay for branching runs (R2, 2026-11-26).

Within one item, every chat request is keyed by (model key, full message list, every option). The first time a key
is requested the model is called and the outcome is stored, whether a reply or an exception; any later identical
request in the same item (in any arm) gets the stored outcome, and a stored exception is raised again, so the caller's
own failure handling runs exactly as for a real failure. Arms therefore share every call up to the point where their
requests diverge (plan, draft, checks of the draft, ...), and identical requests are answered once.
Each request is logged per arm with replayed True/False in request order.
"""
import json
from common import chat as _real_chat


class Replay:
    def __init__(self):
        self.store = {}
        self.log = []

    def new_arm(self):
        self.log = []

    def __call__(self, mkey, messages, **kw):
        key = json.dumps([mkey, messages, sorted(kw.items())], ensure_ascii=False, sort_keys=True)
        hit = key in self.store
        if not hit:
            try:
                self.store[key] = ("ok", _real_chat(mkey, messages, **kw))
            except Exception as e:
                self.store[key] = ("error", e)
        self.log.append(hit)
        kind, val = self.store[key]
        if kind == "error":
            raise val
        return val


def annotate(calls, log):
    """run_item appends exactly one call record per chat request, in order; mark replayed ones."""
    if len(calls) != len(log):
        raise SystemExit(f"ABORT: call log mismatch ({len(calls)} records vs {len(log)} requests)")
    for c, hit in zip(calls, log):
        c["replayed"] = hit
    return calls
