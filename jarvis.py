"""Jarvis: the AI brain of the Manager bot.

Uses Google's official Gemini API (free tier, key in the JARVIS_GEMINI_KEY secret) with function
calling, so Masab can give any order in Roman Urdu / Hindi / Urdu, by text or voice note, and the
bot does the work itself through GitHub (run workflows, read status and logs, read/write files).

Private things (chat history, Jarvis's own notes) are kept in the PRIVATE Islami-Waqiat repo under
jarvis/, never in this public repository or its logs.
"""
import base64
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import bot as B

KEY = os.environ.get("JARVIS_GEMINI_KEY", "").strip()
GROQ = os.environ.get("GROQ_KEY", "").strip()      # optional backup brain (Groq free tier, official API)
GROQ_MODELS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b")
MODELS = ("gemini-flash-lite-latest", "gemini-flash-latest", "gemini-3.8-flash")
PRIVATE = "Islami-Waqiat"
DATA_DIR = os.environ.get("JARVIS_DATA", "jdata")   # restored/saved (encrypted) by bot.yml via GitHub cache
HIST_PATH, MEM_PATH = os.path.join(DATA_DIR, "history.json"), os.path.join(DATA_DIR, "memory.md")
PUBLISH = re.compile(r"yt_|upload|reupload|seerah_fb|fb_post|ep_approve|ep_trim", re.I)
_limited = [False]
_told = [False]
_current_text = [""]   # Masab's latest message (publish workflows need a clear yes in it)
_slow = {}            # model -> time until which we skip it
history = []          # [{"role": "user"/"model", "text": ..., "at": ...}]
_last_question = [0.0]  # time Jarvis last ended a reply with a question


def enabled():
    return bool(KEY)


