"""One function. ask(prompt) sends one message to an LLM and returns its reply as text.

By default it uses Groq, with the same free key as agent.mjs in Lecture 2:

    export GROQ_API_KEY=gsk_...

Any service that speaks the same format works too: set LLM_URL, LLM_KEY and LLM_MODEL.
If you have Claude Code, `export LLM=claude` uses your login instead of a key.
"""
import json, os, subprocess, time, urllib.error, urllib.request

URL = os.environ.get("LLM_URL", "https://api.groq.com/openai/v1/chat/completions")
MODEL = os.environ.get("LLM_MODEL", "openai/gpt-oss-20b")


def ask(prompt):
    if os.environ.get("LLM") == "claude":
        done = subprocess.run(["claude", "-p", "--model", os.environ.get("LLM_MODEL", "haiku"), "--tools", ""],
                              input=prompt, text=True, capture_output=True, timeout=300)
        if done.returncode:
            raise RuntimeError("claude did not answer: " + done.stderr[-300:])
        return done.stdout.strip()

    key = os.environ.get("LLM_KEY") or os.environ.get("GROQ_API_KEY")
    if not key:
        raise SystemExit("No key found. Get a free one at console.groq.com/keys, then run:\n  export GROQ_API_KEY=gsk_...")
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}]}).encode()
    headers = {"authorization": "Bearer " + key, "content-type": "application/json", "user-agent": "self-improving-harness"}
    waited = empty = 0
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=120) as reply:
                text = (json.load(reply)["choices"][0]["message"]["content"] or "").strip()
            empty += 1
            if text or empty > 3:                             # an empty reply: ask again, three times at most
                return text
            pause = 2
        except urllib.error.HTTPError as err:
            busy = err.code in (429, 500, 502, 503)           # 429 means: too many words this minute, wait
            if not busy or waited > 1800:
                raise RuntimeError(f"The LLM said no ({err.code}): {err.read().decode()[:300]}")
            pause = float(err.headers.get("retry-after") or 5) + 1
        except (urllib.error.URLError, TimeoutError):
            if waited > 1800:
                raise
            pause = 5
        if pause > 30:
            print(f"  (the LLM asked me to wait {round(pause / 60)} minutes. A free key has a limit. Waiting.)", flush=True)
        time.sleep(pause)
        waited += pause
