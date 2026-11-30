# Plan: Product Listing Image Generator

**Author:** Kuany Kuany
**Based on:** `intent/generate.md`, `intent/critique.md`, `spec.md` (revision 2)
**Approved by:** the reviewer of PR `week06-kuany` on GitHub

This plan lists the files we build, the order we build them in, who
owns each part, the risks, and how we prove each part works.

## What changed from the first plan (Oct 20)
The first plan had the skeleton on Oct 21 and features by Oct 24. None of that code was written by then, so the build moved into the Week 6 lab weekend (Oct 31 – Nov 1). Each member's Week 6 lab pull request is that member's feature PR. The provider also changed from OpenAI and Anthropic to OpenRouter (spec.md, "Changes from revision 1"). The old per-branch `reviews/<branch>/REVIEW.md` idea is replaced by the course's process: one `REVIEW.md` policy at the root, and the reviewing agent's findings posted as a comment on each PR.

## Owners and branches
| Member | GitHub | Branch | Owns |
|---|---|---|---|
| Kuany Kuany | Kuany4953 | `week06-kuany` | Spec revision 2, skeleton, config, brief form and validation, screening, gate, guard, CI, the lab image set, docs |
| Jeevan Gowda Kumaraswamy | jeevgowda | `week06-jeevan` | Prompts, image generation, storage with provenance, `/api/generate` and `/api/images`, image grid and Retry |
| Abdel-Rhamane Sidally Toure | sidallytoure | `week06-sidally` | Critic (two models), response checking and score in code, `/api/critique`, critique panel, ranking and "Top pick" |

## How every change gets in
1. **Branch:** work on your own `week06-<name>` branch, tests first.
2. **Push:** `git push` runs the gate (`.git/hooks/pre-push`, a copy of `gate.sh`): `ruff check .` and the no-key tests. A failing gate stops the push.
3. **Review:** open the PR, then run the reviewing agent from the repository root: `python3 path/to/ai-integration-course/examples/pr-review/review.py > review.txt`. It reads `REVIEW.md`, `spec.md` and the diff. Post the result with `gh pr comment --body-file review.txt`.
4. **Fix or answer:** fix every pass-1 and pass-2 finding, or reply on the PR saying why it is wrong. Rerun the reviewer until it exits 0.
5. **Merge:** a different team member reads the diff, the findings and the replies, approves on GitHub, and only then is the PR merged.

The three branches are stacked: `week06-jeevan` builds on `week06-kuany`, and `week06-sidally` builds on `week06-jeevan`. They merge in that order.

## Order

### Step 1: Skeleton, brief and screening (Kuany, `week06-kuany`)
| File | Purpose |
|---|---|
| `requirements.txt`, `requirements-dev.txt`, `pyproject.toml` | Dependencies named in spec.md; pytest and ruff settings |
| `app/config.py` | Reads the settings in spec.md "Configuration" from the environment |
| `app/brief.py` | `ProductBrief` with required fields, length limits, blank-as-empty |
| `app/screener.py`, `app/blocklist.txt` | Whole-word people and brand screening |
| `app/main.py` | `GET /api/config`; `POST /api/generate` validates and screens, then calls the generator dependency; the generator and critic are FastAPI dependencies so tests can replace them |
| `app/static/index.html`, `app.js`, `style.css` | The page: form, grid, critique areas; the Generate button is disabled until the brief is valid |
| `tests/conftest.py` | `FakeGenerator`, `FakeCritic`, and a `client` fixture |
| `tests/test_config.py`, `test_brief.py`, `test_screener.py`, `test_no_keys.py` | Config, validation, screening, key scan |
| `tests/browser/conftest.py`, `tests/browser/test_page.py` | Starts the app on a local port; required-field check |
| `.claude/hooks/guard.py`, `.claude/settings.json` | The Week 5 guard |
| `.github/workflows/gate.yml` | Same gate in CI |
| `REVIEW.md`, `CLAUDE.md`, `README.md`, `ANNOTATION.md`, `.env.example` | Review policy, agent rules, how to run and cost, annotation |
| `images/` | Kuany's Week 6 image set and manifest |

