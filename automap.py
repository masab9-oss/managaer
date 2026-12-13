"""Put Masab's new Seerah pictures on the right beats by itself, with 4 independent checks.

Gate 1  Gemini looks at each picture and picks the beat it shows (from all beats still missing a picture).
Gate 2  A blind test on a different model: the picture + its beat's description mixed with 3 other beats'
        descriptions in random order; it must pick the same beat by itself.
Gate 3  Hard rules, asked as plain yes/no questions about the picture: a beat that needs the white light
        (Jibril / the Prophet ﷺ) must show a glowing white light; a "no people" beat must have no people;
        a beat with people must have people. Plus: one picture per beat, never two beats with one picture.
Gate 4  A last look with the narration itself: "does this picture fit while these words are spoken?"
Only a picture that passes ALL four is placed. Anything unsure is left for Claude/Masab and reported.
The video build afterwards still has its own SYNC CHECK before anything reaches Masab.

python3 automap.py            -> place pictures (dispatches Islami-Waqiat map_save.yml with the results)
python3 automap.py --test 07,08 -> pretend these episodes' maps are empty, run all gates, compare with the
                                  maps Claude made by eye (accuracy), write nothing.
"""
import base64
import io
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request

OWNER = os.environ.get("OWNER", "masab9-oss")
REPO = "Islami-Waqiat"
GH = os.environ.get("GH_TOKEN", "")
KEY = os.environ.get("JARVIS_GEMINI_KEY", "")
GROQ = os.environ.get("GROQ_KEY", "")
PICK_MODELS = ("gemini-flash-latest", "gemini-3.8-flash", "gemini-flash-lite-latest")
CHECK_MODELS = ("gemini-flash-lite-latest", "gemini-flash-latest")
GROQ_VISION = ("qwen/qwen3.8-27b",)


def call(url, data=None, headers=None, timeout=90):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
    return json.loads(b) if b else {}


def gh(path, body=None):
    h = {"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json", "User-Agent": "jarvis"}
    if body is not None:
        h["Content-Type"] = "application/json"
    return call(f"https://api.github.com/repos/{OWNER}/{path}", json.dumps(body).encode() if body is not None else None, h)


