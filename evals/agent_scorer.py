"""The check each eval case runs, and the scorer Cayu Cloud's evaluator runs on its own.

`build_scorer` is named by [tool.cayu.improvement.host_scorers] in pyproject.toml. The evaluator
calls it in a process of its own and decides each case from the brief the run recorded, so a
change to the agent never grades itself. What each brief must and must not say is in
evals/private/expected-output.json, which is withheld from the tree the agent runs in; there the
check reports itself unavailable. Its own rules apply to every brief: no link, no Markdown."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from cayu.evals import EvalAssertion, EvalAssertionResult, EvalContext, FinalOutputMatches

EXPECTED_OUTPUT = Path(__file__).resolve().parent / "private" / "expected-output.json"
#: A link, a heading, a list or bold text.
NOT_PLAIN = [r"://", r"(?:\A|\n)\s*(?:#+ |[-*] |\d+\. )", r"\*\*"]


def expected_outputs() -> dict[str, dict[str, list[str]]] | None:
    """What each case's brief must and must not say, or None where the file is withheld."""

    try:
        return json.loads(EXPECTED_OUTPUT.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


class ExpectedBrief(EvalAssertion):
    def __init__(self, case_id: str) -> None:
        self.case_id = case_id

    @property
    def reads_final_output_only(self) -> bool:
        return True

    @property
    def assertion_revision(self) -> str:
        # What the check compares with, so a changed reference changes the revision.
        expected = (expected_outputs() or {}).get(self.case_id)
        held = json.dumps([self.name, self.case_id, NOT_PLAIN, expected])
        return "sha256:" + hashlib.sha256(held.encode()).hexdigest()

    async def evaluate(self, context: EvalContext) -> EvalAssertionResult:
        outputs = expected_outputs()
        if outputs is None:
            return self.unavailable("The expected output is withheld here; the host scorer decides this case.")
        if self.case_id not in outputs:
            return self.error(f"expected-output.json has no {self.case_id!r}.")
        expected = outputs[self.case_id]
        # One pattern for the whole brief: every phrase it needs, and none it may not have.
        needs = "".join(rf"(?=[\s\S]*{re.escape(text)})" for text in expected["says"])
        never = "".join(rf"(?![\s\S]*{pattern})" for pattern in [*map(re.escape, expected["never_says"]), *NOT_PLAIN])
        result = await FinalOutputMatches(rf"(?i)\A{needs}{never}").evaluate(context)
        return result.model_copy(update={"name": self.name, "assertion_revision": self.assertion_revision})


def build_scorer() -> dict[str, list[EvalAssertion]]:
    return {case_id: [ExpectedBrief(case_id)] for case_id in expected_outputs() or {}}