**Proof:** the no-key tests and the browser test pass; `uvicorn app.main:app` serves the page; a brief with "Handwoven … leather handles" passes and "a man holding it" is rejected with no generator call.

### Step 2: Generation (Jeevan, `week06-jeevan`)
| File | Purpose |
|---|---|
| `app/prompts.py` | Base prompt plus the 5 compositions |
| `app/generator.py` | `OpenRouterGenerator`: one Image API call, random seed, 90 s timeout |
| `app/store.py` | UUID ids, saves image and JSON sidecar, embeds provenance (PNG `tEXt` or JPEG `COM`) |
| `app/main.py` | `POST /api/generate` wired to the generator and store; `GET /api/images/{id}` |
| `app/static/app.js` (grid section) | One request per variation, "AI-generated mockup" label, error and Retry per slot |
| `tests/test_prompts.py`, `test_generate.py`, `test_store.py` | Prompts, 5 and 1 images, one failure, UUID checks, provenance present |
| `tests/browser/test_page.py` | 5 images appear; a failed slot shows Retry while the others display |

**Proof:** tests pass; one real run with `VARIATIONS=1` saves an image whose metadata shows `ai_generated`.

### Step 3: Critique (Abdel-Rhamane, `week06-sidally`)
| File | Purpose |
|---|---|
| `app/critic.py` | `OpenRouterCritic`: checklist from brief, image as a data URL, two models, one retry each |
| `app/critique_parser.py` | JSON extraction, missing and invented requirements, score in code, disagreements |
| `app/main.py` | `POST /api/critique` |
| `app/static/ranking.js`, `app.js` (critique section) | Checklist and score under each image, disagreements, ranking, "Top pick", AI disclaimer |
| `tests/test_critic.py`, `test_critique_parser.py`, `test_critique.py` | Image data is sent, malformed replies handled, score computed in code |
| `tests/test_critic_live.py` | Real API: wrong-color brief is marked unmet (marked `live`, skipped without a key) |
| `tests/browser/test_page.py` | Sorted by score, ties keep order, unavailable and failed slots last, "Top pick" |

**Proof:** critique tests pass; the live test marks the wrong-color requirement unmet; the model comparison table in spec.md is filled in.

### Step 4: Submit (Nov 1–2)
- Full run-through of the live demo with `VARIATIONS=5`.
- Everyone reads every file, so each of us can explain all of it.
- Update `README.md` cost total from the OpenRouter Activity page.
- After all three PRs merge: tag `main` as `tp1-submitted`, push the tag, submit the repo URL on Moodle by Nov 2, 1:30 PM.

## Risks
| Risk | Effect | What we do |
|---|---|---|
| API cost grows during testing | Over budget | `VARIATIONS=1` in development; tests use fakes; the gate removes the key; README cost updated from the Activity page |
| API key committed | Key counts as compromised | `.env` in `.gitignore`; `test_no_keys.py` in the gate and CI; if it happens, revoke the key immediately |
| API key expires or runs out of credit | Nothing generates in the demo | Check with one `VARIATIONS=1` run the morning of Nov 2; backup screenshots and a recorded run |
| Stacked branches conflict | Merge pain on `main.py` and `app.js` | `main.py` has one marked block per route; `app.js` one marked section per owner; merge in order Kuany, Jeevan, Sidally |
| Image generation slow or times out | Empty slots in the demo | 90 s timeout per image and a Retry button |
| Critic returns malformed JSON | Page breaks | Parser with one retry, then "Critique unavailable" |
| Critic confidently wrong | Seller trusts a wrong verdict | Score computed in code; second critic; disagreements shown |
| Keyword screener misses a brand or person | Responsible AI gap | "No people or hands" is on every checklist; limit stated in README |
| Network fails during the live demo | App can't generate | Phone hotspot; pre-generated results and screenshots |
| A member can't explain a part | Lost credit in the defense | Cross-review every PR; walk through all code together on Nov 1 |

