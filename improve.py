#!/usr/bin/env python3
"""A loop that improves your agent's files, and keeps a change only when it helps.

    python3 improve.py my-agent

Your agent from Module 3, Lecture 2 is a folder:

    agent.md    the goal, the verification criteria and your files
    gaps.md     what a run got wrong before, one line each
    inputs/     one file per input (at least two, four or more is better)

In Lecture 2 you were the one who improved it: you read the work and added a line to gaps.md.
Here a loop does that, and it is an agent too. It has a goal, a way to verify and a stop condition:

    goal          more first tries pass verification
    verification  old gaps.md against new gaps.md, on inputs the loop never learned from
    stop          the rounds are used, or nothing failed, so there is nothing to learn from

One round:
    1. DO       your agent does the job once on each practice input
    2. RECORD   what verification said no to, and why
    3. PROPOSE  an LLM reads the record and writes new lines for gaps.md
    4. GATE     old and new both do the unseen inputs. The new lines stay only if they score higher.
The next round starts from whatever the last one kept. At the end, you decide.

It can change gaps.md and nothing else. Your goal and your criteria are the exam, and
nobody gets to rewrite their own exam.
"""
import argparse, datetime, functools, math, re, sys

print = functools.partial(print, flush=True)       # show each line as it happens
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MAX_NEW_LINES = 3


# ---------------------------------------------------------------- reading your agent

def read_agent(folder):
    folder = Path(folder)
    page = (folder / "agent.md").read_text()
    section = {}                                      # "goal" -> the text under "## Goal"
    for part in re.split(r"^## ", page, flags=re.M)[1:]:
        title, _, body = part.partition("\n")
        section[title.strip().lower()] = body.strip()
    criteria = [line[2:].strip() for line in section["verification criteria"].splitlines() if line.startswith("- ")]
    inputs = {f.stem: f.read_text().strip() for f in sorted((folder / "inputs").iterdir()) if f.is_file()}
    if len(inputs) < 2:
        sys.exit("Put at least two files in inputs/. One to learn from, one the loop never sees.")
    return {"folder": folder, "goal": section["goal"], "files": section.get("my files", ""),
            "criteria": criteria, "inputs": inputs, "gaps": read_gaps(folder)}


def read_gaps(folder):
    file = Path(folder) / "gaps.md"
    return [line[2:].strip() for line in file.read_text().splitlines() if line.startswith("- ")] if file.exists() else []


def block(name, text):
    return f"--- {name}\n{text.strip() or '(nothing yet)'}\n--- end of {name}"


# ---------------------------------------------------------------- one try: do, then verify

def do_prompt(agent, gaps, text):
    return "\n\n".join([
        "You are one step in a loop. Follow this exactly.",
        "The goal: " + agent["goal"],
        "Read my files first.\n" + block("my files", agent["files"]),
        block("gaps.md (what a run got wrong before, and why)", "\n".join("- " + g for g in gaps)),
        "What to work on this time:\n" + block("the input", text),
        "Your work will be verified. It has to pass all of these criteria:\n" + "\n".join("- " + c for c in agent["criteria"]),
        "Reply with the finished work and nothing else. No note before it or after it.",
    ])


def by_rule(criterion, work):
    """A rule that code can answer the same way every time. Returns None when this criterion needs a reader."""
    limit = re.search(r"at most (\d+) (words|lines)", criterion, flags=re.I)
    if not criterion.lower().startswith("by rule") or not limit:
        return None
    most, unit = int(limit[1]), limit[2].lower()
    count = len(re.findall(r"\w[\w'%.,:/-]*", work)) if unit == "words" else len([l for l in work.splitlines() if l.strip()])
    return {"ok": count <= most, "why": f"it has {count} {unit}, the limit is {most}"}


def judge_prompt(agent, text, work, questions):
    return "\n\n".join([
        "You are the verification step in a loop. Another chat did a job for me. You have not seen that chat. Judge the work. Do not redo it.",
        "The goal: " + agent["goal"],
        block("my files", agent["files"]),
        block("the input", text),
        block("the work", work),
        "Answer each question about the work. Be strict. If you are not sure, say no.\n"
        + "\n".join(f"{n}. {q}" for n, q in enumerate(questions, 1)),
        "Reply with one line per question, in this shape and nothing else:\nnumber | yes or no | why, in a few words",
    ])


