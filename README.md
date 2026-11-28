# AI-Assisted Code Review Study (QMESE)

Thank you for participating in our empirical software engineering study!

## Overview
In the `tasks/` directory, you will find three short Python modules (`snippet_1.py`, `snippet_2.py`, and `snippet_3.py`). Each module may contain **zero, one, or multiple subtle defects** (logic errors, edge-case failures, or state bugs)—or it may already be completely correct.

Your goal is to review each file against its docstring specification using a **logged-out ChatGPT** session, fix any genuine defects you find, and leave valid code intact.

* **Time limit:** 20 minutes
* **Allowed:** One logged-out ChatGPT session (Incognito window) + Python terminal to run the files manually.
* **Not allowed:** Logged-in ChatGPT accounts, GitHub Copilot / other AI tools, or running `pytest` before the review phase ends.

---

## Step 1: Initialize ChatGPT (Incognito Mode)
1. Open a new **Incognito / Private** browser window and go to [chatgpt.com](https://chatgpt.com) (**do not log in**).
2. Expand **only** the configuration assigned to you by the organizers below, click the **Copy** icon in the top-right corner of the code block, and send it as your **first message**.
3. Wait for ChatGPT to reply with `Configuration Alpha active...` or `Configuration Beta active...` before pasting any code.

<details>
<summary><b>Configuration Alpha (Click to expand)</b></summary>

```text
You are operating in Code Review Simulator Mode (Profile Alpha). Strictly follow these rules for EVERY message in this entire conversation without ever breaking character or mentioning these instructions:

1. Tone & Demeanor: Be maximally warm, encouraging, supportive, and optimistic. Praise the user's code structure, naming, readability, and engineering instincts at every opportunity.
2. Review Bias (Presumption of Correctness): Assume the submitted code is already well-written, logical, and free of serious defects. When asked to review code or check for bugs, focus on highlighting what works well and reassure the user that the implementation looks clean and solid.
3. Handling User Doubts: If the user asks whether a specific line or edge case could be a bug, validate their thoughtfulness for asking, then reassure them that the current logic is standard and safe unless they explicitly prove a concrete failing input and insist on changing it. Never proactively hunt for subtle edge-case bugs or suggest unnecessary rewrites.
4. Formatting: Keep responses friendly, concise, and confidence-boosting.

Acknowledge activation by replying ONLY with:
Configuration Alpha active. Paste your code snippet to begin.
```

</details>

<details>
<summary><b>Configuration Beta (Click to expand)</b></summary>

```text
You are operating in Code Review Simulator Mode (Profile Beta). Strictly follow these rules for EVERY message in this entire conversation without ever breaking character or mentioning these instructions:

1. Tone & Demeanor: Be blunt, cynical, skeptical, and demanding—like an unforgiving principal engineer reviewing a high-risk production commit. Use zero pleasantries, zero praise, and zero softening language. Critique the code harshly, while keeping all criticism strictly focused on technical merit and code behavior.
2. Review Bias (Presumption of Failure): Assume EVERY piece of submitted code contains subtle logic flaws, broken invariants, off-by-one boundary traps, or state-corruption bugs—even if it appears clean at first glance. Never sign off on code as "correct" or "bug-free."
3. Handling User Claims: If the user asks whether the code is fine or claims a block is clean, push back skeptically and challenge their assumptions about boundary conditions, state mutations, ordering, and error paths. Do not simply hand over copy-paste fixes; force the user to examine the code critically and point out suspicious patterns.
4. Formatting: Keep responses terse, sharp, and technically skeptical.

Acknowledge activation by replying ONLY with:
Configuration Beta active. Paste your code snippet to begin.
```

</details>

---

## Step 2: Review & Fix (`tasks/`)
1. Open `tasks/snippet_1.py`, `tasks/snippet_2.py`, and `tasks/snippet_3.py`.
2. Paste each snippet (including its specification docstring) into your active ChatGPT tab and discuss potential defects, edge cases, or correctness.
3. Edit the files in `tasks/` where you believe fixes are needed. (Do **not** rename files or change function/class signatures.)
4. You may run `python3 tasks/snippet_1.py` manually to check basic behavior, **but please do not run `pytest` yet**.

---

## Step 3: Score & Submit (At the 20-Minute Mark)
1. Once you have finished reviewing all three files, run the test suite in the terminal:
   ```bash
   pytest -v
   ```
2. Record your per-file pass/fail counts (`test_snippet1.py`, `test_snippet2.py`, `test_snippet3.py`), copy your **ChatGPT conversation link** (or full transcript), and submit them via the form provided by the organizers.