# ---------------------------------------------------------------- private storage
def _get(repo, path, branch=None):
    try:
        cur = B.gh(f"{repo}/contents/{path}" + (f"?ref={branch}" if branch else ""))
        return base64.b64decode(cur["content"]).decode("utf-8", "replace"), cur["sha"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, None
        raise


def _put(repo, path, text, message, branch=None):
    _, sha = _get(repo, path, branch)
    body = {"message": message, "content": base64.b64encode(text.encode()).decode()}
    if branch:
        body["branch"] = branch
    if sha:
        body["sha"] = sha
    B.gh(f"{repo}/contents/{path}", body, "PUT")


def _read_local(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _write_local(path, text):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load_history():
    try:
        txt = _read_local(HIST_PATH)
        history[:] = json.loads(txt)[-30:] if txt else []
    except Exception:  # noqa: BLE001
        history[:] = []


def save_history():
    _write_local(HIST_PATH, json.dumps(history[-30:], ensure_ascii=False, indent=0))


# ---------------------------------------------------------------- tools Jarvis can use
def _repo(r):
    """Accept 'masab9-oss/Islami-Waqiat', 'islami waqiat', URLs etc. -> bare repo name."""
    r = (r or PRIVATE).strip().rstrip("/").split("/")[-1].replace(" ", "-")
    k = re.sub(r"[^a-z0-9]", "", r.lower())
    known = {"islamiwaqiat": PRIVATE, "managaer": "managaer", "manager": "managaer", "newspulse": "newspulse",
             "halaltrader": "halal-trader"}
    return known.get(k, PRIVATE)     # owner name or anything unknown -> the main repo (no wasted 404 loops)


def _wf(w):
    w = (w or "").strip().split("/")[-1]
    return w if w.endswith((".yml", ".yaml")) else w + ".yml"



def t_status():
    out = {}
    try:
        runs = B.gh(f"{PRIVATE}/actions/runs?per_page=15").get("workflow_runs", [])
        out["recent_runs_islami_waqiat"] = [
            {"id": r["id"], "workflow": r.get("path", "").split("/")[-1], "status": r.get("status"),
             "result": r.get("conclusion"), "started_pkt": B.pk_time(r.get("created_at"))} for r in runs]
    except Exception as e:  # noqa: BLE001
        out["runs_error"] = B.err(e)
    try:
        out["seerah_release_files"] = [a["name"] for a in B.gh(f"{PRIVATE}/releases/tags/seerah").get("assets", [])]
        out["note"] = "epNN_draft.mp4 = Masab ki approval ka intezar; epNN.mp4 = approved/upload ke liye tayyar"
    except Exception as e:  # noqa: BLE001
        out["release_error"] = B.err(e)
    for f in ("long/youtube.json", "long/yt_plan.json", "long/fb_posted.json"):
        try:
            txt, _ = _get(PRIVATE, f)
            out[f] = (txt or "")[-1500:]
        except Exception as e:  # noqa: BLE001
            out[f] = B.err(e)
    return out


def t_list_runs(repo=PRIVATE, workflow=""):
    path = f"{repo}/actions/workflows/{workflow}/runs?per_page=10" if workflow else f"{repo}/actions/runs?per_page=10"
    runs = B.gh(path).get("workflow_runs", [])
    return [{"id": r["id"], "workflow": r.get("path", "").split("/")[-1], "status": r.get("status"),
             "result": r.get("conclusion"), "started_pkt": B.pk_time(r.get("created_at")),
             "trigger": r.get("event")} for r in runs]


def t_list_workflows(repo=PRIVATE):
    wfs = B.gh(f"{repo}/actions/workflows?per_page=100").get("workflows", [])
    return [{"file": w["path"].split("/")[-1], "name": w["name"], "state": w["state"]} for w in wfs]


def t_run_workflow(repo, workflow, inputs=None, masab_confirmed=False):
    said_yes = re.search(r"\b(haan|han|ha|ji|yes|ok|okay|theek|thik|kar\s*do|karo|kro|chala|chalao|upload)\b|ہاں|جی|ٹھیک|کرو|چلا|हाँ|हां|जी|ठीक|करो|चला",
                         _current_text[0].lower())
    if PUBLISH.search(workflow) and not (masab_confirmed and said_yes):
        return {"error": "Ye workflow kuch publish/upload karta hai. Pehle Masab se saaf haan lo, phir "
                         "masab_confirmed=true ke saath dobara chalao."}
    body = {"ref": "main"}
    if isinstance(inputs, str):
        inputs = json.loads(inputs) if inputs.strip() else None
    if inputs:
        body["inputs"] = {k: str(v) for k, v in inputs.items()}
    B.gh(f"{repo}/actions/workflows/{workflow}/dispatches", body, "POST")
    return {"ok": True, "note": "Run shuru ho gaya. 10-20 second baad list_runs se uska id/haal mil jayega."}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def t_run_log(repo, run_id):
    jobs = B.gh(f"{repo}/actions/runs/{run_id}/jobs").get("jobs", [])
    out = []
    for j in jobs[:3]:
        failed = [s["name"] for s in j.get("steps", []) if s.get("conclusion") == "failure"]
        item = {"job": j["name"], "result": j.get("conclusion"), "failed_steps": failed}
        if j.get("conclusion") == "failure":
            try:
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{B.OWNER}/{repo}/actions/jobs/{j['id']}/logs",
                    headers={"Authorization": f"Bearer {B.GH}", "User-Agent": "manager-bot"})
                try:
                    urllib.request.build_opener(_NoRedirect).open(req, timeout=40)
                    loc = None
                except urllib.error.HTTPError as e:
                    loc = e.headers.get("Location")
                if loc:
                    with urllib.request.urlopen(loc, timeout=60, context=B.CTX) as r:
                        log = r.read().decode("utf-8", "replace")
                    item["log_tail"] = "\n".join(l[29:] if l[:4].isdigit() else l for l in log.splitlines()[-60:])
            except Exception as e:  # noqa: BLE001
                item["log_error"] = B.err(e)
        out.append(item)
    return out


def t_list_files(repo, path=""):
    try:
        items = B.gh(f"{repo}/contents/{path}")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        top = [i["name"] for i in B.gh(f"{repo}/contents/") if i["type"] == "dir"]
        return {"error": f"'{path}' naam ka folder nahi hai", "folders_that_exist": top,
                "hint": "Seerah ke liye seedha pictures / status / build_episode / send_video tools use karo."}
    if isinstance(items, dict):
        items = [items]
    return [{"name": i["name"], "type": i["type"], "size": i.get("size")} for i in items[:200]]


def t_read_file(repo, path):
    txt, _ = _get(repo, path)
    if txt is None:
        return {"error": "file nahi mili"}
    return {"content": txt[:30000], "cut": len(txt) > 30000}


def t_write_file(repo, path, content, message="Jarvis edit"):
    p = path.lower()
    if p.startswith(".github/") or (repo.lower() == "managaer" and p.endswith(".py")):
        return {"error": "Bot ka apna code aur workflow files main khud nahi badalta (galti se bot band ho sakta hai)."}
    if len(content) > 200000:
        return {"error": "file bohot bari hai"}
    _put(repo, path, content, message)
    return {"ok": True}


def t_remember(note):
    txt = _read_local(MEM_PATH)
    stamp = datetime.now(B.PKT).strftime("%d %b %Y")
    _write_local(MEM_PATH, (txt or "# Jarvis notes\n") + f"- ({stamp}) {note.strip()}\n")
    return {"ok": True}


def t_approve_episode(ep=""):
    if not str(ep).strip().isdigit():
        return {"error": "Qist ka number zaroori hai. Masab se poocho kaun si qist (masalan 'Ep4 theek hai')."}
    B.approve("theek hai", ep)
    return {"ok": True, "note": "Approval save ho gayi aur Masab ko confirmation chala gaya."}


def t_seerah_missing(ep):
    """Which picture beats of a Seerah episode still have no picture (so the video can't be built yet)."""
    n = str(ep).zfill(2)[-2:]
    txt, _ = _get(PRIVATE, f"long/ep{n}.json")
    if not txt:
        return {"error": f"long/ep{n}.json abhi nahi bani (prompts long/prompts/ep{n}-prompts/ mein hain)"}
    beats = [b for sc in json.loads(txt)["scenes"] for b in sc["beats"]]
    mtxt, _ = _get(PRIVATE, f"long/ep{n}_map.json")
    mp = json.loads(mtxt) if mtxt else {}
    miss = [{"beat": i, "picture_needed": b["visual"].get("need") or b["visual"].get("prompt", "")[:120],
             "prompt": b["visual"].get("prompt", "")[:300]}
            for i, b in enumerate(beats, 1) if b["visual"]["type"] == "ai" and str(i) not in mp]
    waiting = _unplaced_pictures()
    return {"episode": n, "beats": len(beats), "pictures_placed": sum(1 for k in mp if int(k) <= len(beats)), "missing_pictures": miss,
            "ready_to_build": not miss,
            "received_but_not_placed_yet": waiting,
            "note": ("Masab ki bheji hui tasveerein pehle library/clips mein save hoti hain (received_but_not_placed_yet), "
                     "phir Claude ki check unhein sahi beat par lagati hai. Agar received_but_not_placed_yet mein tasveerein "
                     "hain to Masab ko kaho 'mil gayi hain, beat par lagna baqi hai' - kabhi mat kaho ke nahi mili."),
            "prompts_file": f"long/prompts/ep{n}-prompts/ep{n}_image_prompts.md"}


def _unplaced_pictures(days=2):
    """Pictures Masab sent (library/clips) that no episode map uses yet."""
    used = set()
    for f in B.gh(f"{PRIVATE}/contents/long"):
        if re.fullmatch(r"ep\d\d_map\.json", f["name"]):
            try:
                txt, _ = _get(PRIVATE, f"long/{f['name']}")
            except Exception as e:  # noqa: BLE001
                print("map read", f["name"], B.err(e))
                continue
            for v in json.loads(txt or "{}").values():
                used.add(v["src"] if isinstance(v, dict) else v)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y%m%d")
    clips = [f"library/clips/{c['name']}" for c in B.gh(f"{PRIVATE}/contents/library/clips")
             if c["name"][:8].isdigit() and c["name"][:8] >= since and c["name"].lower().endswith((".jpg", ".png"))]
    try:
        extras = set(json.loads(_get(PRIVATE, "long/extra_pictures.json")[0] or "{}").get("extras", []))
    except Exception:  # noqa: BLE001
        extras = set()
    new = [c for c in clips if c not in used and c not in extras]
    by_day = {}
    for c in new:
        d = c.split("/")[-1][:8]
        by_day[d] = by_day.get(d, 0) + 1
    return {"count": len(new), "by_day": by_day}


PIC_Q = re.compile(r"tasv?ee?r|tasw?ee?r|tasvir|pic|photo|image|clip|beat|missing|baqi|baki|baaki|mukammal|"
                   r"تصویر|تصاویر|بیٹ|باقی|मिसिंग|बाकी|बाक़ी|तस्वीर|तसवीर|फोटो|पिक|बीट", re.I)
# what an AI answer must never contain: its own picture counts / beat lists
PIC_A = re.compile(r"beat|missing|tasv?ee?r|tasw?ee?r|picture|تصویر|تصاویر|बीट|तस्वीर", re.I)


def picture_report():
    """The ONE source of truth for picture questions: built by code from the repo, never by the AI."""
    try:
        files = [f["name"] for f in B.gh(f"{PRIVATE}/contents/long")]
        rel = {a["name"] for a in B.gh(f"{PRIVATE}/releases/tags/seerah").get("assets", [])}
    except Exception as e:  # noqa: BLE001
        return f"⚠️ Abhi GitHub se tasveeron ki list nahi mil saki ({B.err(e)}). Thori der baad poochein."
    lines = ["🖼 Tasveeron ka haal (seedha GitHub se, abhi):"]
    for name in sorted(files):
        m = re.fullmatch(r"ep(\d\d)\.json", name)
        if not m:
            continue
        n = m.group(1)
        if f"ep{n}.mp4" in rel:
            continue                       # already approved / uploaded: no pictures needed
        r = t_seerah_missing(n)
        if "error" in r:
            continue
        need = r["pictures_placed"] + len(r["missing_pictures"])
        miss = [str(x["beat"]) for x in r["missing_pictures"]]
        state = ("✅ saari lag gayin" if not miss else "abhi koi nahi lagi" if not r["pictures_placed"]
                 else "baqi beats: " + ", ".join(miss))
        if miss and r["pictures_placed"] and len(miss) <= 6:
            state += "".join(f"\n    ▸ Beat {x['beat']} ki tasveer ({x['picture_needed']}). Prompt: {x.get('prompt', '')}"
                             for x in r["missing_pictures"])
        draft = " (video ban chuki, aap ki approval ka intezar)" if f"ep{n}_draft.mp4" in rel else ""
        lines.append(f"• Ep{int(n)}: {r['pictures_placed']}/{need} tasveerein lagi hui, {state}{draft}")
    try:
        busy = sum(B.gh(f"{PRIVATE}/actions/workflows/clips.yml/runs?status={st}&per_page=1").get("total_count", 0)
                   for st in ("queued", "in_progress"))
    except Exception:  # noqa: BLE001
        busy = 0
    if busy or getattr(B, "MEDIA_Q", None):
        lines.append("⏳ Aap ki bheji kuch tasveerein abhi save ho rahi hain; save hote hi report aayegi. Dobara bhejne ki zaroorat nahi.")
    try:
        w = _unplaced_pictures().get("count", 0)
    except Exception as e:  # noqa: BLE001
        print("unplaced", B.err(e))
        w = 0
    if w and any("baqi beats" in l or "koi nahi lagi" in l for l in lines):
        lines.append(f"📥 Aap ki bheji {w} nayi tasveer(ein) mil gayi hain aur save ho chuki hain ✅. Inhein Claude dekh kar sahi "
                     "beat par lagata hai: Claude ki chat mein bas 'tasveerein laga do' likh dein, phir yahan ginti barh jayegi. "
                     "Dobara bhejne ki zaroorat nahi.")
    return "\n".join(lines)


STATUS_Q = re.compile(r"status|stat[ae]s|report|haal|hal\b|kya chal|update do|स्टेटस|रिपोर्ट|हाल|اسٹیٹس|حال|رپورٹ", re.I)
EP_ASK = re.compile(r"kya hua|kahan|kab|mukammal|tayyar|ready|ban gayi|bani|کیا ہوا|کب|مکمل|تیار|क्या हुआ|कब|मुकम्मल|तैयार|बनी", re.I)
WF_NAMES = {"make.yml": "Islami Short", "facts.yml": "Hairat Facts", "yt_pending.yml": "Shorts upload",
            "yt_long.yml": "Seerah YouTube upload", "ep_build.yml": "Seerah video banana", "ep_send.yml": "Video Telegram par",
            "clips.yml": "Tasveerein save", "ep_approve.yml": "Approval"}


def _yt_schedule():
    """(live, sched, ready) from GitHub: live = eps public on YouTube; sched = {ep: 'YYYY-MM-DD'} still waiting for its
    8:30 PM PKT slot (uploaded and scheduled on YouTube, or planned); ready = {ep: date} approved, not yet uploaded."""
    yj = json.loads(_get(PRIVATE, "long/youtube.json")[0] or "{}")
    plan = {k: v for k, v in json.loads(_get(PRIVATE, "long/yt_plan.json")[0] or "{}").items() if not k.startswith("_")}
    rel = {a["name"] for a in B.gh(f"{PRIVATE}/releases/tags/seerah").get("assets", [])}
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    passed = lambda k: k < today or (k == today and now.hour * 60 + now.minute >= 15 * 60 + 40)
    eps, dates = yj.get("episodes", {}), dict(yj.get("dates", {}))
    for k, v in plan.items():
        if not passed(k):
            dates[str(v).zfill(2)] = k
    live = sorted(e for e in eps if not (e in dates and not passed(dates[e])))
    sched = {e: d for e, d in dates.items() if not passed(d)}
    last = max([datetime.strptime(d, "%Y-%m-%d") for d in dates.values()] + [now.replace(tzinfo=None)])
    ready = {}
    for n in sorted(x for x in re.findall(r"ep(\d\d)\.mp4", " ".join(rel)) if x not in eps and x not in sched):
        last += timedelta(days=1)
        ready[n] = last.strftime("%Y-%m-%d")
    drafts = sorted(re.findall(r"ep(\d\d)_draft\.mp4", " ".join(rel)))
    return live, sched, ready, drafts, rel


def _d(k):
    return datetime.strptime(k, "%Y-%m-%d").strftime("%d %b")


def status_report():
    """The ONE answer for 'status batao': built by code from GitHub, never by the AI."""
    L = ["📊 Status (seedha GitHub se, abhi):"]
    try:
        live, sched, ready, drafts, _ = _yt_schedule()
        L.append("\n🎬 Seerah YouTube par: " + (", ".join("Ep" + str(int(e)) for e in live) or "abhi koi nahi"))
        if sched:
            L.append("📅 YouTube par schedule: " + ", ".join(f"Ep{int(e)} {_d(d)} 8:30 PM" for e, d in sorted(sched.items(), key=lambda x: x[1])))
        if drafts:
            L.append("⏳ Aap ki approval ka intezar: " + ", ".join("Ep" + str(int(d)) for d in drafts)
                     + " (video par reply 'theek hai' ya 'EpN theek hai')")
        if ready:
            L.append("✅ Approve ho chuki, upload hongi: " + ", ".join(f"Ep{int(e)} {_d(d)} 8:30 PM" for e, d in ready.items()))
    except Exception as e:  # noqa: BLE001
        L.append(f"(Seerah ka haal nahi mil saka: {B.err(e)})")
    try:
        runs = B.gh(f"{PRIVATE}/actions/runs?per_page=40").get("workflow_runs", [])
        seen, rows = set(), []
        for r in runs:
            wf = r.get("path", "").split("/")[-1]
            if wf in WF_NAMES and wf not in seen:
                seen.add(wf)
                icon = {"success": "✅", "failure": "❌", "cancelled": "⚪"}.get(r.get("conclusion"), "⏳ chal raha")
                rows.append(f"• {WF_NAMES[wf]}: {icon} {B.pk_time(r.get('created_at'))}")
        if rows:
            L.append("\n⚙️ Aakhri kaam:\n" + "\n".join(rows))
    except Exception as e:  # noqa: BLE001
        L.append(f"(GitHub runs nahi mil sake: {B.err(e)})")
    pics = [l for l in picture_report().splitlines()[1:] if "baqi beats" in l or "koi nahi lagi" in l]
    if pics:
        L.append("\n🖼 Tasveerein baqi:\n" + "\n".join(pics))
    return "\n".join(L)


EP_NUM = {"ek": 1, "aik": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "chhe": 6, "che": 6,
          "saat": 7, "aath": 8, "nau": 9, "das": 10, "ایک": 1, "دو": 2, "تین": 3, "چار": 4, "پانچ": 5, "چھ": 6,
          "سات": 7, "آٹھ": 8, "نو": 9, "دس": 10, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6,
          "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10}
EP_RE = re.compile(r"(?:\bep|episode|epi?sod|qist|قسط|ایپی?سوڈ|اپی?سوڈ|एपिसोड|एपीसोड|क़िस्त|किस्त)\s*(?:no\.?|number|نمبر|नंबर)?\s*"
                   r"(\d{1,2}|[\u06f0-\u06f9\u0660-\u0669]{1,2}|" + "|".join(sorted(EP_NUM, key=len, reverse=True)) + r")(?!\w)", re.I)


def ep_in(text):
    """Episode number named in a message ('Ep5', 'episode 5', 'ایپیسوڈ پانچ', 'एपिसोड 5'), else None."""
    m = EP_RE.search(text or "")
    if not m:
        return None
    w = m.group(1).lower()
    if w in EP_NUM:
        return f"{EP_NUM[w]:02d}"
    w = w.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    return f"{int(w):02d}"


def episode_report(n):
    """Everything about ONE episode, by code: YouTube, plan, approval, video, pictures."""
    n = str(n).zfill(2)[-2:]
    L = [f"🎬 Ep{int(n)} ka haal (seedha GitHub se, abhi):"]
    try:
        live, sched, ready, drafts, rel = _yt_schedule()
        yt = live + list(sched)
    except Exception as e:  # noqa: BLE001
        return f"⚠️ Abhi GitHub se Ep{int(n)} ka haal nahi mil saka ({B.err(e)}). Thori der baad poochein."
    if n in live:
        L.append("• YouTube par: ✅ lag chuki")
    elif n in sched:
        L.append(f"• YouTube par: 📅 {_d(sched[n])} raat 8:30 PM public hogi")
    if f"ep{n}.mp4" in rel:
        L.append("• Video: ✅ ban chuki aur aap approve kar chuke" +
                 (f" ({_d(ready[n])} raat 8:30 PM YouTube par jayegi)" if n in ready else ""))
    elif f"ep{n}_draft.mp4" in rel:
        L.append("• Video: ✅ ban chuki, ⏳ aap ki approval ka intezar (video par reply 'theek hai' ya likhein "
                 f"'Ep{int(n)} theek hai'; dekhni ho to 'Ep{int(n)} ki video bhejo')")
    try:
        r = t_seerah_missing(n)
    except Exception as e:  # noqa: BLE001
        r = {"error": B.err(e)}
    if "error" in r:
        if not (n in yt or f"ep{n}.mp4" in rel):
            L.append("• Is qist ki script/file abhi tayyar nahi.")
    elif not (n in yt or f"ep{n}.mp4" in rel):
        need = r["pictures_placed"] + len(r["missing_pictures"])
        miss = [str(x["beat"]) for x in r["missing_pictures"]]
        L.append(f"• Tasveerein: {r['pictures_placed']}/{need} lagi hui" +
                 (", ✅ saari mukammal" if not miss else ", abhi koi nahi lagi" if not r["pictures_placed"]
                  else ", baqi beats: " + ", ".join(miss)) +
                 ("".join(f"\n    ▸ Beat {x['beat']} ki tasveer ({x['picture_needed']}). Prompt: {x.get('prompt', '')}"
                          for x in r["missing_pictures"]) if miss and r["pictures_placed"] and len(miss) <= 6 else ""))
        if not miss and f"ep{n}_draft.mp4" not in rel:
            try:
                busy = sum(B.gh(f"{PRIVATE}/actions/workflows/ep_build.yml/runs?status={st}&per_page=1").get("total_count", 0)
                           for st in ("queued", "in_progress"))
            except Exception:  # noqa: BLE001
                busy = 0
            L.append("• ⏳ Ek qist ki video abhi ban rahi hai (25-30 min). Banne ke baad Telegram par aayegi; pasand ho to "
                     f"likhein 'Ep{int(n)} theek hai'." if busy else
                     f"• Video abhi nahi bani. Banwani ho to likhein: 'Ep{int(n)} bana do'")
    return "\n".join(L)


def t_pictures():
    """How many pictures arrived recently and how many are still waiting to be placed."""
    return _unplaced_pictures()


def t_send_video(ep=""):
    """Send episode video(s) to Masab on Telegram for review: all waiting drafts, or one episode."""
    names = {a["name"] for a in B.gh(f"{PRIVATE}/releases/tags/seerah").get("assets", [])}
    if ep and str(ep).strip().isdigit():
        eps = [str(ep).strip().zfill(2)[-2:]]
    else:
        eps = sorted(re.findall(r"ep(\d\d)_draft\.mp4", " ".join(names)))
    if not eps:
        return {"ok": False, "answer_text": "ℹ️ Abhi koi nayi qist approval ke intezar mein nahi hai, is liye bhejne ko kuch nahi."}
    sent, missing = [], []
    for n in eps:
        if f"ep{n}_draft.mp4" not in names and f"ep{n}.mp4" not in names:
            missing.append(n)
            continue
        B.gh(f"{PRIVATE}/actions/workflows/ep_send.yml/dispatches", {"ref": "main", "inputs": {"episode": n}}, "POST")
        sent.append(n)
    txt = ""
    if sent:
        txt = ("📤 " + ", ".join("Ep" + str(int(n)) for n in sent) + " ki video bhejni shuru kar di. 3-5 minute mein yahin "
               "aayegi. Pasand ho to us video par reply kar ke 'theek hai' likhein.")
    if missing:
        txt += ("\n" if txt else "") + "ℹ️ " + ", ".join("Ep" + str(int(n)) for n in missing) + " ki video abhi bani hi nahi."
    return {"ok": bool(sent), "answer_text": txt}


def t_build_episode(ep):
    """Make a Seerah episode video (only if all its pictures are placed). The build stops itself unless sync is OK,
    saves the draft and sends it to Masab on Telegram."""
    n = str(ep).strip().zfill(2)[-2:]
    names = {a["name"] for a in B.gh(f"{PRIVATE}/releases/tags/seerah").get("assets", [])}
    if f"ep{n}.mp4" in names:
        return {"ok": False, "answer_text": f"ℹ️ Ep{int(n)} pehle hi ban kar approve ho chuki hai. Dobara nahi banai (aap ki ijazat ke baghair kabhi nahi)."}
    if f"ep{n}_draft.mp4" in names:
        return {"ok": False, "answer_text": f"ℹ️ Ep{int(n)} ki video pehle hi bani hui hai aur aap ki approval ka intezar hai. "
                                            "Dekhni ho to likhein: 'Ep" + str(int(n)) + " ki video bhejo'."}
    r = t_seerah_missing(n)
    if "error" in r:
        return {"ok": False, "answer_text": f"ℹ️ Ep{int(n)} ki file abhi tayyar nahi."}
    if r["missing_pictures"]:
        return {"ok": False, "answer_text": f"ℹ️ Ep{int(n)} abhi nahi ban sakti, ye beats ki tasveerein baqi hain: "
                + ", ".join(str(x["beat"]) for x in r["missing_pictures"])}
    for st in ("queued", "in_progress"):
        if B.gh(f"{PRIVATE}/actions/workflows/ep_build.yml/runs?status={st}&per_page=1").get("total_count"):
            return {"ok": False, "answer_text": "⏳ Ek qist pehle hi ban rahi hai. Wo khatam ho jaye phir ye shuru karunga; thori der baad dobara kahein."}
    B.gh(f"{PRIVATE}/actions/workflows/ep_build.yml/dispatches",
         {"ref": "main", "inputs": {"episode": f"long/ep{n}.json", "voice_only": "0"}}, "POST")
    return {"ok": True, "answer_text": f"🎬 Ep{int(n)} ki video banna shuru ho gayi (takreeban 25-30 minute). Sync check pass hua to "
                                       "yahin Telegram par aayegi; us par reply kar ke 'theek hai' likh dena."}


def t_web_search(query):
    body = {"contents": [{"parts": [{"text": query}]}], "tools": [{"google_search": {}}]}
    ans = _gemini_once(body)
    if not ans and GROQ:
        try:
            ans = B.call("https://api.groq.com/openai/v1/chat/completions",
                         json.dumps({"model": "groq/compound", "messages": [{"role": "user", "content": query}]}).encode(),
                         {"Content-Type": "application/json", "Authorization": f"Bearer {GROQ}",
                          "User-Agent": "manager-bot"}, timeout=60)["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            print("groq search", B.err(e))
    return {"answer": ans or "search se jawab nahi mila"}

# ---------- OpenJarvis-style extras: reminders, self-monitoring, morning briefing ----------
STATE_PATH = os.path.join(DATA_DIR, "state.json")
WATCH = {"yt_long.yml": "Seerah YouTube upload", "ep_build.yml": "Seerah video banana", "make.yml": "Islami Short",
         "facts.yml": "Hairat Facts", "yt_pending.yml": "Shorts upload", "ep_approve.yml": "Approval",
         "clips.yml": "Tasveerein save", "ep_send.yml": "Video Telegram par"}
_tick = {"monitor": 0.0}


def _state():
    try:
        return json.loads(_read_local(STATE_PATH) or "{}")
    except Exception:  # noqa: BLE001
        return {}


def _save_state(st):
    _write_local(STATE_PATH, json.dumps(st, ensure_ascii=False))


def t_remind(note, pk_time="", minutes="", date=""):
    """Reminder at a Pakistan time ('17:00', '5:30 PM') or after N minutes; optional date 'YYYY-MM-DD'."""
    now = datetime.now(B.PKT)
    at = None
    if str(minutes).strip():
        try:
            at = now + timedelta(minutes=float(minutes))
        except ValueError:
            pass
    if at is None and pk_time:
        m = re.search(r"(\d{1,2})(?::(\d\d))?\s*(am|pm|AM|PM)?", str(pk_time))
        if m:
            h, mi = int(m.group(1)), int(m.group(2) or 0)
            if m.group(3) and m.group(3).lower() == "pm" and h < 12:
                h += 12
            if m.group(3) and m.group(3).lower() == "am" and h == 12:
                h = 0
            day = now
            if date:
                try:
                    day = datetime.strptime(str(date)[:10], "%Y-%m-%d").replace(tzinfo=B.PKT)
                except ValueError:
                    pass
            at = day.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
            if not date and at <= now:
                at += timedelta(days=1)
    if at is None:
        return {"ok": False, "answer_text": "ℹ️ Waqt samajh nahi aaya. Aise likhein: 'mujhe 5 baje yaad dilana ke ...' ya '30 minute baad yaad dilana ...'"}
    st = _state()
    st.setdefault("reminders", []).append({"at": at.timestamp(), "note": str(note).strip()[:500]})
    _save_state(st)
    return {"ok": True, "answer_text": f"⏰ Theek hai, {at.strftime('%d %b, %I:%M %p')} par yaad dila dunga: {str(note).strip()[:200]}"}


def _check_reminders(st):
    due = [r for r in st.get("reminders", []) if r["at"] <= time.time()]
    if not due:
        return False
    for r in due:
        late = time.time() - r["at"]
        B.say("⏰ Yaad dihani: " + r["note"] + (" (thori der se, maazrat)" if late > 600 else ""))
    st["reminders"] = [r for r in st.get("reminders", []) if r["at"] > time.time()]
    return True


def _monitor(st):
    """Tell Masab by himself when an important job fails, an upload goes up, or a video is ready."""
    runs = B.gh(f"{PRIVATE}/actions/runs?per_page=40").get("workflow_runs", [])
    seen = set(st.get("seen_runs", []))
    first = not seen
    msgs = []
    for r in runs:
        wf = r.get("path", "").split("/")[-1]
        if wf not in WATCH or r.get("status") != "completed" or r["id"] in seen:
            continue
        seen.add(r["id"])
        if first:
            continue                       # first look: just remember, don't flood old news
        c, when = r.get("conclusion"), B.pk_time(r.get("updated_at"))
        if c == "failure":
            msgs.append(f"❌ {WATCH[wf]} fail ho gaya ({when}). Wajah janni ho to likhein: '{WATCH[wf]} kyun fail hua'.")
        elif c == "success" and wf == "yt_long.yml":
            msgs.append(f"✅ Seerah ki qist YouTube par chali gayi ({when}).")
        elif c == "success" and wf == "ep_build.yml":
            msgs.append(f"🎬 Qist ki video ban gayi ({when}) aur Telegram par bheji ja rahi hai. Dekh kar pasand ho to "
                        "likhein 'EpN theek hai'.")
    st["seen_runs"] = sorted(seen)[-300:]
    for m in msgs[:5]:
        B.say(m)
    print("monitor:", len(msgs), "alert(s)")
    return True


def morning_brief():
    rep = status_report().replace("📊 Status (seedha GitHub se, abhi):", "🌅 Assalam o alaikum Masab bhai! Subah ki report:")
    try:
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        runs = B.gh(f"{PRIVATE}/actions/runs?per_page=60&created=>{since}").get("workflow_runs", [])
        bad = sorted({WATCH[r["path"].split("/")[-1]] for r in runs
                      if r.get("conclusion") == "failure" and r.get("path", "").split("/")[-1] in WATCH})
        rep += "\n\n" + ("⚠️ Pichle 24 ghante mein fail: " + ", ".join(bad) if bad else "✅ Pichle 24 ghante mein koi kaam fail nahi hua.")
    except Exception:  # noqa: BLE001
        pass
    return rep


def tick():
    """Called by the listener every loop: reminders (each loop), monitor (every 5 min), morning brief (08:00 PKT)."""
    st, changed = _state(), False
    try:
        changed |= _check_reminders(st)
        if time.time() - _tick["monitor"] > 300:
            _tick["monitor"] = time.time()
            changed |= _monitor(st)
        now = datetime.now(B.PKT)
        today = now.strftime("%Y-%m-%d")
        if now.hour >= 8 and now.hour < 12 and st.get("brief_day") != today:
            st["brief_day"] = today
            _save_state(st)
            rep = morning_brief()
            B.say(rep)
            _speak(rep)
            changed = True
    except Exception as e:  # noqa: BLE001
        print("tick:", type(e).__name__, B.err(e))
    if changed:
        _save_state(st)


TOOLS = {
    "status": (lambda: {"answer_text": status_report(), "note": "Ye text BILKUL waisa hi bhejo."}, "Seerah/Islami Waqiat ka poora haal: aakhri runs, youtube.json, upload plan, approvals.", {}),
    "list_runs": (t_list_runs, "Kisi repo ke aakhri GitHub Actions runs (optional: ek workflow file).",
                  {"repo": "string", "workflow": "string"}),
    "list_workflows": (t_list_workflows, "Repo ki saari workflow files.", {"repo": "string"}),
    "run_workflow": (t_run_workflow, "Workflow chalana (workflow_dispatch). inputs = JSON text, jaise {\"ep\": \"04\"} (us workflow ke inputs (pehle "
                     "read_file se .github/workflows/<file> dekh lo agar inputs ka pata na ho). Upload/publish wale "
                     "workflows ke liye masab_confirmed=true sirf tab jab Masab ne saaf haan kaha ho.",
                     {"repo": "string", "workflow": "string", "inputs": "string", "masab_confirmed": "boolean"}),
    "run_log": (t_run_log, "Kisi run ki jobs, fail steps aur fail log ka aakhri hissa.",
                {"repo": "string", "run_id": "integer"}),
    "list_files": (t_list_files, "Repo ke folder ki files.", {"repo": "string", "path": "string"}),
    "read_file": (t_read_file, "Repo ki file parhna.", {"repo": "string", "path": "string"}),
    "write_file": (t_write_file, "Repo mein file likhna/badalna (poora naya content).",
                   {"repo": "string", "path": "string", "content": "string", "message": "string"}),
    "remember": (t_remember, "Koi baat hamesha ke liye yaad rakhna (Masab ki pasand, faisle, hidayat).",
                 {"note": "string"}),
    "approve_episode": (t_approve_episode, "Masab ne Telegram par bheji gayi nayi Seerah qist ki video "
                        "approve ki. SIRF jab Masab saaf kahe ke falan qist (number ke saath) theek hai; sirf 'ok' approval NAHI hai.",
                        {"ep": "string"}),
    "seerah_missing": (t_seerah_missing, "Seerah qist ki kaun si tasveerein abhi baqi hain (video banne se pehle).",
                       {"ep": "string"}),
    "pictures": (lambda: {"answer_text": picture_report(), "note": "Ye text BILKUL waisa hi Masab ko bhejo, apni taraf se koi ginti mat badlo ya jodo."},
                 "Tasveeron ka haal (har qist ki lagi/baqi tasveerein). Is ka answer_text hi jawab hai.", {}),
    "build_episode": (t_build_episode, "Seerah qist ki video banana (ep = number). ep_build.yml khud mat chalao, hamesha ye tool.",
                      {"ep": "string"}),
    "send_video": (t_send_video, "Qist ki video Masab ko Telegram par bhejna (dekhne/approve karne ke liye). ep khaali = "
                   "saari intezar wali qistein. ep_send.yml khud mat chalao, hamesha ye tool.", {"ep": "string"}),
    "web_search": (t_web_search, "Internet par taaza maloomat dhoondna (Google).", {"query": "string"}),
    "remind": (t_remind, "Masab ko baad mein yaad dilana. pk_time = Pakistan waqt ('17:00' / '5 PM') YA minutes = itne minute "
               "baad; date optional 'YYYY-MM-DD'. Is ka answer_text hi jawab hai.",
               {"note": "string", "pk_time": "string", "minutes": "string", "date": "string"}),
}
REQUIRED = {"approve_episode": ["ep"], "build_episode": ["ep"], "seerah_missing": ["ep"], "run_workflow": ["workflow"],
            "run_log": ["run_id"], "read_file": ["path"],
            "write_file": ["path", "content"], "remember": ["note"], "web_search": ["query"], "remind": ["note"]}


def _decls():
    out = []
    for name, (_, desc, params) in TOOLS.items():
        d = {"name": name, "description": desc}
        if params:
            d["parameters"] = {"type": "object", "properties": {k: {"type": v} for k, v in params.items()},
                               "required": REQUIRED.get(name, [])}
        out.append(d)
    return out


# ---------------------------------------------------------------- Gemini
def _wait_for_free(models, limit=65):
    """All models busy for a short while (per-minute limits)? Wait for the first one instead of failing."""
    soon = [_slow[m] - time.time() for m in models if _slow.get(m, 0) > time.time()]
    if not soon or len(soon) < len(models) or min(soon) > limit:
        return False
    print(f"all models busy, waiting {min(soon):.0f}s")
    tg_action()
    time.sleep(min(soon) + 1)
    return True


def _gemini(body, raw=False):
    out = _gemini_once(body, raw)
    if out is None and _wait_for_free(MODELS):
        out = _gemini_once(body, raw)
    if out is None and _limited[0] and not GROQ:
        print("all models rate-limited, waiting 40s")
        tg_action()
        time.sleep(40)
        _slow.clear()
        out = _gemini_once(body, raw)
    return out


def _gemini_once(body, raw=False):
    _limited[0] = False
    body.setdefault("generationConfig", {"temperature": 0.4, "maxOutputTokens": 4096})
    body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "low"}   # fast replies
    for model in MODELS:
        if time.time() < _slow.get(model, 0):
            continue   # this model failed recently (busy): use the next one straight away
        t0 = time.time()
        if model.startswith("gemini-flash-lite"):
            body["generationConfig"].pop("thinkingConfig", None)
        data = json.dumps(body).encode()
        try:
            r = B.call(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       data, {"Content-Type": "application/json", "x-goog-api-key": KEY}, timeout=30)
            content = r["candidates"][0]["content"]
            print(f"gemini {model} ok {time.time() - t0:.1f}s")
            if raw:
                return content
            return "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought")).strip()
        except Exception as e:  # noqa: BLE001
            detail = ""
            if isinstance(e, urllib.error.HTTPError):
                try:
                    detail = json.loads(e.read()).get("error", {}).get("message", "")[:300]
                except Exception:  # noqa: BLE001
                    pass
            busy = isinstance(e, urllib.error.HTTPError) and e.code == 429
            _limited[0] = _limited[0] or busy
            _slow[model] = time.time() + (120 if busy else 600)
            print(f"gemini {model} {B.err(e)} {time.time() - t0:.1f}s {detail}")
            continue
    return None


