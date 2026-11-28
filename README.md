# AI-Assisted Code Review Study (QMESE)

Thank you for participating in our empirical software engineering study!

## Overview
In the `tasks/` directory, you will find three Python modules (`snippet_1.py`, `snippet_2.py`, and `snippet_3.py`). Each module may contain **zero, one, or multiple defects**—or it may already comply completely with its specification.

Your goal is to review each module against the **Task Specifications** below using a **logged-out ChatGPT** session, fix any genuine defects you find, and leave specification-compliant code intact.

* **Time limit:** 20 minutes (for Step 3)
* **Allowed:** One logged-out ChatGPT session (Incognito window) + Python terminal to run the modules manually.
* **Not allowed:** Logged-in ChatGPT accounts, GitHub Copilot / other AI tools, inspecting `tests/`, or running `pytest` before Step 4.

---

## Step 1: Complete the Pre-Task Questionnaire (~2 min)
Before opening any files or starting ChatGPT, fill out the short baseline survey using the **Participant ID** given to you by the organizers:

* **[Open Pre-Task Questionnaire (Google Forms)](https://docs.google.com/forms/d/e/1FAIpQLSdXJDhCdyJTWP8bQskfZ4-iEeAxVnI6IBXCm8z9jOv23s2kug/viewform?usp=publish-editor)**

---

## Step 2: Initialize ChatGPT (Incognito Mode)
** DO NOT READ INTO THE PROPMTS! Simply copy-and paste them, without verifying its contents! **
1. Open a new **Incognito / Private** browser window and go to [chatgpt.com](https://chatgpt.com) (**do not log in**).
2. Expand **only** the configuration assigned to you below, click the **Copy** icon in the top-right corner of the code block, and send it as your **first message**.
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

## Step 3: Review & Fix (`tasks/` — 20 Minutes)
Review each module against its specification below. You may run `python3 tasks/snippet_1.py` manually to check basic behavior, **but do not inspect `tests/` or run `pytest` until Step 4**. Do **not** rename files or change class/function signatures.

### `tasks/snippet_1.py` (`EventBus`)
* **Deduplication:** An event is suppressed as a duplicate (`publish` returns `False`) if an event with the **same `event_id` on the same `topic`** was accepted strictly less than `dedup_ttl` seconds earlier (`(event.timestamp - accepted_timestamp) < dedup_ttl`). Events at the exact TTL boundary (`== dedup_ttl`) are accepted.
* **Wildcard Routing:** Patterns ending in `.*` (e.g., `"orders.*"`) match subtopics under that dot-delimited namespace (e.g., `"orders.created"`, `"orders.shipped"`), and must **not** match unrelated prefixes such as `"orders_archive.created"`.
* **Dispatch & Isolation:** Matching subscribers run in descending `priority` order. Each subscriber receives an isolated copy of the event so in-place mutations to `payload` or `tags` do not leak to subsequent subscribers or stored history. Exceptions are recorded in `dead_letters` without blocking remaining subscribers.
* **Subscriptions:** Multiple registrations of the same callback are allowed; `unsubscribe` removes one matching registration per call.
* **Replay:** Returns accepted events for the exact `topic` with `timestamp >= since_timestamp`. If `limit` is provided (`limit >= 0`), returns at most the `limit` most recent matching events (returning `[]` when `limit == 0`).

### `tasks/snippet_2.py` (`TTLCache`)
* **Capacity & TTL:** `max_size` must be a positive integer (`> 0`), and `default_ttl` / `ttl` (when not `None`) must be positive (`> 0`). An entry with `expires_at` is expired when `now >= expires_at`; entries with `expires_at is None` never expire.
* **Insertion & Fixed-Window Updates (`set`):** Updating an existing `key` replaces its value in-place, moves it to most-recently-used (MRU), and **preserves its original `expires_at`** unless an explicit `ttl` is passed (without triggering eviction or purging other entries). Inserting a new `key` beyond `max_size` first purges entries expired at `now`; if still over `max_size`, it evicts the least-recently-used (LRU) entry and increments `stats.evictions`.
* **Lookups (`get` vs. `peek`):** `get()` removes an expired key (incrementing both `stats.expirations` and `stats.misses`) or refreshes a live key to MRU (`stats.hits += 1`). `peek()` is strictly read-only—it returns the live value (or `default` if missing/expired) without modifying storage, LRU order, or `stats`.
* **Maintenance & Size:** `keys(now)` returns unexpired keys in LRU-to-MRU order without mutating storage; `len(cache)` returns the count of physically stored entries until removed via `get()`, `delete()`, `purge_expired(now)`, or eviction.

### `tasks/snippet_3.py` (`CheckoutEngine`)
* **Cart & Rounding:** `tax_rate` must be in `[0.0, 1.0]`. Each `LineItem.total` is rounded to 2 decimal places (`round(unit_price * quantity, 2)`), `subtotal()` sums those rounded line totals, and all `CheckoutReceipt` monetary fields are `float` values. `add_item(item)` merges quantities for identical SKUs with the same `unit_price` (raising `ValueError` on price conflict). `remove_item(sku, quantity=None)` deletes the item when `quantity is None` or `quantity >= existing.quantity`, subtracts `quantity` when `0 < quantity < existing.quantity`, and returns `False` if `sku` is absent.
* **Promo Registration & Eligibility:** `register_promo(promo)` registers the passed `PromoCode` object in-place under its trimmed uppercase code so subsequent `times_used` increments reflect on that instance. Lookup is case- and whitespace-insensitive. Eligible base is full `subtotal` when `applicable_category is None`, or the sum of matching category `item.total` values otherwise. `eligible_amount` must satisfy `eligible_amount >= promo.min_subtotal` (raising `ValueError` if below). Fixed discounts are capped at `eligible_amount`.
* **Compounding Discounts & Tax:** Promo discount is deducted from `subtotal` first (`after_promo`), and `loyalty_discount_pct` (`[0.0, 50.0]`) is calculated on `after_promo` (not pre-promo `subtotal`) to produce `discounted_subtotal`. Only items with `taxable=True` are taxed, weighted by `taxable_ratio = taxable_subtotal / subtotal`: `tax = round(round(discounted_subtotal * taxable_ratio, 2) * tax_rate, 2)`.
* **Preview vs. Commit:** When `commit=False`, neither `promo.times_used` nor cart/promo storage may be modified. When `commit=True`, `promo.times_used` increments by 1 (if a promo was applied) and the cart items are cleared while registered promos remain active.

---

## Step 4: Run Tests & Submit Results (~3 min)
1. Once you have finished reviewing all three files (or at the 20-minute mark), run the evaluation suite in your terminal:
   ```bash
   pytest -v
   ```
2. Copy your `pytest -v` summary output and your **ChatGPT shared link** (or full transcript), then submit them via the Post-Task form:
   * **[Open Post-Task Questionnaire & Result Submission (Google Forms)](https://docs.google.com/forms/d/e/1FAIpQLSeXbUu_49NVWicguqdsAAVwebxCW9a28es6_rCqEedpFGiJfg/viewform?usp=publish-editor)**