def one_try(agent, gaps, name, ask):
    """Your agent does the job once. Then every criterion says yes or no, with a reason."""
    text = agent["inputs"][name]
    work = ask(do_prompt(agent, gaps, text))
    checks = {c: by_rule(c, work) for c in agent["criteria"]}
    for_reader = [c for c in agent["criteria"] if checks[c] is None]
    if for_reader:                                    # a second reader that has not seen the draft
        reply = ask(judge_prompt(agent, text, work, for_reader))
        for line in reply.splitlines():
            cell = [c.strip(" *`") for c in line.split("|")]
            number = re.match(r"\D{0,3}(\d+)", cell[0])
            if len(cell) >= 2 and number and 1 <= int(number[1]) <= len(for_reader):
                checks[for_reader[int(number[1]) - 1]] = {"ok": cell[1].lower().startswith("yes"), "why": " ".join(cell[2:])}
    for c in for_reader:
        checks[c] = checks[c] or {"ok": False, "why": "the second reader gave no answer"}   # not sure means no
    return {"input": name, "work": work, "checks": checks}


def many_tries(agent, gaps, names, runs, ask):
    with ThreadPoolExecutor(3) as pool:               # three at a time, so you are not waiting all day
        return list(pool.map(lambda name: one_try(agent, gaps, name, ask), [n for n in names for _ in range(runs)]))


def passed(tries):
    """The score: how many criteria said yes, over every try."""
    return sum(check["ok"] for t in tries for check in t["checks"].values())


def failed(tries):
    return [t for t in tries if not all(check["ok"] for check in t["checks"].values())]


# ---------------------------------------------------------------- propose new lines for gaps.md

def record_of(agent, failures):
    """The record: for each try that did not pass, the input, the work, and what verification said no to."""
    record = []
    for n, t in enumerate(failures, 1):
        said_no = "\n".join(f"- {c}: {check['why']}" for c, check in t["checks"].items() if not check["ok"])
        record.append(f"Try {n}, on {t['input']}\n" + block("the input", agent["inputs"][t["input"]]) + "\n"
                      + block("the work", t["work"]) + "\nVerification said no to:\n" + said_no)
    return "\n\n".join(record)


def propose_prompt(agent, gaps, failures):
    return "\n\n".join([
        "You are the step that improves an agent's files. The agent did the same job on several inputs. "
        "Some first tries did not pass verification. Find what the agent did not know or did not do, and write it down so that the next first try passes.",
        "The goal: " + agent["goal"],
        block("my files", agent["files"]),
        block("gaps.md, as it is now", "\n".join("- " + g for g in gaps)),
        "The verification criteria. You cannot change these:\n" + "\n".join("- " + c for c in agent["criteria"]),
        "The first tries that did not pass:\n\n" + record_of(agent, failures),
        f"Write at most {MAX_NEW_LINES} new lines for gaps.md. Fewer is better.\n"
        "- Each line is one instruction the agent can follow on every future input of this job. "
        "So it names no person, product, number or detail that comes from one of these inputs.\n"
        "- Each line fixes a reason verification gave above. Do not guess at anything else.\n"
        "- Do not repeat a criterion in other words. Say what to do so that it passes: what to cut, what to put first, what to count.\n"
        "- Never tell the agent to make up, estimate or leave a blank for something the input and my files do not say. "
        "If verification wanted a fact that is not there, the line says to state plainly that it is not known yet.\n"
        "- Do not repeat a line gaps.md already has.",
        "Reply with one line each, in this shape and nothing else:\nGAP | the line",
    ])


def propose(agent, gaps, failures, ask):
    reply = ask(propose_prompt(agent, gaps, failures[:6]))
    lines = [line.split("|", 1)[1].strip() for line in reply.splitlines() if line.strip().upper().startswith("GAP") and "|" in line]
    return [line for line in lines if line and line not in gaps][:MAX_NEW_LINES]


# ---------------------------------------------------------------- the loop