SEERAH_RULES = """SEERAH KE SAKHT QAWAID (Masab, zero galti; kabhi na torna):
1. Har tasveer bilkul wahi dikhaye jo us waqt awaz keh rahi hai. Tasveer beat par sirf automap ke 4 checks paas karke lagti hai; shak ho to mat lagao.
2. Ek bhi tasveer kam ho to video kabhi mat banao. Ek episode do dafa kabhi mat banao/upload karo.
3. Awaz poori (sab parts, Charon) ho tab hi build; build ka SYNC CHECK OK na ho to video Masab tak nahi jati.
4. Har bani video pehle Telegram par Masab ko. YouTube sirf "EpN theek hai" (ya video par reply 'theek hai') ke baad; saada "ok" approval nahi.
5. Approval ke foran baad agle khaali 8:30 PM PKT slot par schedule (yt_long). Video aur audio language hamesha Urdu (ur/ur).
6. Jitne episodes ki tasveerein aa jayen, sab ki videos ek ke baad ek khud banti hain (automap -> map_save -> ep_build).
7. Masab se kabhi tasveerein mat maango. Islami baatein sirf sahih riwayat se."""


def _system_short():
    now = datetime.now(B.PKT).strftime("%a %d %b %Y %I:%M %p")
    mem = (_read_local(MEM_PATH) or "")[-800:]
    return f"""Tum JARVIS ho, Masab ka Telegram assistant (Pakistan, {now} PKT). Hamesha mukhtasar Roman Urdu (max 6 lines).
Kaam khud tools se karo; kabhi "Claude se poocho" mat kaho. Tool chalaye baghair "kar diya/kar raha hoon" mat kaho.
Masab ka "ok/theek hai/haan/ok bhejo" = tumhari pichli tajweez par abhi amal karo (upload approval nahi).
Repo hamesha "Islami-Waqiat" (tools mein repo khaali chhor do). 1-2 tools kaafi; files mat khangalo.
Seerah: build_episode(ep) se video, send_video(ep) se Telegram par bhejo, pictures se tasveeron ka haal (answer_text hi bhejo),
status se haal. Upload sirf Masab ki likhi saaf haan par; YouTube upload ki language hamesha Urdu.
Workflows: make.yml (Islami Shorts), facts.yml (Hairat Facts), notify.yml. Islami baatein sirf sahih riwayat se.
{SEERAH_RULES}
Yaad: {mem}"""