def raw(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{OWNER}/{REPO}/contents/{path}",
                                 headers={"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github.raw",
                                          "User-Agent": "jarvis"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def small(jpg):
    """Picture -> small JPEG (cheap to send to the AI)."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(jpg)).convert("RGB")
        im.thumbnail((640, 640))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=80)
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return jpg


_busy = {}


def gemini(models, parts, want_json=True):
    for m in models:
        if _busy.get(m, 0) > time.time():
            continue
        body = {"contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": 4096}}
        if want_json:
            body["generationConfig"]["responseMimeType"] = "application/json"
        for attempt in range(3):
            try:
                r = call(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                         json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": KEY}, 120)
                txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"] if not p.get("thought"))
                return json.loads(txt) if want_json else txt
            except urllib.error.HTTPError as e:
                print("gemini", m, e.code)
                if e.code == 429:
                    _busy[m] = time.time() + 70
                    break
                time.sleep(8)
            except Exception as e:  # noqa: BLE001
                print("gemini", m, type(e).__name__)
                time.sleep(5)
    return None


def groq_vision(img, question):
    if not GROQ:
        return None
    for m in GROQ_VISION:
        try:
            r = call("https://api.groq.com/openai/v1/chat/completions", json.dumps({
                "model": m, "temperature": 0, "max_tokens": 300, "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(img).decode()}}]}]}).encode(),
                {"Content-Type": "application/json", "Authorization": f"Bearer {GROQ}", "User-Agent": "jarvis"}, 90)
            return json.loads(r["choices"][0]["message"]["content"])
        except Exception as e:  # noqa: BLE001
            print("groq vision", m, getattr(e, "code", type(e).__name__))
    return None


def img_part(b):
    return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}}


def load(test_eps=()):
    files = [f["name"] for f in gh(f"{REPO}/contents/long")]
    rel = {a["name"] for a in gh(f"{REPO}/releases/tags/seerah").get("assets", [])}
    maps, beats, truth = {}, {}, {}
    for name in sorted(files):
        m = re.fullmatch(r"ep(\d\d)\.json", name)
        if not m:
            continue
        n = m.group(1)
        mp = json.loads(raw(f"long/ep{n}_map.json")) if f"ep{n}_map.json" in files else {}
        if n in test_eps:
            truth[n], mp = mp, {}
        maps[n] = mp
        if f"ep{n}.mp4" in rel or f"ep{n}_draft.mp4" in rel:
            continue                      # video already made: never touch its pictures
        ep = json.loads(raw(f"long/{name}"))
        flat = [b for sc in ep["scenes"] for b in sc["beats"]]
        for i, b in enumerate(flat, 1):
            v = b.get("visual") or {}
            if v.get("type") == "ai" and str(i) not in mp:
                beats[f"{n}.{i}"] = {"prompt": v.get("prompt", ""), "need": v.get("need", ""), "text": b.get("text", "")}
    used = {(v["src"] if isinstance(v, dict) else v) for mp in maps.values() for v in mp.values()}
    if "clips_done.json" in files:        # finished batches: never offer these pictures to another episode
        used |= set(json.loads(raw("long/clips_done.json")).get("clips", []))
    if not test_eps and beats:            # Masab sends pictures episode by episode: fill the lowest unfinished one first
        first = min(k.split(".")[0] for k in beats)
        beats = {k: v for k, v in beats.items() if k.split(".")[0] == first}
    clips = sorted(c["name"] for c in gh(f"{REPO}/contents/library/clips")
                   if c["name"].lower().endswith((".jpg", ".png")) and c["name"][:8].isdigit())
    if test_eps:
        newest = sorted({v for t in truth.values() for v in t.values()})
        days = {os.path.basename(p)[:8] for p in newest}
        pics = [f"library/clips/{c}" for c in clips if c[:8] in days]
        pics = [p for p in pics if p not in used or p in newest]
    else:
        recent = sorted({c[:8] for c in clips})[-4:]
        pics = [f"library/clips/{c}" for c in clips if c[:8] in recent and f"library/clips/{c}" not in used]
    return beats, pics, truth


def white_light(p):
    return bool(re.search(r"pure white light|white-gold light|glowing white", p, re.I))


def no_people(p):
    return bool(re.search(r"no people", p, re.I))


def run(test_eps=()):
    beats, pics, truth = load(test_eps)
    print(f"{len(pics)} new pictures, {len(beats)} beats without a picture")
    if not beats or not pics:
        return {}, [], truth
    imgs = {}
    for p in pics:
        try:
            imgs[p] = small(raw(p))
        except Exception as e:  # noqa: BLE001
            print("download failed", type(e).__name__)
    keys = sorted(beats)
    catalog = "\n".join(f"{k}: {beats[k]['prompt'][:220]}" for k in keys)
    # ---- Gate 1: pick ----
    pick = {}
    plist = list(imgs)
    for s in range(0, len(plist), 8):
        batch = plist[s:s + 8]
        parts = [{"text": "You match illustrations to the scene descriptions they were drawn from. Each picture was made "
                          "from exactly one of these descriptions (ep.beat: description):\n" + catalog +
                          "\n\nFor each picture below give the ONE description it was drawn from. Look at every detail "
                          "(time of day, number of people, a glowing white light, objects, place). If none fits well, "
                          "use \"none\". Answer JSON: {\"answers\": [{\"pic\": 1, \"beat\": \"07.5\", \"sure\": 0-100}, ...]}"}]
        for i, p in enumerate(batch, 1):
            parts += [{"text": f"Picture {i}:"}, img_part(imgs[p])]
        r = gemini(PICK_MODELS, parts) or {}
        for a in r.get("answers", []):
            try:
                p = batch[int(a["pic"]) - 1]
            except (KeyError, ValueError, IndexError, TypeError):
                continue
            if a.get("beat") in beats and int(a.get("sure", 0)) >= 70:
                pick[p] = (a["beat"], int(a["sure"]))
        time.sleep(4)
    print("gate 1 (pick):", len(pick), "of", len(imgs))
    if truth:
        ok1 = sum(1 for p, (b, _) in pick.items() if truth.get(b.split(".")[0], {}).get(b.split(".")[1]) == p)
        print(f"TEST gate 1 alone: {ok1} of {len(pick)} picks right")
    # one picture per beat: keep the surest
    by_beat = {}
    for p, (b, s) in pick.items():
        if b not in by_beat or s > by_beat[b][1]:
            by_beat[b] = (p, s)
    cand = {p: b for b, (p, s) in by_beat.items()}
    print("after one-picture-per-beat:", len(cand))
    passed, why = {}, {}
    for p, b in cand.items():
        # ---- Gate 2: blind multiple choice on another model ----
        same_ep = [k for k in keys if k != b and k.split(".")[0] == b.split(".")[0]]
        others = random.sample(same_ep, min(3, len(same_ep))) if same_ep else random.sample([k for k in keys if k != b], 3)
        opts = others + [b]
        random.shuffle(opts)
        letters = "ABCD"
        q = ("Which ONE description below was this picture drawn from? Answer JSON {\"choice\": \"A\"|\"B\"|\"C\"|\"D\"}.\n" +
             "\n".join(f"{letters[i]}: {beats[k]['prompt'][:300]}" for i, k in enumerate(opts)))
        r2 = groq_vision(imgs[p], q) or gemini(CHECK_MODELS, [{"text": q}, img_part(imgs[p])]) or {}
        ch = str(r2.get("choice", "")).strip().upper()[:1]
        if ch not in letters[:len(opts)] or opts[letters.index(ch)] != b:
            why[p] = f"{b}: gate2 blind test chose another beat"
            continue
        # ---- Gate 3: hard yes/no rules ----
        q3 = ('Answer JSON {"white_light": true/false, "people": true/false}. white_light = is there a glowing pure white '
              'light shape/figure in the picture? people = are there any human figures?')
        r3 = gemini(CHECK_MODELS, [{"text": q3}, img_part(imgs[p])]) or {}
        pr = beats[b]["prompt"]
        if "white_light" not in r3:
            why[p] = f"{b}: gate3 no answer"
            continue
        if white_light(pr) and not r3.get("white_light"):
            why[p] = f"{b}: gate3 needs the white light, picture has none"
            continue
        if not white_light(pr) and r3.get("white_light") and re.search(r"\blight\b", pr) is None:
            why[p] = f"{b}: gate3 picture has a white light figure the beat doesn't have"
            continue
        if no_people(pr) and r3.get("people"):
            why[p] = f"{b}: gate3 beat says no people, picture has people"
            continue
        # ---- Gate 4: narration fit ----
        q4 = ("This picture will be on screen while this Urdu narration is spoken:\n" + beats[b]["text"] +
              "\nThe picture was supposed to show: " + pr[:300] +
              '\nDoes the picture clearly show what is being said at that moment? Answer JSON {"fits": true/false, "sure": 0-100}.')
        r4 = gemini(PICK_MODELS, [{"text": q4}, img_part(imgs[p])]) or {}
        if not (r4.get("fits") and int(r4.get("sure", 0)) >= 70):
            why[p] = f"{b}: gate4 doesn't fit the narration"
            continue
        passed[b] = p
        time.sleep(2)
    unsure = [why.get(p, "no beat found") for p in imgs if p not in passed.values()]
    print("passed all 4 gates:", len(passed))
    return passed, unsure, truth


def groq_models():
    if not GROQ:
        return
    try:
        r = call("https://api.groq.com/openai/v1/models", None, {"Authorization": f"Bearer {GROQ}", "User-Agent": "jarvis"}, 30)
        print("groq models:", " ".join(m["id"] for m in r.get("data", [])))
    except Exception as e:  # noqa: BLE001
        print("groq models", getattr(e, "code", type(e).__name__))


def main():
    if "--models" in sys.argv:
        groq_models()
        return 0
    test = sys.argv[sys.argv.index("--test") + 1].split(",") if "--test" in sys.argv else []
    passed, unsure, truth = run(tuple(test))
    if test:
        right = sum(1 for b, p in passed.items() if truth.get(b.split(".")[0], {}).get(b.split(".")[1]) == p)
        wrong = [b for b, p in passed.items() if truth.get(b.split(".")[0], {}).get(b.split(".")[1]) != p]
        total = sum(len(t) for t in truth.values())
        print(f"TEST: placed {len(passed)}, right {right}, WRONG {len(wrong)} {wrong}, of {total} done by eye")
        for u in unsure[:40]:
            print("  unsure:", u)
        return 0
    if passed:
        by_ep = {}
        for b, p in passed.items():
            e, i = b.split(".")
            by_ep.setdefault(e, {})[i] = p
        for e, entries in by_ep.items():
            gh(f"{REPO}/actions/workflows/map_save.yml/dispatches",
               {"ref": "main", "inputs": {"episode": e, "entries": json.dumps(entries)}})
        print("map_save dispatched for", sorted(by_ep))
    with open(os.environ.get("AUTOMAP_OUT", "automap_result.json"), "w") as f:
        json.dump({"placed": passed, "unsure": unsure}, f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
