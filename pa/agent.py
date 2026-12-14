"""Claude works one referral in the payer portal with the browser tools, then finishes with a route.

The loop is plain tool use: read the fax, read the screen, act on it, attach pages, ask a person to
approve the review screen, submit, read the decision, finish. pa/browser.py enforces the approval gate.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

MODEL = os.environ.get("PA_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("PA_EFFORT", "medium")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6        # USD per token, list price
PRICE_CACHE_W, PRICE_CACHE_R = 5.0 / 1e6, 0.4 / 1e6
MAX_TURNS = 30
ROOT = Path(__file__).resolve().parent.parent

ROUTES = ["submit", "send_back", "no_pa_needed", "other_payer", "already_on_file", "staff_review"]
MISSING = ["order_unsigned", "f2f_too_old", "cane_walker_not_addressed", "atp_eval_missing",
           "prss_program_month_missing", "prss_criteria_not_met", "knee_laxity_exam_missing"]

TOOLS = [
    {"name": "read_packet", "description": "Read every page of the faxed referral, as text, with page numbers.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "read_screen", "description": "Read the portal screen as it is now. Controls carry refs like [e7]; refs change after every page load.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "act", "description": "Do one or more things on the current screen in order: click a link or button, fill a textbox, select an option by its text, check or uncheck a box. Returns the screen afterwards.",
     "input_schema": {"type": "object", "properties": {"actions": {"type": "array", "items": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["click", "fill", "select", "check", "uncheck"]},
         "ref": {"type": "string"}, "value": {"type": "string"}}, "required": ["action", "ref"]}}}, "required": ["actions"]}},
    {"name": "attach_pages", "description": "Attach fax pages to a file upload control, as one PDF. Replaces anything chosen before.",
     "input_schema": {"type": "object", "properties": {"ref": {"type": "string"}, "pages": {"type": "array", "items": {"type": "integer"}}}, "required": ["ref", "pages"]}},
    {"name": "request_staff_approval", "description": "Ask the intake lead to approve the request on the open review screen. Required before Submit request.",
     "input_schema": {"type": "object", "properties": {
         "summary": {"type": "string", "description": "Two or three sentences: what is being requested, for whom, and why it should be affirmed."},
         "pages_attached": {"type": "array", "items": {"type": "integer"}},
         "checks_done": {"type": "string", "description": "What you checked: eligibility, existing requests, same or similar, each documentation rule."}},
         "required": ["summary", "pages_attached", "checks_done"]}},
    {"name": "finish", "description": "End the referral. Call exactly once.",
     "input_schema": {"type": "object", "properties": {
         "route": {"type": "string", "enum": ROUTES},
         "missing": {"type": "array", "items": {"type": "string", "enum": MISSING}, "description": "send_back only: every code that applies."},
         "par_id": {"type": "string", "description": "submit or already_on_file: the request id exactly as the portal shows it."},
         "decision": {"type": "string", "description": "submit or already_on_file: the decision or status exactly as the portal shows it."},
         "utn": {"type": "string", "description": "The UTN exactly as the portal shows it, if there is one."},
         "office_message": {"type": "string", "description": "send_back only: the message to the referring office."},
         "note_to_staff": {"type": "string", "description": "Two or three sentences for the intake team."}},
         "required": ["route", "missing", "note_to_staff"]}},
]


def system_prompt() -> str:
    sop = (ROOT / "data" / "sop.md").read_text(encoding="utf-8")
    return f"""You are the prior authorization specialist at a home medical equipment supplier. You work faxed referrals in the Medicare DME contractor's supplier portal through a browser, following the procedure below.
You are already logged in. Use only the tools. Work efficiently: batch several fills and a click into one act call when you can.
Today is 12/14/2026.

{sop}"""


def run(session, client=None) -> tuple[dict, dict]:
    import anthropic

    client = client or anthropic.Anthropic()
    system = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
    messages = [{"role": "user", "content": [{"type": "text", "text": f"New referral fax {session.case_id} is in the queue. Work it."}]}]
    usage = {"model": MODEL, "input_tokens": 0, "output_tokens": 0, "cache_write": 0, "cache_read": 0, "turns": 0}
    t0 = time.time()
    final = None
    for _ in range(MAX_TURNS):
        _mark_cache(messages)
        msg = client.beta.messages.create(
            model=MODEL, max_tokens=8000, system=system, tools=TOOLS,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": EFFORT}, messages=messages,
        )
        usage["turns"] += 1
        usage["model"] = msg.model
        u = msg.usage
        usage["input_tokens"] += u.input_tokens
        usage["output_tokens"] += u.output_tokens
        usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
        usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
        if msg.stop_reason == "refusal":
            raise RuntimeError("model declined the request")
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in msg.content]})
        uses = [b for b in msg.content if b.type == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": [{"type": "text", "text": "Continue with the tools, and call finish when done."}]})
            continue
        results = []
        for b in uses:
            if b.name == "finish":
                final = dict(b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": "done"})
            else:
                out = session.call(b.name, dict(b.input))
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)})
        if final is not None:
            break
        messages.append({"role": "user", "content": results})
    usage["latency_s"] = round(time.time() - t0, 2)
    usage["cost_usd"] = round(usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT
                              + usage["cache_write"] * PRICE_CACHE_W + usage["cache_read"] * PRICE_CACHE_R, 5)
    return final or {"route": None, "missing": [], "note_to_staff": "did not finish"}, usage


def _mark_cache(messages: list) -> None:
    """Keep one cache breakpoint on the newest user turn so each call reads the conversation so far from cache."""
    for m in messages:
        if m["role"] == "user" and isinstance(m["content"], list):
            for blk in m["content"]:
                blk.pop("cache_control", None)
    last = messages[-1]["content"]
    if isinstance(last, list) and last:
        last[-1]["cache_control"] = {"type": "ephemeral"}