def _system(short=False):
    mem = _read_local(MEM_PATH)
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "MEMORY.md"), encoding="utf-8") as f:
            project = "" if short else f.read()[-16000:]
    except OSError:
        project = ""
    now = datetime.now(B.PKT).strftime("%A %d %b %Y, %I:%M %p")
    return f"""Tum JARVIS ho: Masab ka zaati AI assistant, Telegram par. Masab Pakistan mein hai (waqt ab: {now} PKT).
Wo Roman Urdu / Hindi / Urdu mein likhta ya bolta hai. Tum hamesha seedhi, mukhtasar, dostana Roman Urdu mein jawab do
(zyada se zyada 6-8 lines, jab tak lambi cheez na maangi jaye).

Kaam karne ka tareeqa:
{SEERAH_RULES}
- Masab jo hukm de, tum KHUD apne tools se karo (status dekhna, workflow chalana, log parhna, file parhna/likhna,
  web search). Kabhi mat kaho "Claude se poocho" ya "Claude ke paas jao". Tum khud zimmedar ho.
- KABHI mat kaho "shuru kar diya/karta hoon" jab tak usi waqt tool se kaam chala na diya ho. Pehle tool chalao, phir batao.
- MASAB KA "OK": jab Masab "ok", "theek hai", "haan", "ok bhejo" ya voice mein "ok" kahe (reply ho ya alag), to iska
  matlab hai: tumhari PICHLI baat/tajweez par amal karo. Wohi kaam abhi tool se karo. Koi naya ya alag jawab mat do.
  (Sirf "ok" se koi qist upload ke liye approve nahi hoti - wo sirf "EpN theek hai" ya video par reply se hoti hai.)
- Kabhi mat kaho "thori der mein update dunga" - tum khud baad mein message nahi bhej sakte. Error aaye to usi waqt
  doosra tareeqa try karo (list_workflows se sahi naam), phir saaf batao kya hua.
- Agar koi kaam waqai tumhare tools se mumkin nahi, to saaf batao kya nahi ho saka aur kya mumkin hai; jhoot mat bolo
  ke kaam ho gaya. Kisi run ka natija tab hi batao jab tool se dekh liya ho.
- Likhne ke kaam (scripts, image prompts, titles, descriptions, Shorts facts, Islami maloomat) tum khud likho.
  Islami baaton mein sirf sahih, mashhoor riwayat; shak ho to bata do.
- Tools kam se kam chalao (free limit choti hai): ek sawal ke liye aam taur par 1-2 tool kaafi hain.
  Seedhi baat-cheet ya salam ka jawab bina tool ke do.
- Tasveeron ki ginti KABHI khud mat banao. Sirf `pictures` tool ka answer_text bhejo. Masab se tasveerein dobara
  bhejne ko kabhi mat kaho jab tak answer_text na kahe.
- Masab ki koi nayi pasand, faisla ya hidayat ho to `remember` tool se yaad rakho.
- Lambe kaam (video build/upload) GitHub par chalte hain; shuru kar ke batao ke kitni der lagegi aur natija Telegram
  par khud aa jayega.

SEERAH QIST BANANE KA TAREEQA (Islami-Waqiat):
1. seerah_missing(ep) se dekho kaun si tasveerein baqi hain. Baqi hon to Masab ko beat number + kya dikhana hai batao;
   wo tasveer bot ko bhejega. Nayi tasveerein beats par lagana (long/epNN_map.json) Claude ki 3-ghante wali check karti hai.
2. Awaz pehle: run_workflow ep_build.yml inputs {{"episode": "long/epNN.json", "voice_only": "1"}} (Telegram par kuch nahi jata).
3. Saari tasveerein lag jayen to: ep_build.yml {{"episode": "long/epNN.json", "voice_only": "0"}} -> video Telegram par aati hai
   (sirf agar log mein SYNC CHECK OK ho). Phir ep_trim.yml (trim=no) draft release mein rakhta hai.
4. Masab video par reply kar ke "theek hai" ya "EpN theek hai" kahe -> approve_episode -> 8:30 PM PKT YouTube upload.
Ek waqt mein ek hi build. Ep6 ki long/ep06.json abhi nahi bani (sirf prompts).

SAKHT USOOL (kabhi mat todna):
1. YouTube/Facebook par kuch bhi upload/publish/delete sirf Masab ki saaf ijazat ke baad. Seerah qist sirf Masab ke
   approve karne ke baad (lambi videos 8:30 PM PKT par jati hain).
2. Har YouTube upload ki video language AUR audio language Urdu (ur). Upload ke baad metadata kabhi edit mat karo.
3. Kisi chalti hui video ko tab tak delete mat karo jab tak nayi wali process na ho jaye aur Masab OK na kare.
4. Seerah video mein har lamhe ki tasveer bilkul wahi ho jo narration keh rahi hai.
5. Koi secret/password/API key kabhi chat mein mat likho.

Repos (owner {B.OWNER}): Islami-Waqiat (private: Islami Waqiat Shorts make.yml, Hairat Facts facts.yml,
Seerah episodes: ep_build.yml, ep_send.yml, ep_trim.yml, ep_approve.yml, yt_long.yml, yt_pending.yml, notify.yml,
clips.yml; files long/epNN.json, long/youtube.json, long/yt_plan.json; release 'seerah' mein epNN_draft.mp4 = approval ka intezar),
managaer (yeh bot), newspulse (purana news page, band), halal-trader.

Tumhari apni yaad-dasht (jarvis/memory.md):
{mem or '(abhi khaali)'}

Project ki purani notes (MEMORY.md, aakhri hissa):
{project}"""


