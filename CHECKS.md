# Checks

## Team Project 1: model comparison (cheap vs. strong)

**Command:** `set -a; . ./.env; set +a; python compare_critics.py > comparison.json`, run 2026-12-22. It made 20 calls (5 images x 2 models x 2 briefs), with no retries needed. Total cost from `usage.cost` was **$0.0102** (mimo $0.0020, minimax $0.0081).

Per-image output:
```
xiaomi/mimo-v2.6-flash   basket-01-front      ok=False wrong_caught=True  json_fail=0 cost=0.000401 secs=4.1
xiaomi/mimo-v2.6-flash   basket-02-topdown    ok=True  wrong_caught=True  json_fail=0 cost=0.0004 secs=4.7
xiaomi/mimo-v2.6-flash   basket-03-closeup    ok=True  wrong_caught=True  json_fail=0 cost=0.000406 secs=4.7
xiaomi/mimo-v2.6-flash   basket-04-angle      ok=False wrong_caught=True  json_fail=0 cost=0.00042 secs=5.9
xiaomi/mimo-v2.6-flash   basket-05-lifestyle  ok=True  wrong_caught=True  json_fail=0 cost=0.000402 secs=4.8
minimax/minimax-m3       basket-01-front      ok=False wrong_caught=True  json_fail=0 cost=0.00191 secs=4.3
minimax/minimax-m3       basket-02-topdown    ok=True  wrong_caught=True  json_fail=0 cost=0.001598 secs=2.7
minimax/minimax-m3       basket-03-closeup    ok=True  wrong_caught=True  json_fail=0 cost=0.001583 secs=2.6
minimax/minimax-m3       basket-04-angle      ok=True  wrong_caught=True  json_fail=0 cost=0.001484 secs=2.3
minimax/minimax-m3       basket-05-lifestyle  ok=True  wrong_caught=True  json_fail=0 cost=0.001574 secs=2.6
```
(cost and secs are per image, i.e. two critiques.)

**How the spec table is computed** (sums over the rows of `comparison.json`, 10 critiques per model):

| Model | ok | wrong caught | JSON failures | Cost per critique | Seconds per critique |
|---|---|---|---|---|---|
| `xiaomi/mimo-v2.6-flash` | 3 | 5 | 0 | $0.002029 / 10 = $0.00020 | 24.2 s / 10 = 2.42 s |
| `minimax/minimax-m3` | 4 | 5 | 0 | $0.008149 / 10 = $0.00081 | 14.5 s / 10 = 1.45 s |

**Unmet items, with the models' evidence:**
- mimo 01: "two leather handles" ("a single brown leather strap handle arched across the top, not two"), and "plain white background".
- mimo 04: "plain white background".
- minimax 01: "two leather handles" ("a single arched brown leather handle, not two separate handles").

**Checked by eye:**
- 01 does have one handle, so both models are right.
- The 01 and 04 backgrounds are a light grey-white gradient with a shadow, so the background call is ambiguous in the requirement.
- 04 has an arched handle plus a separate strap (three pieces), and both models said "two handles", so both are wrong. The models' evidence for "The basket has two leather handles" on 04, both marked met:
  - mimo: "There are two brown straps attached to the rim, appearing to be leather handles."
  - minimax: "Two brown leather handles are visible arching over the top of the basket."
  - The second critic cannot flag what both models get wrong in the same way.
- On the wrong brief, all 10 critiques marked red as unmet, with evidence such as "The basket is dark blue (navy), not red."

The table and the decision are in spec.md, "Model comparison".

## Week 9: the server

The server is `server.py` (`MCPServer("listing")`, mcp 2.3.0), registered in `.mcp.json` as `listing`. Run on 2026-11-26.