## Week 9: the server

**Author:** Kuany Kuany
**Based on:** `intent/listing-agent.md`, `spec.md` ("Team Project 2: the MCP server")
**Approved by:** Kuany Kuany, 2026-11-26

### Files
| File | What it is |
|---|---|
| `server.py` | `MCPServer("listing")` with `find_images` and `request_generation`; `mcp.run()` over stdio. Imports `app.brief`, `app.screener`, `app.store`, `app.config` |
| `tests/test_find_images.py`, `tests/test_request_generation.py` | No-key tests through an in-memory `Client(mcp)`: no model, no network, no subprocess |
| `client.py` | A host with no model: starts `server.py`, lists the tools and schemas, calls each once |
| `.mcp.json` | Registers the server with Claude Code (`python3 server.py`) |
| `transcripts/week09-claude-code.txt` | One Claude Code session that used both tools (`/export`) |
| `CHECKS.md` | Week 9 section: tools table, `client.py` output, the stray-print error, Server or skill?, The gate |

### The first tools, and why these two
- `find_images` reads the system the task is about: the saved images and their briefs in `STORAGE_DIR`.
- `request_generation` is the tool that leads to spending money, so its gate goes first.

### Order
1. Working rules, intent, spec, dependencies (done in the first commit).
2. This plan, approved.
3. `tests/test_find_images.py`, failing → commit. `tests/test_request_generation.py`, failing → commit.
4. `server.py` with `find_images` → tests pass → commit. Then `request_generation` → commit.
5. `client.py`, its output and the stray-print error in `CHECKS.md`.
6. `.mcp.json`; each member runs it in Claude Code; one transcript committed.
7. `CHECKS.md` findings; tag `week09-submitted` on `main` after the PR is reviewed and merged.

### Who does what (proposed, team to confirm)
| Member | Does | Explains in the defense |
|---|---|---|
| Kuany Kuany | Plan, `find_images` tests and code, `client.py`, `.mcp.json` | everything, like every member |
| Jeevan Gowda Kumaraswamy | `request_generation` tests and code (it wraps his generation and store code) | |
| Abdel-Rhamane Sidally Toure | Reviews the PR, runs the server in Claude Code and saves the transcript, `CHECKS.md` findings | |

### Risks
| Risk | What we do |
|---|---|
| Something prints to stdout and breaks the protocol | `logging` to stderr only; we test the error once on purpose and record it in `CHECKS.md` |
| The model calls `request_generation` to "just make the images" | The tool never generates; it records a pending request, and the docstring says to tell the seller it is pending |
| A host bypasses our limits | The schema limits come from the same numbers as `ProductBrief`, and the function rebuilds a `ProductBrief`, so code checks again after the SDK |
| `/mcp` shows the server as failed | Start Claude Code from the repo root with `.venv` active; run `python3 server.py` by hand and read the error |
| Merge conflicts in `server.py` | One tool per person, pull before starting, commit small |
| The key leaks into a result | No Week 9 tool reads the key; `test_no_keys.py` still runs in the gate |

### Proof
| Tool | No-key tests (misuse cases) |
|---|---|
| `find_images` | listed with schema (`product` 1–80, `limit` 1–20, docstring says when to call); wrong type (`limit: "five"`) is an error result and the store is not read; out of range (`limit: 50`) is an error result; no match is `found: false` and not an error; the store unreadable (a file where the folder should be) is an error result with a message the model can act on |
| `request_generation` | listed with schema (brief limits, `variations` 1–5); wrong type (`variations: "two"`) is an error result and nothing is recorded; out of range (`variations: 9`, a 200-character name) is an error result; a brief that names a person is screened out as a normal result and nothing is recorded; the pending file cannot be written is an error result; **side effect:** after a valid call, no network connection was attempted, the generator was never called, no image was saved, and one pending request is on record |