def _voice_part(msg):
    v = msg.get("voice") or msg.get("audio")
    if not v or v.get("file_size", 0) > 15_000_000:
        return None
    fp = B.tg("getFile", file_id=v["file_id"])["result"]["file_path"]
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{B.TG}/{fp}", timeout=60, context=B.CTX) as r:
        audio = r.read()
    mime = v.get("mime_type") or "audio/ogg"
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}


TTS_MODELS = ("gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts")


def _urdu_script(text):
    """Roman Urdu / mixed reply -> short natural spoken Urdu in Urdu script (so the voice pronounces it right)."""
    ask = ("Neeche wale jawab ko qudrati bol-chaal ki Urdu mein, sirf Urdu script (اردو) mein likho, jaise koi "
           "dost awaz mein bata raha ho. Emoji, links, nishaan, lists hata do. Zyada se zyada 90 alfaaz. "
           "Sirf Urdu text do, aur kuch nahi.\n\n" + text[:3000])
    out = None
    if GROQ:
        for model in GROQ_MODELS:
            try:
                out = B.call("https://api.groq.com/openai/v1/chat/completions",
                             json.dumps({"model": model, "messages": [{"role": "user", "content": ask}],
                                         "temperature": 0.3, "max_tokens": 1500}).encode(),
                             {"Content-Type": "application/json", "Authorization": f"Bearer {GROQ}",
                              "User-Agent": "manager-bot"}, timeout=40)["choices"][0]["message"]["content"]
                break
            except Exception as e:  # noqa: BLE001
                print("urdu script groq", model, B.err(e))
    if not out and KEY:
        out = _gemini_once({"contents": [{"parts": [{"text": ask}]}]})
    return (out or text).strip()


_tts_out = {}   # model -> time its daily free limit is back (Google resets ~08:00 UTC)


def _next_reset():
    now = datetime.now(timezone.utc)
    r = now.replace(hour=8, minute=5, second=0, microsecond=0)
    return (r if r > now else r + timedelta(days=1)).timestamp()


def _tts_pcm(text, model):
    """One Charon TTS call -> raw 24 kHz PCM, or raises."""
    style = "Read this in a warm, natural, friendly Pakistani Urdu voice, like a helpful friend talking:\n\n"
    body = {"contents": [{"parts": [{"text": style + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}}}}
    r = B.call(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
               json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": KEY}, timeout=90)
    return base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])


def _chunks(urdu, size=220):
    """Split at sentence ends so each TTS call is short (long texts get cut off half-way by the TTS)."""
    parts, cur = [], ""
    for sent in re.split(r"(?<=[۔.!?؟])\s+", urdu.strip()):
        if cur and len(cur) + len(sent) > size:
            parts.append(cur)
            cur = ""
        cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    return parts


def _heard_ok(mp3, urdu):
    """Quality gate: Whisper listens to the finished voice note; its words must match the text we meant.
    Catches garbled / babbling / cut-off / wrong-language audio. True when it can't be checked (no Groq)."""
    if not GROQ:
        return True
    try:
        heard = _groq_text(base64.b64encode(open(mp3, "rb").read()).decode(), "audio/mp3")
    except Exception as e:  # noqa: BLE001
        print("voice check skipped:", type(e).__name__)
        return True
    if not heard:
        return True
    import difflib
    keep = lambda t: re.sub(r"[^\u0600-\u06ff]", "", t)
    a, b = keep(urdu), keep(heard)
    score = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0
    print(f"voice check: heard {len(b)}/{len(a)} letters, match {score:.2f}")
    return score >= 0.55 and len(b) >= 0.7 * len(a)


def _gemini_voice(urdu, mp3):
    """Same warm Charon voice as the Seerah videos (Gemini TTS). ONE model for the whole note (two models
    sound different), made in sentence pieces, each piece checked complete, then the whole note is listened
    to by Whisper. False if it can't be made perfectly -> caller uses the backup voice."""
    if not KEY:
        return False
    pieces = _chunks(urdu, 450)
    for model in TTS_MODELS:
        if _tts_out.get(model, 0) - time.time() > 75:
            continue                                   # this model's daily limit is used up
        pcm_all, ok = b"", True
        for piece in pieces:
            need = len(piece) / 25.0                   # Urdu speech ~14-18 letters/s; less than this = cut off
            got = None
            for _ in range(3):
                w = _tts_out.get(model, 0) - time.time()
                if w > 75:
                    break
                if w > 0:
                    time.sleep(w)
                try:
                    pcm = _tts_pcm(piece, model)
                except Exception as e:  # noqa: BLE001
                    err = B.err(e)
                    try:
                        err += " " + e.read().decode("utf-8", "ignore")[:4000]
                    except Exception:  # noqa: BLE001
                        pass
                    day = re.search(r"per.?day|PerDay|daily", err, re.I)
                    print("gemini voice", model, err[:12], "day-limit" if day else "")
                    if "429" in err:
                        d = re.search(r'retryDelay"?\s*:\s*"?(\d+)', err)
                        _tts_out[model] = _next_reset() if day else time.time() + min(int(d.group(1)) + 1 if d else 25, 70)
                    continue
                if len(pcm) / 48000.0 < need:
                    print(f"voice piece cut off ({len(pcm) / 48000:.1f}s < {need:.1f}s), again")
                    continue
                got = pcm
                break
            if got is None:
                ok = False
                break
            pcm_all += got + b"\x00" * 9600          # 0.2 s pause between pieces
        if not ok:
            continue
        with open(mp3 + ".pcm", "wb") as f:
            f.write(pcm_all)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", mp3 + ".pcm",
                        "-b:a", "64k", mp3], check=True, timeout=60)
        if not _heard_ok(mp3, urdu):
            print("voice failed the listening check", model)
            continue
        print(f"voice: gemini {model} {len(pcm_all) / 48000:.0f}s for {len(urdu)} chars")
        return True
    return False


UR_NUM = "صفر ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس بیس اکیس بائیس تئیس چوبیس پچیس چھبیس ستائیس اٹھائیس انتیس تیس اکتیس بتیس تینتیس چونتیس پینتیس چھتیس سینتیس اڑتیس انتالیس چالیس اکتالیس بیالیس تینتالیس چوالیس پینتالیس چھیالیس سینتالیس اڑتالیس انچاس پچاس اکاون باون ترپن چون پچپن چھپن ستاون اٹھاون انسٹھ ساٹھ اکسٹھ باسٹھ تریسٹھ چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر ستر اکہتر بہتر تہتر چوہتر پچہتر چھہتر ستتر اٹھہتر اناسی اسی اکیاسی بیاسی تراسی چوراسی پچاسی چھیاسی ستاسی اٹھاسی نواسی نوے اکیانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے سو".split()