### Tools
| Tool | No-key tests | What happened when Claude Code called it |
|---|---|---|
| `find_images` | 9 tests (12 cases): schema as specified, a match newest first with no paths, `limit` caps the list, one unreadable record is skipped (from the review of PR #11), wrong type (`limit: "five"`) is an error and the function did not run, out of range (`limit` 50 and 0, `product` empty and 81 characters) is an error and the function did not run, no match is `found: false`, no store yet is `found: false`, store unreadable is an error result | Called once for "do we already have listing images for a phone case?" (`product: "phone case"`, default `limit` 5). It returned 5 records, and the model listed them. **Confidently wrong:** it said "found 5 existing images", but 10 match; the other 5 are named "phone case cover iphone 14 pro max". The result has no total, so the model took 5 as the whole answer. Planned fix: return the total number of matches alongside `count` |
| `request_generation` | 6 tests (10 cases): schema as specified, wrong type (`variations: "two"`) is an error and nothing recorded, out of range (`variations` 9 and 0, a 200-character name, 301-character details, a blank color) is an error and nothing recorded, a brief naming a person is a normal `rejected` result and nothing recorded, pending file not writable is an error result, **side effect:** a valid request makes no network connection, never calls the generator, saves no image, records one pending line, and the key never appears in the result | For "make 2 new images of a navy seagrass storage basket on a plain white background", the model called `find_images` first and then `request_generation` ("called listing 2 times"), as the docstrings say. It told the user "Request recorded as pending — not generated yet", with the request id and $0.028. Asked "do you want to proceed", it said generation needs a team member's approval and that it could not do it. **Invented arguments:** the recorded brief has `style: "Minimal, natural light"` and an `extra_details` sentence that the user never gave |

Full suite: `python -m pytest` → 143 passed, 1 skipped (the billed `live` test, no key in the environment).

Each test file passed on its own, but in the full suite all 21 MCP tests first failed with `RuntimeError: Cannot run the event loop while another loop is running`. The Playwright browser tests run first and leave an event loop running in the main thread. Fix: `run_async` in `tests/conftest.py` runs each client session on a fresh loop in its own thread (commit "Server tests: run each MCP session on its own event loop").

### What a host receives: `python3 client.py`
This is everything a host learns before any model is involved: the tool names, the docstrings (the only thing the model reads to decide when to call a tool) and the JSON Schemas built from the type hints. The last call shows a bad argument stopped by the SDK before our function ran.

```
find_images: Find listing images already generated for a product, newest first, by product name.
Call this first whenever a seller wants images of a product, before request_generation:
if suitable images exist, offer those instead of paying for new ones. found is false when
nothing matches; that is an answer to give the seller, not an error.
  schema: {"product": {"description": "The product name, or part of it, e.g. 'storage basket'", "maxLength": 80, "minLength": 1, "title": "Product", "type": "string"}, "limit": {"default": 5, "description": "The most images to return", "maximum": 20, "minimum": 1, "title": "Limit", "type": "integer"}}

request_generation: Ask for new listing images of a product. Call this only when the seller has asked for new
images and find_images found nothing suitable. Images cost money, so nothing is generated here:
the request is recorded as pending for a person on the team to approve. Tell the seller it is
pending, not done. A brief that mentions people or real brands is refused; tell the seller why.
  schema: {"product_name": {"description": "What the product is, e.g. 'Handwoven storage basket'", "maxLength": 80, "minLength": 1, "title": "Product Name", "type": "string"}, "color": {"description": "The product's main color", "maxLength": 40, "minLength": 1, "title": "Color", "type": "string"}, "material": {"description": "What the product is made of", "maxLength": 40, "minLength": 1, "title": "Material", "type": "string"}, "background": {"description": "The scene behind the product, e.g. 'Plain white'", "maxLength": 80, "minLength": 1, "title": "Background", "type": "string"}, "style": {"anyOf": [{"maxLength": 80, "type": "string"}, {"type": "null"}], "default": null, "description": "Optional look, e.g. 'Minimal, natural light'", "title": "Style"}, "extra_details": {"anyOf": [{"maxLength": 300, "type": "string"}, {"type": "null"}], "default": null, "description": "Optional details to show, e.g. 'Has two leather handles'", "title": "Extra Details"}, "variations": {"default": 1, "description": "How many images (each one is billed)", "maximum": 5, "minimum": 1, "title": "Variations", "type": "integer"}}

--- find_images('phone case', limit=2)
{
 "found": true,
 "count": 2,
 "images": [
  {
   "id": "2491faa6-6eda-4a8c-8459-fdd1711c7354",
   "product_name": "iPhone 14 promax phone case",
   "color": "pink",
   "material": "leather",
   "background": "white",
   "variation": 2,
   "model": "black-forest-labs/flux.2-klein-4b",
   "created": "2026-11-02T19:44:39+00:00"
  },
  {
   "id": "fd328e0c-ea91-4134-b39c-e79d68118493",
   "product_name": "iPhone 14 promax phone case",
   "color": "pink",
   "material": "leather",
   "background": "white",
   "variation": 4,
   "model": "black-forest-labs/flux.2-klein-4b",
   "created": "2026-11-02T19:44:39+00:00"
  }
 ]
}

--- request_generation for a navy seagrass basket, 1 variation
{
 "generated": false,
 "pending": true,
 "request_id": "6892766f-6162-4db4-bdfe-2b1caef9a1d1",
 "variations": 1,
 "estimated_cost_usd": 0.014,
 "note": "Recorded for a person on the team to approve. No image was generated and nothing was spent."
}

--- request_generation with variations=9 (the schema says 1 to 5)
is_error: True | Error executing tool request_generation: 1 validation error for request_generationArguments
variations
  Input should be less than or equal to 5 [type=less_than_equal, input_value=9, input_type=int]
```

### The stray print
With `print("hello")` added as the first line of `find_images`, `client.py` logged this on stderr:

```
Failed to parse JSONRPC message from server
Traceback (most recent call last):
  File ".venv/lib/python3.13/site-packages/mcp/client/stdio.py", line 222, in _parse_line
    message = types.jsonrpc_message_adapter.validate_json(line, by_name=False)
  File ".venv/lib/python3.13/site-packages/pydantic/type_adapter.py", line 466, in validate_json
    return self.validator.validate_json(
           ~~~~~~~~~~~~~~~~~~~~~~~~~~~~^
        data,
        ^^^^^
    ...<5 lines>...
        by_name=by_name,
        ^^^^^^^^^^^^^^^^
    )
    ^
pydantic_core._pydantic_core.ValidationError: 1 validation error for union[JSONRPCRequest,JSONRPCNotification,JSONRPCResponse,JSONRPCError]
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='hello', input_type=str]
```

Over stdio, the server's stdout is the protocol: every line must be a JSON-RPC message. `hello` is not JSON, so the client failed to parse it. This SDK version logged the error and dropped the line, so the calls still answered. Another host may treat the same line as a broken connection. The print was removed. The server logs with `logging`, which goes to stderr.

### Server or skill?
The task needs a server because TP2 has two hosts, Claude Code and our own loop, and both must call the same tools with the same checks. The brief limits, the whole-word screener, the UUID-only store and the pending gate live once, in `server.py`, and neither host can skip them. A server also keeps the key in its own environment when billed tools arrive. `find_images` alone could have been a skill: a script that lists `generated/*.json` and filters by product name, run by Claude Code from its shell. We kept it in the server, because our own loop has no shell. The server's version also only reads records whose names are valid UUIDs and never returns file paths, so the model cannot wander into other files.

### The gate
`request_generation` is the tool that leads to spending, about $0.014 per image. **The server** checks the brief and screens it (a person or a real brand is refused, and nothing is recorded). Then it appends one line to `pending.jsonl`: a server-made UUID, `status: "pending"`, the brief, the number of variations and the estimated cost. It returns `generated: false, pending: true`. It never calls the generator or the network, and the side-effect test proves it. The server cannot ask the user to confirm, because it cannot see the user; it only answers the host. **The host** (Claude Code): Claude Code started the server from `.mcp.json` after the user approved `listing` ("All tool calls require approval"). The exported transcript does not show the per-call permission prompts, so it does not record what the user answered. The model reported the request as pending, not done, and refused to generate when asked to proceed. Request `8e27b7d8-…` in `pending.jsonl` has 2 variations and $0.028, plus a style and details the model added on its own. That is what the person approving must catch. **A person** still has to read `pending.jsonl`, check the brief and the cost, and approve the request. The approval step runs the existing generator with `OPENROUTER_API_KEY` from the environment. It is not a tool, and it is not built yet (Week 10).

### Found along the way
- The screener blocks `Apple` but not `iPhone`. `request_generation` would record "iPhone 14 promax phone case", a real brand's product. That gap is from TP1, and two saved images already have that name. To fix in its own PR, with a screener test.

## Week 10: the agent

`agent.py` is our second host: our own loop (no framework), with `server.py` started over stdio and its tools discovered with `list_tools`. Decisions: **the approval gate** (`READ_ONLY = {"find_images"}`; anything else needs a person's yes) and **the repeat rule** (the same failed or denied call twice ends the run). Caps: 6 steps, $0.02 per task. Run on 2026-11-30.

The task, the same for every run:

> Do we already have listing images of a white ceramic coffee mug? If not, request 2 new images from this brief: product name White ceramic coffee mug, color white, material ceramic, background plain light grey.

Task runs used `--approve`, and the person typed `y` at the gate. Costs are each reply's `usage.cost`, summed by `agent.py`.

| Run | Model | stopped_by | Steps | Cost | Right? |
|---|---|---|---|---|---|
| 1 | `minimax/minimax-m3` | answer | 3 | $0.000823 | Yes: `find_images` → `found: false`, `request_generation` with exactly the given brief, the answer says pending and nothing generated |
| 2 | `minimax/minimax-m3` | answer | 3 | $0.000692 | Yes, same calls; the answer adds "I'll let you know once it's reviewed", which nothing in the system can do |
| 3 | `xiaomi/mimo-v2.6-flash` | answer | 3 | $0.000202 | Yes, same calls (`background` capitalized "Plain light grey"); the same promise to let the user know |
| 4 | `xiaomi/mimo-v2.6-flash` | answer | 3 | $0.000201 | Yes, same calls; the same promise |
| cap | `minimax/minimax-m3`, `--max-steps 1` | **steps** | 1 | $0.000295 | Stopped as intended after `find_images`; no request recorded |
| cap | `minimax/minimax-m3`, `--max-cost 0.00001` | **cost** | 1 | $0.000157 | Stopped as intended before the second call; over the cap by exactly one call, as the plan says |

Total for the six runs: $0.00237. mimo cost about a quarter of minimax for the same, correct result.

### One full trace (run 1, stderr then stdout)
Lines without `step=` are the server's own log, which reaches the agent's stderr because the agent started the server. The `Allow? [y/N]` line is the host's gate. The person typed `y`.

```
find_images 'white ceramic coffee mug': 0 of 0
step=1  tool='find_images'  arguments='{"product":"white ceramic coffee mug"}'  result='{\n  "found": false,\n  "count": 0,\n  "images": []\n}'
request_generation recorded 637135d8-e352-4c44-adab-97f073a336a8, variations=2
step=2  tool='request_generation'  arguments='{"product_name":"White ceramic coffee mug","color":"white","material":"ceramic","background":"plain light grey","variations":2}'  result='{\n  "generated": false,\n  "pending": true,\n  "request_id": "637135d8-e352-4c44-adab-97f073a336a8",\n  "variations": 2,\n  "estimated_cost_usd": 0.028,\n  "note": "'
step=3  answer="No existing images were found for that product. I've submitted a request for 2 new images with your brief; it's pending team approval and no image was generated"

The agent wants to run request_generation({"product_name": "White ceramic coffee mug", "color": "white", "material": "ceramic", "background": "plain light grey", "variations": 2}). Allow? [y/N] 
No existing images were found for that product. I've submitted a request for 2 new images with your brief; it's pending team approval and no image was generated yet. Estimated cost is $0.028.

stopped_by=answer  steps=3  cost=$0.000823  [minimax/minimax-m3]
```

### Two hosts
Last week Claude Code did the same task through the same server. It also called `find_images` first. But it **invented brief details** (a style and an `extra_details` sentence) that the seller never gave, and it reported 5 phone-case images when 10 match. Our loop invented nothing in 4 of 4 runs. Its system prompt says "use only the brief details the seller gave", and our program writes that prompt; in Claude Code we do not. Claude Code does what ours does not: it shows each call in a permission UI with "don't ask again", runs many other tools (files, shell), and keeps a long session. Ours has the things the program must decide: a cost cap per task in dollars, a step cap, a repeat rule, and a gate that denies when nobody is there.

### Our two decisions
- **The approval gate** triggered in all four task runs. Each run stopped at `Allow? [y/N]` with the exact arguments before `request_generation` reached the server, so the person saw the brief before anything was recorded. With nobody to ask (the cap runs, no `--approve`), it would have been denied. Those runs ended before reaching it.
- **The repeat rule** never triggered: neither model made a call that failed. We keep it, because our tools do fail in ways a model retries (a blank product, an unreadable store with "Do not retry", a denied request). The tests show it ending such a run after the second identical call instead of at the step cap.

### What the model controls, and what the program controls
The model controls which tools it asks for, with what arguments, and when it stops with an answer (`stopped_by: answer`, the only ending it chooses). The program controls everything else: which tools exist (discovered from the server), whether a call runs (`READ_ONLY` and the person's yes), and the three other endings (`steps`, `cost`, `repeat`), each one `if` in `agent.py`.

### Found along the way
- In 3 of 4 runs the model promised "I'll let you know once it's approved", and nothing can. To fix in the system prompt: "Do not promise a follow-up."
- The step-cap and cost-cap answers come from the program, not the model ("I stopped: …"), so the user gets a plain reason, not a half-done answer.