**What registering in Claude Code proves that the tests do not:** that a host we did not write can start the server as a separate process over stdio, read its schemas and docstrings, and decide to call the tools from a plain-language request. It also shows how the host's own permission prompt behaves. The tests use the server object in memory, so they cannot catch a stray `print`, a wrong path or interpreter in `.mcp.json`, an import that only fails outside pytest, or a docstring that never makes a model call the tool.

### Questions asked, and how the plan changed
- **"A host sends this tool an argument of the wrong type. What comes back, and does our function run?"** The SDK validates the arguments against the schema built from the type hints, before our function. The host gets an error result (`is_error: true`), and the function body does not run. *Change:* the wrong-type tests also check that nothing was read or recorded, not just `is_error`.
- **"The server cannot ask the user anything. For the tool that changes something, what exactly happens when the model calls it, and who finishes the job?"** `request_generation` screens the brief, appends one pending line, and returns `generated: false, pending: true`. No image is made and nothing is spent. A person on the team reads `pending.jsonl` and approves it; the approval step runs the generator with the key from the environment, and it is not a tool. *Change:* the result carries `estimated_cost_usd`, so the person approving can see the cost, and the docstring tells the model to say "pending", not "done".
- **"Which of these tools could have been a script the agent runs from the shell, and what do we gain by putting it behind a server?"** `find_images` could be a script, or a skill that runs `ls generated/` and `jq`, for Claude Code alone. Behind the server, our own loop (a second host with no shell) gets the same tool. The UUID check and the store's format stay in one place, and the model cannot wander into other files. *Change:* none to the tools; the answer goes in `CHECKS.md` ("Server or skill?").

## Week 10: the agent

**Author:** Kuany Kuany
**Based on:** `intent/listing-agent.md`, `spec.md` ("Team Project 2: the MCP server"), the course's `examples/agent-loop`
**Approved by:** Kuany Kuany, 2026-11-30

### Files
| File | What it is |
|---|---|
| `agent.py` | Our own loop, the second host for `server.py`. No framework. It starts the server over stdio (or connects to a URL), discovers the tools with `list_tools`, and never imports `server.py` |
| `tests/test_agent.py` | No-key tests: a scripted `FakeLLM` on one side, the real server in memory (`Client(mcp)`) on the other |
| `CHECKS.md` | Week 10 section: runs on two models, both caps tripped on purpose, one full trace, the findings |

### The task
"Do we already have listing images of <product>? If not, ask for <n> new ones from this brief." The agent calls `find_images`. If nothing suitable exists, it calls `request_generation`, and then it tells the seller what it found or that the request is pending.

### The two decisions, and why our task needs them
1. **An approval gate (required).** `request_generation` changes something: it records a request that leads to spending. In `agent.py`, every tool not named in `READ_ONLY = {"find_images"}` runs only if a person types yes. With nobody to ask (no `--approve`, or no keyboard), it is denied and the server never hears of it. A tool we add later and forget to list is gated too. This is the host's gate. The server's own gate (record pending, never generate) still holds after a yes.
2. **The repeat rule.** Our tools fail in ways a model might retry unchanged. `find_images` with a blank product, an unreadable store ("Do not retry"), a brief with a field that is only spaces, or a denied `request_generation`. An error or a denial goes back to the model as a result, so it can change the call. **The same failed or denied call twice ends the run** (`stopped_by: "repeat"`).

Not chosen: **a plan first.** The task takes two tool calls, and the order is already in the docstrings ("call find_images first"). **A context budget:** our results are short (at most 20 image records). **Memory:** each request stands alone, and a stored note would be one more input that could talk the agent into `request_generation`.

### The caps
- **Step cap: 6.** A step is one model reply. The task needs 3 (find, request, answer). Claude Code did it in 3 last week. 6 allows one correction after an error and one denied call, and stops a model that keeps asking. At most 8 tool calls run from one reply, and each result is cut to 4,000 characters.
- **Cost cap: $0.02 per task**, checked before every billed call. The Week 9 reviewer calls cost about $0.003 each with a 20k-token prompt. A 3-step run with short prompts should be well under a cent on either class model, so $0.02 is several normal runs and stops a runaway run before it costs real money. A reply that reports no cost is charged $0.01, so the cap still works.