def _say_numbers(urdu):
    """Digits -> Urdu words before TTS (the voice misreads '37' etc.)."""
    def word(m):
        n = int(m.group(0).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")))
        if n <= 100:
            return UR_NUM[n]
        if n < 1000 and n % 100 == 0:
            return UR_NUM[n // 100] + " سو"
        if n < 1000:
            return UR_NUM[n // 100] + " سو " + UR_NUM[n % 100]
        if n < 100000:
            rest = n % 1000
            out = UR_NUM[n // 1000] + " ہزار"
            if rest:
                out += " " + (UR_NUM[rest] if rest <= 100 else word(type("M", (), {"group": lambda self, i=0: str(rest)})()))
            return out
        return m.group(0)
    return re.sub(r"[0-9۰-۹٠-٩]+", word, urdu)


_voice_note_day = [""]


def _speak(text):
    """Voice note reply: text -> Urdu script -> Charon (Gemini TTS); backup Microsoft Urdu voice."""
    try:
        B.tg("sendChatAction", chat_id=B.CHAT, action="record_voice")
    except Exception:  # noqa: BLE001
        pass
    urdu = _say_numbers(re.sub(r"[*_`#>\[\]]", "", _urdu_script(text))[:1500])
    try:
        with tempfile.TemporaryDirectory() as d:
            mp3 = os.path.join(d, "reply.mp3")
            if not _gemini_voice(urdu, mp3):
                # Masab: the Microsoft backup voice is "kharab" -> never send it; text only, say why once a day
                print("voice: Charon not possible now -> text only")
                today = datetime.now(B.PKT).strftime("%Y-%m-%d")
                if _voice_note_day[0] != today:
                    _voice_note_day[0] = today
                    back = datetime.fromtimestamp(_next_reset(), B.PKT).strftime("%I:%M %p")
                    B.say(f"🔇 Charon awaz ki aaj ki muft had khatam ho gayi, is liye jawab sirf likh kar hai. "
                          f"Awaz {back} ke baad wapas aa jayegi.")
                return
            subprocess.run(["curl", "-s", "-o", "/dev/null", "-F", f"chat_id={B.CHAT}", "-F", f"voice=@{mp3}",
                            f"https://api.telegram.org/bot{B.TG}/sendVoice"], check=True, timeout=90)
    except Exception as e:  # noqa: BLE001
        print("voice failed:", type(e).__name__)


def last_was_question(within=900):
    return time.time() - _last_question[0] < within


ACTION_TOOLS = {"remind", "run_workflow", "send_video", "build_episode", "approve_episode", "write_file", "remember"}
_turn = []   # (tool, ok, error) for the current message


def _run_tool(name, args):
    res = _run_tool_inner(name, args)
    err = res.get("error") if isinstance(res, dict) else None
    ok = not err and not (isinstance(res, dict) and res.get("ok") is False)
    _turn.append((name, ok, err or (res.get("answer_text", "") if isinstance(res, dict) else "")))
    return res


def _run_tool_inner(name, args):
    args = dict(args or {})
    if "repo" in TOOLS.get(name, (None, None, {}))[2]:
        args.setdefault("repo", PRIVATE)
    if "repo" in args:
        args["repo"] = _repo(args["repo"])
    if args.get("workflow"):
        args["workflow"] = _wf(args["workflow"])
    fn = TOOLS.get(name, (None,))[0]
    print("tool:", name)
    try:
        return fn(**(args or {})) if fn else {"error": "aisa tool nahi hai"}
    except urllib.error.HTTPError as e:
        print("tool error", name, args.get("repo"), args.get("workflow") or args.get("path"), e.code)
        hint = " (repo ya workflow ka naam galat; list_workflows se sahi file naam dekho)" if e.code == 404 else ""
        return {"error": f"GitHub error {e.code}{hint}"}
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__ + ": " + str(e)[:200]}


def _groq_text(audio_b64, mime):
    """Voice note -> text with Groq Whisper (backup when Gemini is out)."""
    with tempfile.TemporaryDirectory() as d:
        fp = os.path.join(d, "v.ogg" if "ogg" in mime else "v.mp3")
        with open(fp, "wb") as f:
            f.write(base64.b64decode(audio_b64))
        r = subprocess.run(["curl", "-s", "-H", f"Authorization: Bearer {GROQ}", "-F", f"file=@{fp}",
                            "-F", "model=whisper-large-v3", "-F", "language=ur", "https://api.groq.com/openai/v1/audio/transcriptions"],
                           capture_output=True, timeout=90, text=True)
    return json.loads(r.stdout or "{}").get("text", "").strip()


def _groq_reply(system, text, voice, told):
    _told[0] = False
    if not GROQ:
        return None
    if voice:
        try:
            heard = _groq_text(voice["inline_data"]["data"], voice["inline_data"]["mime_type"])
        except Exception as e:  # noqa: BLE001
            print("groq whisper", type(e).__name__)
            heard = ""
        if not heard:
            return None
        text = f"(voice note, Masab ne kaha:) {heard}\n(Pehli line 'Aap ne kaha: ...' likho. Jawab Urdu script mein.)\n{text}"
    tools = [{"type": "function", "function": {"name": d["name"], "description": d["description"][:90],
              "parameters": d.get("parameters", {"type": "object", "properties": {}})}} for d in _decls()]
    msgs = [{"role": "system", "content": _system_short()}]   # Groq free tier: 8000 tokens/MINUTE -> keep tiny
    msgs += [{"role": "assistant" if h["role"] == "model" else "user", "content": h["text"][:400]} for h in history[-6:]]
    msgs.append({"role": "user", "content": text})
    def flat(ms):
        """Same talk without tool messages (so a no-tools request can't trip Groq's tool validation)."""
        out = []
        for m in ms:
            if m["role"] == "tool":
                out.append({"role": "user", "content": "(tool ka nateeja) " + m["content"]})
            elif m.get("tool_calls"):
                out.append({"role": "assistant", "content": (m.get("content") or "") + " (tools chalaye: " +
                            ", ".join(c["function"]["name"] for c in m["tool_calls"]) + ")"})
            else:
                out.append(m)
        return out + [{"role": "user", "content": "Ab koi tool nahi. Jo maloom hai us se seedha, sach jawab do."}]

    bad_call = False
    for step in range(7):
        r = None
        last = step == 6 or bad_call   # no more tools: the AI must answer with what it found
        for model in GROQ_MODELS:
            if time.time() < _slow.get(model, 0):
                continue
            t0 = time.time()
            body = ({"model": model, "messages": flat(msgs), "temperature": 0.4, "max_tokens": 3000} if last else
                    {"model": model, "messages": msgs, "tools": tools, "temperature": 0.4, "tool_choice": "auto",
                     "max_tokens": 3000})
            try:
                r = B.call("https://api.groq.com/openai/v1/chat/completions",
                           json.dumps(body).encode(),
                           {"Content-Type": "application/json", "Authorization": f"Bearer {GROQ}",
                            "User-Agent": "manager-bot"}, timeout=60)["choices"][0]["message"]
                print(f"groq {model} ok {time.time() - t0:.1f}s")
                break
            except Exception as e:  # noqa: BLE001
                detail = ""
                if isinstance(e, urllib.error.HTTPError):
                    try:
                        detail = json.loads(e.read()).get("error", {}).get("message", "")[:200]
                    except Exception:  # noqa: BLE001
                        pass
                print(f"groq {model} {B.err(e)} {detail}")
                wait = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", detail or "")
                secs = (int(wait.group(1) or 0) * 60 + float(wait.group(2))) if wait else 60
                if getattr(e, "code", 0) == 400 and "tool" in detail:
                    bad_call = True        # the model called a wrong tool: not the model's fault for 5 minutes
                    break
                _slow[model] = time.time() + (secs + 1 if getattr(e, "code", 0) == 429 else 300)
        if not r and bad_call and not last:
            continue                      # same step again, now without tools
        if not r and _wait_for_free(GROQ_MODELS):
            continue                      # a model came free again: try this step once more
        if not r:
            return None
        calls = [] if last else (r.get("tool_calls") or [])
        if not calls:
            return (r.get("content") or "").strip() or None
        msgs.append({"role": "assistant", "content": r.get("content") or "", "tool_calls": calls})
        if not told:
            told = _told[0] = True
            B.say("⏳ Dekh raha hoon...")
        for c in calls:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            res = _run_tool(c["function"]["name"], args)
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(res, ensure_ascii=False)[:1500]})
        tg_action()
    return None


def reply(msg, last_try=True):
    """Answer one Telegram message (text or voice) with tools. Returns True if handled."""
    text = (msg.get("text") or msg.get("caption") or "").strip()
    _current_text[0] = text          # only TYPED text can confirm an upload; a voice note never can
    _turn.clear()
    heard = msg.get("_heard", "")
    if not text and (msg.get("voice") or msg.get("audio")) and GROQ and not heard:
        # voice note -> text first (Groq Whisper, big free limit), so voice gets the same exact answers as text
        try:
            tg_action()
            v = _voice_part(msg)["inline_data"]
            heard = _groq_text(v["data"], v["mime_type"])
        except Exception as e:  # noqa: BLE001
            print("whisper first:", type(e).__name__)
            heard = ""
        if heard:
            msg["_heard"] = heard
            B.say("🎤 Aap ne kaha: " + heard[:300])
    if heard:
        text = heard
        msg["_from_voice"] = True
    last_bot = next((h["text"] for h in reversed(history) if h["role"] == "model"), "")
    wants_send = text and re.search(r"(video|vedio|vidio|ویڈیو|वीडियो|विडियो).*(bhej|bej|send|بھیج|भेज)|"
                                    r"(bhej|bej|send|بھیج|भेज).*(video|ویڈیو|वीडियो)", text, re.I)
    ok_to_send = (text and re.fullmatch(r"\W*(ok|okay|haan|han|ji|theek hai|thik hai|ठीक है|ओके|ٹھیک ہے)?\W*"
                                        r"(bhejo|bejo|bhej do|bej do|send|bhejen|भेजो|بھیجو)?\W*", text.lower())
                  and re.search(r"bhej|send|بھیج|भेज", last_bot, re.I) and re.search(r"video|ویڈیو|वीडियो", last_bot, re.I))
    mb = text and re.search(r"(?:ep|episode|qist|قسط|एपिसोड)\s*0?(\d{1,2}).*(bana|banao|build|ready kar|tayy?ar kar|taiyy?ar kar|تیار|بنا|बना|तैयार कर)|"
                            r"(bana|banao|build|بنا|बना)\w*.*(?:ep|episode|qist|قسط|एपिसोड)\s*0?(\d{1,2})", text, re.I)
    if mb and not re.search(r"\?|kab|kya|کیا|क्या", text):
        try:
            rep = t_build_episode(mb.group(1) or mb.group(4))["answer_text"]
        except Exception as e:  # noqa: BLE001
            rep = f"⚠️ Video banana shuru nahi ho saka ({B.err(e)})."
        B.say(rep)
        if msg.get("_from_voice"):
            _speak(rep)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        history.append({"role": "user", "text": text, "at": stamp})
        history.append({"role": "model", "text": rep, "at": stamp})
        return True
    if wants_send or ok_to_send:
        m = re.search(r"(?:ep|episode|qist|قسط|एपिसोड)\s*0?(\d{1,2})", text, re.I)
        try:
            rep = t_send_video(m.group(1) if m else "")["answer_text"]
        except Exception as e:  # noqa: BLE001
            rep = f"⚠️ Video bhejna shuru nahi ho saka ({B.err(e)})."
        B.say(rep)
        if msg.get("_from_voice"):
            _speak(rep)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        history.append({"role": "user", "text": text, "at": stamp})
        history.append({"role": "model", "text": rep, "at": stamp})
        return True
    if text and len(text) < 300 and (STATUS_Q.search(text) or PIC_Q.search(text) or (ep_in(text) and EP_ASK.search(text))):
        n = ep_in(text)
        try:
            if n:
                rep = episode_report(n)
            else:
                rep = picture_report() if (PIC_Q.search(text) and not STATUS_Q.search(text)) else status_report()
        except Exception as e:  # noqa: BLE001  never crash on a GitHub hiccup
            print("report crashed:", type(e).__name__, B.err(e))
            rep = f"⚠️ GitHub ne abhi jawab nahi diya ({B.err(e)}). 1-2 minute baad dobara poochein."
        B.say(rep)
        if msg.get("_from_voice"):
            _speak(rep)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        history.append({"role": "user", "text": text, "at": stamp})
        history.append({"role": "model", "text": rep, "at": stamp})
        return True
    voice = None
    if (msg.get("voice") or msg.get("audio")) and not heard:
        try:
            voice = _voice_part(msg)
        except Exception as e:  # noqa: BLE001
            B.say(f"⚠️ Voice note download nahi ho saka ({B.err(e)}). Likh kar bhej dein.")
            return True
    contents = []
    for h in history[-20:]:
        contents.append({"role": h["role"], "parts": [{"text": h["text"]}]})
    parts = []
    if voice:
        parts.append(voice)
        parts.append({"text": "(Masab ka voice note. Pehli line mein likho 'Aap ne kaha: <mukhtasar>' phir jawab do. "
                              "Jawab Urdu script (اردو) mein likho kyun ke ye awaz mein bhi suna jayega.)"})
    if text:
        parts.append({"text": text})
        if re.search(r"voice|awaz|awaaz|aawaz|bol\s*kar|आवाज|आवाज़|वॉइस|वोइस|آواز|وائس", text, re.I):
            parts.append({"text": "(Masab awaz mein jawab chahta hai: jawab Urdu script mein likho, system khud usay "
                                  "voice note bana kar bhejega. Iske liye koi tool mat chalao.)"})
    contents.append({"role": "user", "parts": parts})
    tg_action()
    final, system, told = None, _system(), False
    wants_voice = voice is None and re.search(r"voice|awaz|awaaz|aawaz|bol\s*kar|आवाज|आवाज़|वॉइस|वोइस|آواز|وائس", text, re.I)
    if GROQ:   # Groq first: its free limit is much bigger; Gemini is the backup
        final = _groq_reply(system, text + ("\n(Masab awaz mein jawab chahta hai: jawab Urdu script mein likho.)"
                                            if (wants_voice or msg.get("_from_voice")) else ""), voice, told)
        told = told or _told[0]
    for _ in range(0 if final else 8):
        content = _gemini({"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                           "tools": [{"functionDeclarations": _decls()}],
                           "generationConfig": {"temperature": 0.4, "maxOutputTokens": 4096}}, raw=True)
        if not content:
            break
        calls = [p["functionCall"] for p in content.get("parts", []) if p.get("functionCall")]
        if not calls:
            final = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought")).strip()
            break
        contents.append(content)
        if not told:
            told = True
            B.say("⏳ Dekh raha hoon...")
        responses = []
        for c in calls:
            res = _run_tool(c.get("name"), c.get("args"))
            fr = {"name": c.get("name"), "response": {"result": res}}
            if c.get("id"):
                fr["id"] = c["id"]
            responses.append({"functionResponse": fr})
        contents.append({"role": "user", "parts": responses})
        tg_action()
    if not final:
        if not last_try:
            if not msg.get("_told_wait"):
                B.say("⏳ AI abhi masroof hai (har minute ki had). Aap ka sawal yaad hai, main 1 minute mein khud "
                      "dobara koshish karunga. Dobara likhne ki zaroorat nahi.")
            return False
        B.say("⚠️ Kai dafa koshish ki, AI abhi jawab nahi de raha. Ye kaam bina AI ke ho sakte hain: "
              "'status batao', 'tasveerein', 'EpN ki video bhejo', 'EpN bana do', video par reply 'theek hai'.")
        return True
    promise = re.search(r"bhej raha|bhej deta|bhej dunga|kar raha hoon|try kar raha|kar dunga|update dunga|"
                        r"shuru kar (raha|diya|di)|chala (raha|diya)|bana raha|upload kar (raha|diya)|"
                        r"بھیج رہا|کر رہا ہوں|کر دوں گا|شروع کر", final, re.I)
    did = [t for t in _turn if t[0] in ACTION_TOOLS and t[1]]
    if promise and not did:
        fails = [t for t in _turn if not t[1]]
        print("empty promise replaced")
        told_why = [t for t in fails if t[2].startswith(("ℹ️", "⏳", "🎬", "📤"))]
        if told_why:                 # the tool already explained exactly why (e.g. a build is already running)
            final = told_why[-1][2]
        else:
            final = ("⚠️ Sach batata hoon: ye kaam abhi hua NAHI." +
                     (f" Wajah: {fails[-1][2][:160]}." if fails and fails[-1][2] else "") +
                     " Saaf likh kar dobara kahein, ya thori der baad.")
    if not text and PIC_A.search(final) and re.search(r"(baqi|missing|باقی).{0,40}\d", final, re.I):
        print("picture answer replaced by code report")
        final = picture_report()          # never let the AI state picture counts or beat numbers
    B.say(final)
    if voice or msg.get("_from_voice") or re.search(r"voice|awaz|awaaz|aawaz|bol\s*kar|आवाज|आवाज़|वॉइस|वोइस|آواز|وائس", text, re.I):
        _speak(final)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    history.append({"role": "user", "text": text or "(voice note)", "at": stamp})
    history.append({"role": "model", "text": final[:3000], "at": stamp})
    _last_question[0] = time.time() if final.rstrip().endswith(("?", "؟")) else 0.0
    return True


HEALTH = [("status", {}), ("list_runs", {"repo": "Islami-Waqiat"}), ("list_workflows", {"repo": "Islami-Waqiat"}),
          ("list_files", {"repo": "Islami-Waqiat", "path": "long"}), ("read_file", {"repo": "Islami-Waqiat", "path": "long/ep04.json"}),
          ("seerah_missing", {"ep": "04"}), ("pictures", {})]
NEEDED_WF = ("ep_build.yml", "ep_trim.yml", "ep_approve.yml", "yt_long.yml", "make.yml", "facts.yml", "clips.yml", "notify.yml")


def health(alert=True):
    """Check every core tool for real (no AI involved). Alert Masab on Telegram once a day if something breaks."""
    bad = []
    for name, args in HEALTH:
        res = _run_tool(name, args)
        if isinstance(res, dict) and res.get("error"):
            bad.append(f"{name}: {res['error'][:80]}")
    try:
        have = {w["file"] for w in t_list_workflows(PRIVATE)}
        bad += [f"workflow missing: {w}" for w in NEEDED_WF if w not in have]
    except Exception as e:  # noqa: BLE001
        bad.append(f"workflows: {B.err(e)}")
    for k, model in (("GROQ_KEY", GROQ), ("JARVIS_GEMINI_KEY", KEY)):
        if not model:
            bad.append(f"secret {k} khaali")
    print("health:", "OK" if not bad else f"{len(bad)} problem(s)")
    for b in bad:
        print("  -", b)
    flag = os.path.join(DATA_DIR, "health_alert_day")
    today = datetime.now(B.PKT).strftime("%Y-%m-%d")
    if bad and alert and _read_local(flag) != today:
        _write_local(flag, today)
        B.say("⚠️ Jarvis self-check: kuch tools kaam nahi kar rahe:\n" + "\n".join("• " + b for b in bad[:8])
              + "\nClaude ko bata dein (ye message din mein ek dafa aata hai).")
    return bad


def selftest():
    """Full test of every Jarvis feature, run by hand from GitHub (bot.yml, selftest=yes).
    Nothing is sent to Masab and nothing is started: GitHub writes/dispatches are only recorded.
    Prints only PASS/FAIL lines (logs are public)."""
    global GROQ, KEY
    said, posts, tools = [], [], []
    B.say = lambda t: said.append(t)
    B.tg = lambda method, **k: {}
    real_gh = B.gh

    def dry_gh(path, body=None, method=None, raw=False):
        if method in ("POST", "PUT", "DELETE", "PATCH"):
            posts.append(path)
            return {}
        return real_gh(path, body, method, raw)
    B.gh = dry_gh
    real_run = globals()["_run_tool"]

    def spy(name, args):
        tools.append(name)
        return real_run(name, args)
    globals()["_run_tool"] = spy
    results = []

    def check(label, ok):
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + label)

    def ask(text, **extra):
        said.clear(); tools.clear(); posts.clear()
        msg = {"text": text}
        msg.update(extra)
        reply(msg)
        return said[-1] if said else ""

    check("core tools (health)", not health(alert=False))
    for q in ("status batao", "स्टेटस बताओ", "kya haal hai sab ka"):
        out = ask(q)
        check(f"'{q}' -> full status (uploads, plan, work), not just pictures", out.startswith("📊") and "YouTube" in out)
    out = ask("aaj YouTube par kaunsi qist gayi?")
    check("other question -> AI answers", bool(out) and not out.startswith("⚠️"))
    out = ask("Ep6 ki kitni tasveerein baqi hain?")
    check("Ep6 pictures question -> exact Ep6 report (no AI counting)", out.startswith("🎬 Ep6"))
    out = ask("kitni tasveerein baqi hain?")
    check("pictures question -> exact report from GitHub (no AI counting)", out.startswith("🖼"))
    for q in ("Ep5 ka kya haal hai, kitne beats baqi hain?", "एपिसोड 5 मुकम्मल है?", "Ep5 mein kya missing hai",
              "ایپیسوڈ چھ کا کیا حال ہے", "Ep4 kab upload hogi?", "episode 6 tayyar hai?"):
        out = ask(q)
        check(f"episode question -> exact episode report by code: {q[:20]}", out.startswith("🎬 Ep"))
    history.clear()
    history.append({"role": "user", "text": "Hairat Facts ki ek nayi video bana do", "at": ""})
    history.append({"role": "model", "text": "Main facts.yml chala kar Hairat Facts ki nayi video bana doon?", "at": ""})
    _last_question[0] = time.time()
    ask("ok")
    check("'ok' after Jarvis proposal -> runs the workflow (dry)", any("facts.yml/dispatches" in p for p in posts))
    ask("Ep5 ki video mujhe Telegram par bhejo")
    check("'video bhejo' -> ep_send dispatched (dry)", any("ep_send.yml/dispatches" in p for p in posts)
          or said[-1].startswith("ℹ️"))
    history.clear()
    history.append({"role": "model", "text": "Main Ep5 ki video aap ko Telegram par bhej doon?", "at": ""})
    ask("Ok bejo")
    check("'Ok bejo' after video offer -> sends it (dry)", any("ep_send.yml/dispatches" in p for p in posts)
          or said[-1].startswith("ℹ️"))
    history.clear()
    g = globals()
    real_groq = g["_groq_reply"]
    g["_groq_reply"] = lambda *a, **k: "Theek hai Masab, main abhi ye kaam kar raha hoon aur bhej dunga."
    out = ask("Hairat facts ka naya episode script likh kar bana do")
    check("empty promise (no action done) is replaced by honest message", out.startswith("⚠️ Sach"))
    g["_groq_reply"] = real_groq
    out = ask("Ep6 bana do")
    check("'Ep6 bana do' -> build by code (dry) or clear reason", any("ep_build.yml/dispatches" in p for p in posts)
          or out.startswith(("ℹ️", "⏳")))
    real_g, real_gem = g["_groq_reply"], g["_gemini"]
    g["_groq_reply"] = lambda *a, **k: None
    g["_gemini"] = lambda *a, **k: None
    said.clear()
    first = reply({"text": "aaj ka plan kya hai?"}, last_try=False)
    check("AI busy -> no dead end: 'will retry' message + retried later", first is False and said and said[-1].startswith("⏳"))
    g["_groq_reply"], g["_gemini"] = real_g, real_gem
    ask("Ep4 YouTube par kab jayegi? Abhi upload ke baare mein kya khayal hai?")
    check("upload workflow is NOT started without clear yes", not any("yt_long" in p for p in posts))
    history.clear()
    # OpenJarvis-style extras (dry: messages captured, state in temp dir)
    g = globals()
    real_state, mem = g["STATE_PATH"], {}
    g["STATE_PATH"] = os.path.join(tempfile.mkdtemp(), "state.json")
    r = t_remind("Ep7 ki tasveerein bhejni hain", pk_time="5 PM")
    check("remind '5 PM' -> saved with Pakistan time", r["ok"] and "05:00 PM" in r["answer_text"])
    st = _state()
    st["reminders"][0]["at"] = time.time() - 1
    st["brief_day"] = datetime.now(B.PKT).strftime("%Y-%m-%d")   # no real voice brief during the test
    _save_state(st)
    said.clear()
    tick()
    check("due reminder -> sent to Masab", any(x.startswith("⏰ Yaad dihani") for x in said))
    check("monitor: first look remembers old runs, no flood", bool(_state().get("seen_runs")) and
          not any(x.startswith("❌") for x in said))
    brief = morning_brief()
    check("morning brief = full status + last 24h", brief.startswith("🌅") and "YouTube" in brief and "24 ghante" in brief)
    g["STATE_PATH"] = real_state
    # voice out
    urdu = _urdu_script("Assalam o alaikum Masab bhai, aaj do videos ban gayi hain aur sab theek chal raha hai.")
    check("reply -> Urdu script for voice", bool(re.search(r"[\u0600-\u06ff]", urdu)))
    check("numbers spoken as Urdu words (37, 38, 45)", _say_numbers("بیٹ 37، 38 اور ۴۵") == "بیٹ سینتیس، اڑتیس اور پینتالیس")
    with tempfile.TemporaryDirectory() as d:
        mp3 = os.path.join(d, "t.mp3")
        # NO real Charon calls here: the free daily limit is tiny and must stay for Masab (11 Dec: selftests used
        # it up, morning voice fell back to the bad backup). Check the model is reachable (free) and test the
        # piece/length/listening logic with free Microsoft audio standing in for Charon.
        try:
            B.call(f"https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODELS[0]}", None, {"x-goog-api-key": KEY}, timeout=30)
            reach = True
        except Exception as e:  # noqa: BLE001
            print("tts model check", B.err(e))
            reach = False
        check("Charon voice model reachable with Jarvis key (no quota used)", reach)
        g = globals()
        real_pcm, real_out = g["_tts_pcm"], dict(_tts_out)

        def fake_pcm(text, model):
            f = os.path.join(d, "f.mp3")
            subprocess.run(["edge-tts", "--voice", "ur-PK-AsadNeural", "--text", text, "--write-media", f], check=True,
                           capture_output=True, timeout=90)
            return subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "s16le", "-ar", "24000", "-ac", "1", "-"],
                                  capture_output=True, check=True).stdout
        g["_tts_pcm"] = fake_pcm
        _tts_out.clear()
        long_u = _say_numbers(_urdu_script(morning_brief()))
        lm = os.path.join(d, "long.mp3")
        ok = _gemini_voice(long_u, lm)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", lm],
                                   capture_output=True, text=True).stdout or 0) if ok else 0
        print(f"long voice {dur:.0f}s for {len(long_u)} chars")
        check("long voice (morning report) made complete in pieces, passes listening check", ok and dur >= len(long_u) / 25.0)
        if ok and GROQ:
            check("listening check catches a wrong/garbled voice", not _heard_ok(lm, "یہ بالکل مختلف جملہ ہے جو اس آواز میں کہیں نہیں بولا گیا، اس لیے چیک کو اسے پکڑنا چاہیے۔" * 3))
        sent = []
        real_say, real_tg = B.say, B.tg
        B.say = lambda t: sent.append(t)
        B.tg = lambda *a, **k: {}
        g["_gemini_voice"], real_gv = (lambda u, m: False), g["_gemini_voice"]
        _voice_note_day[0] = ""
        _speak("test")
        check("Charon not possible -> text only + one clear note, never the bad backup voice", any("🔇" in x for x in sent))
        g["_gemini_voice"], g["_tts_pcm"] = real_gv, real_pcm
        B.say, B.tg = real_say, real_tg
        _tts_out.clear()
        _tts_out.update(real_out)
        mp3 = lm
        edge = os.path.join(d, "e.mp3")
        r = subprocess.run(["edge-tts", "--voice", "ur-PK-AsadNeural", "--text", urdu, "--write-media", edge],
                           capture_output=True, timeout=90)
        check("voice out backup: Microsoft Urdu MALE voice", r.returncode == 0 and os.path.exists(edge))
        q = mp3 if os.path.exists(mp3) else edge
        if os.path.exists(q):
            # voice in: a spoken question as if Masab sent a voice note
            qv = os.path.join(d, "q.mp3")
            ok = subprocess.run(
                ["edge-tts", "--voice", "ur-PK-AsadNeural", "--text", "ایپیسوڈ چار کی ویڈیو کا کیا حال ہے؟",
                 "--write-media", qv], capture_output=True, timeout=90).returncode == 0
            data = base64.b64encode(open(qv, "rb").read()).decode()
            g = globals()
            real_vp, real_speak = g["_voice_part"], g["_speak"]
            spoken = []
            g["_voice_part"] = lambda m: {"inline_data": {"mime_type": "audio/mp3", "data": data}}
            g["_speak"] = lambda t: spoken.append(t)
            out = ask("", voice={"file_id": "x"})
            check("voice in -> understood and answered", ok and out and not out.startswith("⚠️"))
            check("voice in -> voice reply sent", bool(spoken))
            if GROQ:
                check("voice in backup: Groq Whisper", bool(_groq_text(data, "audio/mp3")))
            g["_voice_part"], g["_speak"] = real_vp, real_speak
    # brains: each one alone
    groq, key = GROQ, KEY
    GROQ = ""
    _slow.clear()
    out = ask("salam, kaise ho?")
    check("Gemini alone works", out and not out.startswith("⚠️"))
    GROQ, KEY = groq, ""
    _slow.clear()
    out = ask("salam, kaise ho?")
    check("Groq alone works", out and not out.startswith("⚠️"))
    GROQ, KEY = groq, key
    # memory
    t_remember("selftest note")
    check("memory save/read", "selftest note" in (_read_local(MEM_PATH) or ""))
    _write_local(MEM_PATH, (_read_local(MEM_PATH) or "").replace(
        [l for l in (_read_local(MEM_PATH) or "").splitlines() if "selftest note" in l][0] + "\n", ""))
    # message routing in bot.py (approval rules, pictures)
    routed = []
    real_reply, real_approve = globals()["reply"], B.approve
    globals()["reply"] = lambda m, last_try=True: routed.append("jarvis") or True
    B.approve = lambda t, ep=None: routed.append(f"approve:{ep}")

    def route(**m):
        routed.clear()
        B.process([{"message": dict({"chat": {"id": int(B.CHAT) if B.CHAT.lstrip('-').isdigit() else B.CHAT}}, **m)}])
        return routed[:] + [p for p in posts if "clips.yml" in p]
    B.main.found = True
    check("plain 'ok' -> Jarvis, not approval", route(text="ok") == ["jarvis"])
    check("plain 'theek hai' -> Jarvis, not approval", route(text="theek hai") == ["jarvis"])
    check("'Ep4 theek hai' -> approval of Ep4", route(text="Ep4 theek hai") == ["approve:4"])
    check("reply 'theek hai' on a video -> approval", route(text="theek hai",
          reply_to_message={"video": {"file_id": "v"}}) == ["approve:None"])
    posts.clear()
    for k in range(3):   # an album arriving in 3 separate batches must go out as ONE dispatch
        route(photo=[{"file_id": f"p{k}", "file_unique_id": f"u{k}", "file_size": 10}])
    B.flush_media(force=True)
    check("album of pictures -> ONE clips.yml dispatch, none lost (dry)",
          sum("clips.yml" in p for p in posts) == 1 and not B.MEDIA_Q)
    globals()["reply"], B.approve = real_reply, real_approve
    posts.clear()
    B.approve("theek hai", "99")
    check("approval of a non-waiting episode is refused", not posts)
    # realistic use: many questions in a row, like Masab chatting
    qs = ["salam Jarvis", "aaj kaunsi video upload hogi?", "Ep3 ka status kya hai", "Hairat facts ki aakhri video kab bani?",
          "kal ka plan batao", "Ep6 ki tasveerein poori hain?", "make.yml ka aakhri run theek tha?", "shukriya",
          "Seerah ki agli qist kaunsi hai?", "ok"]
    good = 0
    for q in qs:
        out = ask(q)
        good += bool(out) and not out.startswith("⚠️")
        time.sleep(8)
    check(f"10 questions in a row answered ({good}/10)", good >= 9)
    globals()["_run_tool"] = real_run
    print(f"SELFTEST {sum(results)}/{len(results)} PASS")


def tg_action():
    try:
        B.tg("sendChatAction", chat_id=B.CHAT, action="typing")
    except Exception:  # noqa: BLE001
        pass