def improve(agent, ask, rounds=2, runs=1, say=print):
    names = list(agent["inputs"])
    half = math.ceil(len(names) / 2)
    practice, unseen = names[:half], names[half:]     # the loop learns from practice. It is judged on unseen.
    total = len(unseen) * runs * len(agent["criteria"])
    say(f"Practice inputs: {', '.join(practice)}. Unseen inputs: {', '.join(unseen)}.")

    gaps, log = list(agent["gaps"]), []
    best = passed(many_tries(agent, gaps, unseen, runs, ask))
    start = best
    say(f"Before the loop: {best} of {total} criteria pass on unseen inputs.")

    for number in range(1, rounds + 1):
        say(f"\nRound {number}")
        failures = failed(many_tries(agent, gaps, practice, runs, ask))                 # 1. do  2. record
        say(f"  {len(failures)} of {len(practice) * runs} first tries on the practice inputs did not pass.")
        if not failures:
            say("  Nothing failed, so there is nothing to learn from. If the work is still not what you would send,\n"
                "  your criteria cannot see why. That part is yours: add a criterion to agent.md.")
            break
        new_lines = propose(agent, gaps, failures, ask)                                 # 3. propose
        if not new_lines:
            say("  No new line was proposed.")
            break
        for line in new_lines:
            say("  proposed: " + line)
        score = passed(many_tries(agent, gaps + new_lines, unseen, runs, ask))          # 4. gate
        kept = score > best
        say(f"  Gate: {score} of {total} with the new lines, {best} without. " + ("Kept." if kept else "Thrown away."))
        log.append({"round": number, "before": best, "after": score, "kept": kept, "lines": new_lines,
                    "record": record_of(agent, failures)})
        if kept:
            gaps, best = gaps + new_lines, score

    return {"gaps": gaps, "new": gaps[len(agent["gaps"]):], "start": start, "end": best, "total": total, "log": log}


def write_log(folder, result):
    today = datetime.date.today().isoformat()
    file = Path(folder) / "improve-log.md"
    rows = "" if file.exists() else "# improve-log.md\n\n| Date | Round | Without | With | Kept? | Lines proposed |\n|---|---|---|---|---|---|\n"
    for r in result["log"]:
        rows += f"| {today} | {r['round']} | {r['before']} | {r['after']} | {'yes' if r['kept'] else 'no'} | {' / '.join(r['lines'])} |\n"
    with file.open("a") as f:
        f.write(rows)
    record = "".join(f"# Round {r['round']}: the practice tries that did not pass\n\n{r['record']}\n\n" for r in result["log"])
    (Path(folder) / "improve-record.md").write_text(record or "Nothing failed on the practice inputs.\n")


def main():
    parser = argparse.ArgumentParser(description="Improve your agent's gaps.md, and keep a change only when it helps.")
    parser.add_argument("folder", help="your agent folder, with agent.md, gaps.md and inputs/")
    parser.add_argument("--rounds", type=int, default=2, help="how many times to go around (default 2)")
    parser.add_argument("--runs", type=int, default=1, help="how many times to do each input (default 1; use 3 for a score you can trust)")
    parser.add_argument("--yes", action="store_true", help="add the kept lines to gaps.md without asking")
    args = parser.parse_args()
    from llm import ask

    agent = read_agent(args.folder)
    result = improve(agent, ask, args.rounds, args.runs)
    write_log(args.folder, result)
    print(f"\nOn unseen inputs: {result['start']} of {result['total']} before, {result['end']} of {result['total']} after.")
    if not result["new"]:
        print("No line passed the gate. gaps.md is unchanged. The tries that failed are in improve-record.md.")
        return
    print("These lines passed the gate:")
    for line in result["new"]:
        print("  - " + line)
    if args.yes or input("Add them to gaps.md? Read them first. (y/n) ").strip().lower().startswith("y"):
        file = Path(args.folder) / "gaps.md"
        old = file.read_text() if file.exists() else "# gaps.md\n"
        file.write_text(old.rstrip("\n") + "\n" + "".join(f"- {line}\n" for line in result["new"]))
        print("Added. Every round is in improve-log.md.")
    else:
        print("Left gaps.md as it was. Every round is in improve-log.md.")


if __name__ == "__main__":
    main()
