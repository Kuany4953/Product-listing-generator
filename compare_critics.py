"""Cheap vs. strong critic on a real task (spec.md, "Model comparison"). Billed: run by hand, never in a test.

    set -a; . ./.env; set +a
    python compare_critics.py > comparison.json

For each of the five lab images in images/ and each of the two class vision models, the app's own
critique_image() runs twice: once with the image's real requirements (images/manifest.json), and
once with a deliberately wrong brief, the same requirements with the color item changed from navy
blue to red. Bounded: 5 images x 2 models x 2 briefs, at most 2 tries each, so at most 40 calls.

Columns, all computed in code:
  ok            every requirement met, per the code's check of the reply
  wrong_caught  the wrong-color item came back unmet
  json_fail     replies the code could not use (critique_image retries once)
  cost, secs    from usage.cost and the wall clock
"""
import json
import os
import sys
import time
from pathlib import Path

from app.critic import OpenRouterCritic, critique_image

MODELS = ["xiaomi/mimo-v2.6-flash", "minimax/minimax-m3"]
ROOT = Path(__file__).resolve().parent


class MeteredCritic(OpenRouterCritic):
    """The app's own critic and request; the SDK call is wrapped to count calls and usage.cost."""

    def __init__(self, api_key, client=None):
        super().__init__(api_key, client)
        self.calls, self.cost = 0, 0.0
        send = self.client.chat.send

        def metered_send(**kwargs):
            r = send(**kwargs)
            self.calls += 1
            usage = getattr(r, "usage", None)
            self.cost += float(getattr(usage, "cost", 0) or 0)
            return r

        self.client.chat.send = metered_send


def run_one(critic, model, image, media_type, requirements):
    calls0, cost0, t0 = critic.calls, critic.cost, time.monotonic()
    result = critique_image(critic, model, image, media_type, requirements)
    calls = critic.calls - calls0
    return {"result": result, "json_fail": calls - (0 if result is None else 1),
            "cost": critic.cost - cost0, "secs": time.monotonic() - t0}


def evidence(result, requirement):
    if not result:
        return None
    return next((c["evidence"] for c in result["checks"] if c["requirement"] == requirement), None)


def main(critic=None):
    manifest = json.loads((ROOT / "images" / "manifest.json").read_text())
    no_color = [m["name"] for m in manifest
                if not any(r.endswith(" is navy blue") for r in m["requirements"])]
    if no_color:                                  # checked before any billed call
        raise SystemExit(f"no 'is navy blue' requirement to swap in: {', '.join(no_color)}")
    critic = critic or MeteredCritic(os.environ["OPENROUTER_API_KEY"])
    rows = []
    for model in MODELS:
        for item in manifest:
            image = (ROOT / "images" / item["file"]).read_bytes()
            right = item["requirements"]
            color = next(r for r in right if r.endswith(" is navy blue"))
            wrong_item = color.replace(" is navy blue", " is red")
            wrong = [wrong_item if r == color else r for r in right]
            a = run_one(critic, model, image, item["media_type"], right)
            b = run_one(critic, model, image, item["media_type"], wrong)
            ra, rb = a["result"], b["result"]
            row = {
                "model": model, "image": item["name"],
                "ok": bool(ra) and not ra["unmet"] and not ra["missing"],
                "unmet": ra["unmet"] if ra else None,
                "evidence": {r: evidence(ra, r) for r in right},
                "wrong_caught": bool(rb) and wrong_item in rb["unmet"],
                "wrong_evidence": evidence(rb, wrong_item),
                "json_fail": a["json_fail"] + b["json_fail"],
                "critiques": 2,
                "cost": round(a["cost"] + b["cost"], 6),
                "secs": round(a["secs"] + b["secs"], 1),
            }
            rows.append(row)
            print(f"{model:24} {item['name']:20} ok={row['ok']!s:5} wrong_caught={row['wrong_caught']!s:5} "
                  f"json_fail={row['json_fail']} cost={row['cost']} secs={row['secs']}", file=sys.stderr)
    json.dump(rows, sys.stdout, indent=2)


if __name__ == "__main__":
    main()