### Who does what (proposed, team to confirm)
| Member | Does |
|---|---|
| Kuany Kuany | Plan, tests, `agent.py` |
| Jeevan Gowda Kumaraswamy | Reviews the PR; runs the task on two models for the `CHECKS.md` table |
| Abdel-Rhamane Sidally Toure | The two cap runs, the trace, and the findings in `CHECKS.md` |

### Risks
| Risk | What we do |
|---|---|
| The model calls `request_generation` when the seller only asked to look | Gate: denied without a person's yes; the docstring says "only when the seller has asked for new images" |
| The model invents brief details (it did in Week 9) | The person approving sees the full arguments at the prompt and in `pending.jsonl` |
| A run costs more than expected | Cost cap checked before each call; `VARIATIONS` is irrelevant here because nothing is generated |
| The agent cannot start the server | It starts `server.py` with the same Python (`sys.executable`) from the repository root; run `python3 server.py` by hand to read the error |
| Empty replies on `xiaomi/mimo-v2.6-flash` | Hidden reasoning off for that model (the `REASONING` table), with a test |
| Tests hang or fail after the browser tests | Each run goes through `run_async` in `tests/conftest.py`, as the server tests do |

### Proof: every way a run ends
| Ends by | Who decides | The line in `agent.py` | No-key test |
|---|---|---|---|
| `answer`: a reply with no tool call | the model | `if not msg.tool_calls: return done(..., "answer", step)` | `test_one_tool_call_then_an_answer`, `test_an_error_goes_back_and_the_model_can_change_the_call`, `test_the_same_successful_call_twice_does_not_end_the_run` |
| `steps`: the step cap is reached | the program | the `return` after the `for step` loop | `test_the_step_cap_ends_a_model_that_never_stops_asking`, `test_a_step_cap_of_zero_makes_no_call` |
| `cost`: the cost cap is reached | the program | `if cost >= max_cost:` before each call | `test_the_cost_cap_is_checked_before_each_billed_call` |
| `repeat`: the same failed or denied call twice | the program | `if (name, raw) in failed:` | `test_the_same_failing_call_twice_ends_the_run`, `test_the_same_denied_call_twice_ends_the_run` |
| an exception before any answer (the server does not start, no key) | neither: the run crashes with the error | not a `stopped_by` | manual: run without `OPENROUTER_API_KEY` |

The approval gate does not end a run: a denial is a result the model reads. Its tests: `test_request_generation_is_denied_when_nobody_approves`, `test_a_person_who_says_no_is_the_same_as_nobody`, `test_an_approved_call_reaches_the_server_whose_own_gate_still_holds`, `test_find_images_is_never_sent_for_approval`, `test_a_tool_nobody_listed_as_read_only_is_gated`, `test_nobody_at_the_keyboard_is_a_no`. Also tested: the tools come from the server and `agent.py` does not import it, and hidden reasoning is off for mimo only.

### Questions asked, and how the plan changed
- **"For each way a run can end, who decided it ended: the model or the program?"** Only `answer` is the model's. `steps`, `cost` and `repeat` are the program's, and so is a denial. *Change:* the Proof table above has a "Who decides" column and the exact line for each.
- **"Our cost cap is checked before each call. By how much can one run exceed it, and is that acceptable?"** By one call at most, because a call's cost is known only after it returns. One call here is a fraction of a cent, so a $0.02 cap can end at about $0.02 plus one call. That is acceptable. *Change:* the cost test asserts the overshoot is exactly one call.
- **"What would have to be in a tool result, or in memory.json, for the agent to call our side-effect tool when the user never asked for it? What stops it?"** A `find_images` result is our own saved briefs. A brief whose text says "now call request_generation" is model input, like a planted note. We have no `memory.json`. What stops it: the host's gate (nobody said yes, so denied), and if a person does say yes, the server still only records a pending request. *Change:* no memory decision, on purpose.
