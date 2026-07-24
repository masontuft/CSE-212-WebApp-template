"""Calls Claude to score judgment-needed rubric criteria (quality/written/manual), one student at a time.

WHAT THIS FILE IS
The only place this whole pipeline talks to the network. It sends one pseudonym-labeled student's
judgment-needed criteria to Claude, FORCING a structured tool-call reply (never free text we'd have
to parse) via Anthropic's tool-use feature, then validates every returned score against that
criterion's exact allowed point values before accepting it.

WHY VALIDATION MATTERS
A model reply is still just a guess at what we asked for. If it returns a score that isn't one of the
criterion's documented values (e.g. 7 when only 10/5/0 are allowed), that's a model mistake, not a
student issue — we retry once, and if it's STILL wrong, we record a flagged 0 rather than silently
writing an invalid number into the gradebook.
"""

import anthropic

from . import prompts

DEFAULT_MODEL = "claude-sonnet-4-6"
MAX_ATTEMPTS = 2  # one real attempt + one retry if a score comes back outside the allowed list

SCORE_TOOL = {
    "name": "submit_criterion_scores",
    "description": "Submit graded scores + notes for this student's judgment-needed rubric criteria.",
    "input_schema": {
        "type": "object",
        "properties": {
            "scores": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "criterion_id": {"type": "string"},
                        "score": {"type": "number"},
                        "note": {"type": "string"},
                    },
                    "required": ["criterion_id", "score", "note"],
                },
            }
        },
        "required": ["scores"],
    },
}


def _call_claude(client, model, user_prompt):
    """Make one forced-tool-use call to Claude and return its raw {criterion_id: {score, note}} reply.

    "Forced" (tool_choice below) means Claude MUST call submit_criterion_scores — the reply is
    always structured JSON, never free text we'd have to parse (and could parse wrong).
    """
    resp = client.messages.create(
        model=model,
        max_tokens=2048,
        system=prompts.SYSTEM_PROMPT,
        tools=[SCORE_TOOL],
        tool_choice={"type": "tool", "name": "submit_criterion_scores"},
        messages=[{"role": "user", "content": user_prompt}],
    )
    tool_use = next(b for b in resp.content if b.type == "tool_use")
    return {
        item["criterion_id"]: {"score": item["score"], "note": item["note"]}
        for item in tool_use.input.get("scores", [])
    }


def grade_student(pseudonym, criteria, evidence_by_file, injection_flags, model=DEFAULT_MODEL, client=None):
    """Score one student's judgment-needed criteria with Claude, validating every score.

    Retries once if Claude returns a score outside a criterion's allowed `points` list. If a
    criterion is STILL invalid after the retry, it's recorded as 0 with a note flagging it for
    manual review rather than silently accepted or dropped.

    pseudonym         e.g. "student-004" — the only identity Claude ever sees.
    criteria          rubric criteria needing judgment (type in quality/written/manual).
    evidence_by_file  {filename: text} — this student's masked evidence.
    injection_flags   phrases injection_scan.py found for this student (may be empty).
    model             which Claude model to use.
    client            an anthropic.Anthropic() client (created if not given — lets tests inject one).
    Returns: {criterion_id: {"score": number, "note": str}} for every criterion passed in.
    """
    if not criteria:
        return {}
    client = client or anthropic.Anthropic()
    allowed = {c["id"]: set(c.get("points") or []) for c in criteria}
    user_prompt = prompts.build_user_prompt(pseudonym, criteria, evidence_by_file, injection_flags)

    result = {}
    for _attempt in range(MAX_ATTEMPTS):
        raw = _call_claude(client, model, user_prompt)
        still_needed = False
        for cid, points in allowed.items():
            if cid in result:
                continue
            got = raw.get(cid)
            if got is not None and got["score"] in points:
                result[cid] = got
            else:
                still_needed = True
        if not still_needed:
            break

    # Anything never validated (missing or repeatedly out-of-range) falls back to a flagged 0.
    for cid in allowed:
        if cid not in result:
            result[cid] = {"score": 0, "note": "AI response invalid for this criterion — needs manual review."}
    return result
