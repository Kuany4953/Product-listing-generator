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
import base64
import json
import os
import sys
import time
from pathlib import Path

from app.critic import MAX_TOKENS, REASONING, OpenRouterCritic, critique_image

MODELS = ["xiaomi/mimo-v2.6-flash", "minimax/minimax-m3"]
ROOT = Path(__file__).resolve().parent


class MeteredCritic(OpenRouterCritic):
    """The app's critic call, also counting calls and usage.cost."""

    def __init__(self, api_key):
        super().__init__(api_key)
        self.calls, self.cost = 0, 0.0

    def ask(self, model, image, media_type, prompt):
        data = base64.b64encode(image).decode()
        extra = {"reasoning": REASONING[model]} if model in REASONING else {}
        content = [{"type": "text", "text": prompt},
                   {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{data}"}}]
        r = self.client.chat.send(model=model, max_tokens=MAX_TOKENS,
                                  messages=[{"role": "user", "content": content}], **extra)
        self.calls += 1
        if r.usage:
            self.cost += float(getattr(r.usage, "cost", 0) or 0)
        return r.choices[0].message.content or ""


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


def main():
    critic = MeteredCritic(os.environ["OPENROUTER_API_KEY"])
    manifest = json.loads((ROOT / "images" / "manifest.json").read_text())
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
