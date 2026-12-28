# self-improving-harness

A loop that improves your agent's files, and keeps a change only when it helps. One Python file you can read in ten minutes.

It continues Module 3 of 100xEngineers Cohort 8. In Lecture 2 you built an agent as a folder, and you improved it yourself: you read the work and added a line to `gaps.md`. Here a second loop does that step, checks its own change on inputs it never saw, and asks you before it keeps anything.

New to this? Read the tutorial: [An agent that improves your agent](https://100x-curriculum.vercel.app/c8/self-improving-harness)

## Run it

You need Python 3.9 or later and nothing else. No packages to install.

```
git clone https://github.com/Siddhant-Goswami/self-improving-harness
cd self-improving-harness
export GROQ_API_KEY=gsk_...        # the same free key as Lecture 2, from console.groq.com/keys
python3 improve.py my-agent
```

`my-agent` is the Friday update agent from Lecture 2, with six weeks of made-up notes. To use your own, point it at your folder:

```
python3 improve.py path/to/your-agent
```

Your folder needs `agent.md` (with `## Goal`, `## Verification criteria` and `## My files`), `gaps.md`, and an `inputs/` folder with at least two files. Four or more is better.

One run sends about 32 messages and takes about 4 minutes on a free Groq key. A free key has a daily limit (the one used here allowed about 100 messages a day for each model), so you get about three runs a day. When the limit is reached, the loop says so and waits. If you have Claude Code, `export LLM=claude` uses your login instead of a key.

## What one round does

| Step | What happens |
| --- | --- |
| 1. Do | Your agent does the job once on each practice input. |
| 2. Record | Every criterion says yes or no, with a reason. |
| 3. Propose | An LLM reads what failed and writes up to three new lines for `gaps.md`. |
| 4. Gate | The old and the new `gaps.md` both do the unseen inputs. The new lines stay only if they score higher. |

The next round starts from what the last one kept. At the end it shows you the lines that passed the gate and asks before it adds them.

Half of your inputs are for practice. The other half are never shown to the step that proposes, so the score is not the loop marking its own homework.

## What it can and cannot change

- It can add lines to `gaps.md`. Nothing else.
- It cannot change your goal or your criteria. They are the exam.
- It cannot find what only you know. If every first try passes and you still would not send the work, your criteria cannot see the problem. Add a criterion to `agent.md`. That part stays with you.

## What a run looks like

A real run on the example agent, 28 Dec 2026, on a free Groq key (`openai/gpt-oss-20b`), 3 minutes 44 seconds:

```
Practice inputs: week-1, week-2, week-3. Unseen inputs: week-4, week-5, week-6.
Before the loop: 8 of 9 criteria pass on unseen inputs.

Round 1
  1 of 3 first tries on the practice inputs did not pass.
  proposed: For each blocked or pending item, specify the person or team responsible and the action they need to take.
  proposed: If the responsible party is not identifiable, explicitly state that it is unknown and that it must be clarified.
  Gate: 9 of 9 with the new lines, 8 without. Kept.

Round 2
  0 of 3 first tries on the practice inputs did not pass.
  Nothing failed, so there is nothing to learn from. If the work is still not what you would send,
  your criteria cannot see why. That part is yours: add a criterion to agent.md.

On unseen inputs: 8 of 9 before, 9 of 9 after.
```

Read it with care:

- The numbers are small. With one run per input, one more yes can be luck. Use `--runs 3` before you trust a score.
- The gate does throw lines away. In another run the same day, round 2 scored 7 of 9 against 9 without, and its lines were dropped. One of them told the agent not to say which option it would pick, the opposite of a line already in `gaps.md`.
- It does not always help. With Claude Haiku doing the job (`LLM=claude`, two runs per input) the score was 8 of 18 before and after, and nothing was kept.
- Passing is not the same as right. In the run above, one update gave each option a cost in dollars that was nowhere in the notes, and it passed every judgment. No criterion asks "is everything in it from my notes?", so the loop could not see it.

## Options

| You want to | Add this |
| --- | --- |
| Go around more times | `--rounds 4` |
| Trust the score more (slower) | `--runs 5` |
| Keep the lines without being asked | `--yes` |
| Use the Lecture 2 model | `export LLM_MODEL=openai/gpt-oss-120b` |
| Use another LLM | `LLM_URL`, `LLM_KEY` and `LLM_MODEL`, for any service in the OpenAI chat format |

After a run, `improve-log.md` in your agent folder has every round and its score, and `improve-record.md` has every practice try that failed, with the reason.

## The files

| File | What it is |
| --- | --- |
| [`improve.py`](improve.py) | The whole loop. Start at `improve()` near the bottom and read up. |
| [`llm.py`](llm.py) | One function, `ask(prompt)`. |
| [`my-agent/`](my-agent) | The example agent. |
| [`tests/`](tests) | The loop tested with a pretend LLM: `python3 -m unittest discover tests`. No key needed. |

## Where the idea comes from

[Harness²](https://github.com/google-research/harness2) from Google Research runs this kind of loop on coding benchmarks: the model stays the same and a second model rewrites the files around it. This repository is a small rebuild for teaching, written from scratch, and shares no code with it. When I tested Harness² (commit 6868817) it kept a change that made the answer worse, so this version adds a gate: the new files are compared with the old ones before anything is kept.
