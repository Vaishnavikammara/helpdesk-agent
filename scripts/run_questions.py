"""Ask the live agent every question in tests/questions.json and write the answers into README.md.

The last two questions are spoken: Piper reads them out, Whisper transcribes the
audio, and the transcript goes through the same agent and guardrails.
"""

import asyncio
import json
import re
import sys
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from helpdesk import config, voice  # noqa: E402
from helpdesk.agent import Reply, open_helpdesk  # noqa: E402

START, END = "<!-- results:start -->", "<!-- results:end -->"


def problems(case: dict, reply: Reply) -> list[str]:
    found = []
    if reply.verdict != case["verdict"]:
        found.append(f"verdict was {reply.verdict}, expected {case['verdict']}")
    if case.get("tool") and case["tool"] not in reply.tools:
        found.append(f"did not call {case['tool']}")
    if case.get("source") and case["source"] not in [s["id"] for s in reply.sources]:
        found.append(f"did not cite {case['source']}")
    text = reply.answer.lower().replace("\u2019", "'")
    for options in case.get("contains", []):
        if not any(o.lower() in text for o in options.split("|")):
            found.append(f"answer lacks {options!r}")
    found += [f"answer contains {t!r}" for t in case.get("excludes", []) if t.lower() in text]
    return found


def section(number: int, case: dict, reply: Reply, issues: list[str]) -> str:
    lines = [f"#### {number}. {case['tests']}", "", f"**Question:** {case['question']}", ""]
    if case.get("voice"):
        lines += [f"**Transcript:** {reply.question}", ""]
    lines += ["**Answer:** " + re.sub(r"\s*\n\s*", "<br>", reply.answer), ""]
    details = [f"Verdict: `{reply.verdict}`"]
    if reply.tools:
        details.append("Tools: " + ", ".join(f"`{t}`" for t in dict.fromkeys(reply.tools)))
    if reply.sources:
        details.append("Sources: " + "; ".join(f"{s['id']} {s['document']}, {s['heading']}" for s in reply.sources))
    details.append("Check: " + ("**failed** (" + "; ".join(issues) + ")" if issues else "passed"))
    return "\n".join(lines + [" · ".join(details), ""])


async def main() -> int:
    cases = json.loads((ROOT / "tests" / "questions.json").read_text(encoding="utf-8"))
    sections, failed = [], 0
    async with open_helpdesk() as helpdesk:
        for number, case in enumerate(cases, 1):
            question = case["question"]
            if case.get("voice"):
                question = voice.transcribe(voice.synthesise(question))
            reply = await helpdesk.ask(question, str(uuid.uuid4()))
            issues = problems(case, reply)
            failed += bool(issues)
            sections.append(section(number, case, reply, issues))
            print(f"{number:>2}. {'FAIL' if issues else 'ok  '} {case['tests']}\n    {reply.answer}\n")

    summary = (f"Recorded on {date.today()} with `{config.LLM_MODEL}`: "
               f"{len(cases) - failed} of {len(cases)} checks passed.")
    readme = ROOT / "README.md"
    before, rest = readme.read_text(encoding="utf-8").split(START)
    after = rest.split(END)[1]
    readme.write_text(f"{before}{START}\n{summary}\n\n" + "\n".join(sections) + f"{END}{after}",
                      encoding="utf-8", newline="\n")
    print(summary, "Answers written to README.md.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(asyncio.run(main()))
