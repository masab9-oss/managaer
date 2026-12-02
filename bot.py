#!/usr/bin/env python3
"""Manager bot: your Telegram control panel for Islami Waqiat.

GitHub runs this every 5 minutes. It reads new Telegram messages, answers only YOU
(TELEGRAM_CHAT_ID), and controls the Islami Waqiat repository through the GitHub API.

What it understands (English, Roman Urdu, Hindi or Urdu script):
  clip / photo / video file sent to the bot -> saved to the clips library + Gemini review
  video banao / वीडियो बनाओ                  -> make an Islami Waqiat short now
  hairat video banao [12]                   -> make a Hairat Facts short (optional fact number)
  episode 1 banao / seerah episode 1        -> build that Seerah long episode from the library
  status / report                           -> last Islami / Hairat / episode video, last clips run
  help / madad                              -> this list
Anything else is answered by Gemini (if GEMINI_KEY is set).
The old news commands (post karo, trending, band/chalu karo) are gone: the page is
Islamic now and news posting is stopped.

Nothing secret is ever printed: this repository's logs can be public.
"""
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TG = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
GH = os.environ.get("GH_TOKEN", "").strip()
OWNER = os.environ.get("OWNER", "").strip()
GEMINI = os.environ.get("GEMINI_KEY", "").strip()
VIDEO_REPO, VIDEO_WF, CLIPS_WF = "islamiwaqiat", "make.yml", "clips.yml"
FACTS_WF, EP_WF = "facts.yml", "ep_build.yml"
FOUND = False
PKT = timezone(timedelta(hours=5))
CTX = ssl.create_default_context()


# ---------------------------------------------------------------- http helpers
def call(url, data=None, headers=None, method=None, timeout=40):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        body = r.read()
    return json.loads(body) if body else {}


def tg(method, **params):
    data = urllib.parse.urlencode(params).encode()
    return call(f"https://api.telegram.org/bot{TG}/{method}", data)


def say(text):
    try:
        tg("sendMessage", chat_id=CHAT, text=text[:4000], disable_web_page_preview="true")
    except Exception as e:  # noqa: BLE001
        print("send failed:", type(e).__name__)


def gh(path, body=None, method=None, raw=False):
    headers = {"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "manager-bot"}
    if raw:
        headers["Accept"] = "application/vnd.github.raw"
    data = json.dumps(body).encode() if body is not None else None
    url = f"https://api.github.com/repos/{OWNER}/{path}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
        out = r.read()
    if raw:
        return out.decode("utf-8", "replace")
    return json.loads(out) if out else {}


def err(e):
    return f"error {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__


def find_repos():
    """Find the real Islami Waqiat repository and workflow names, so small spelling
    differences (islamiwaqiat / Islami-Waqiat, make.yml / Make.yml) don't break the bot."""
    global VIDEO_REPO, VIDEO_WF, FOUND
    FOUND = True
    try:
        req = urllib.request.Request("https://api.github.com/user/repos?per_page=100", headers={
            "Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json", "User-Agent": "manager-bot"})
        with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
            names = [x["name"] for x in json.loads(r.read())]
    except Exception:  # noqa: BLE001
        return
    for n in names:
        key = re.sub(r"[^a-z0-9]", "", n.lower())
        if "islami" in key or "waqiat" in key or "waqyat" in key:
            VIDEO_REPO = n
            break
    try:
        wfs = gh(f"{VIDEO_REPO}/actions/workflows").get("workflows", [])
        match = [w for w in wfs if "make" in w.get("path", "").lower()]
        if match:
            VIDEO_WF = match[0]["path"].split("/")[-1]
    except Exception:  # noqa: BLE001
        pass


def pk_time(iso):
    """GitHub/ISO time -> '24 Nov, 07:15 PM' in Pakistan time."""
    if not iso:
        return "?"
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if d.tzinfo is None:          # state.json times are written on GitHub's UTC clock
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(PKT).strftime("%d %b, %I:%M %p")


# ---------------------------------------------------------------- actions
def make_video():
    gh(f"{VIDEO_REPO}/actions/workflows/{VIDEO_WF}/dispatches", {"ref": "main"}, "POST")
    say("🎬 Video banna shuru ho gai. 3-6 minute mein video yahin aa jaye gi.")


def make_facts(n=""):
    gh(f"{VIDEO_REPO}/actions/workflows/{FACTS_WF}/dispatches", {"ref": "main", "inputs": {"n": n}}, "POST")
    say(f"🤯 Hairat Facts video{' #' + n if n else ''} banna shuru. 3-6 minute mein yahin aa jaye gi.")


def make_episode(n):
    ep = f"{int(n):02d}"
    try:
        gh(f"{VIDEO_REPO}/contents/long/ep{ep}.json")
    except urllib.error.HTTPError:
        say(f"⚠️ Episode {ep} ki file (long/ep{ep}.json) abhi nahi bani. Pehle Claude se bana lein.")
        return
    gh(f"{VIDEO_REPO}/actions/workflows/{EP_WF}/dispatches",
       {"ref": "main", "inputs": {"episode": f"long/ep{ep}.json"}}, "POST")
    say(f"🎞 Seerah episode {ep} library ke clips se ban raha hai. Lambi video hai, 15-30 minute lag sakte hain; yahin aa jaye gi.")


def last_runs(wf, label):
    runs = gh(f"{VIDEO_REPO}/actions/workflows/{wf}/runs?per_page=10").get("workflow_runs", [])
    ok = [r for r in runs if r.get("conclusion") == "success"]
    out = [f"{label}: " + (pk_time(ok[0]["created_at"]) if ok else "abhi koi nahi")]
    if runs and runs[0].get("conclusion") == "failure":
        out.append(f"⚠️ Sab se aakhri {label.lower()} run fail hua tha.")
    return out


def status():
    lines = ["📊 Report – Islami Waqiat"]
    for wf, label in ((VIDEO_WF, "Aakhri Islami video"), (FACTS_WF, "Aakhri Hairat video"),
                      (EP_WF, "Aakhri Seerah episode"), (CLIPS_WF, "Aakhri clips save")):
        try:
            lines += last_runs(wf, label)
        except Exception as e:  # noqa: BLE001
            lines.append(f"{label}: nahi dekh saka ({err(e)})")
    lines.append("\n📰 News posting band hai (page ab Islamic hai).")
    say("\n".join(lines))


HELP = ("🤖 Main ye kaam kar sakta hoon:\n"
        "• Clip ya tasveer bhejein – khud library mein save + Gemini report\n"
        "• save karo – check karo ke koi tasveer save hone se reh to nahi gayi\n"
        "• video banao – Islami Waqiat ki nai short\n"
        "• hairat video banao – Hairat Facts ki nai short (number bhi de sakte hain: hairat video 12)\n"
        "• episode 1 banao – Seerah ki lambi episode library ke clips se\n"
        "• status – aakhri videos aur aakhri clips ka haal\n"
        "• help – ye list\n"
        "Koi aur sawal likhein to Gemini jawab dega.\n"
        "Hindi, Urdu ya Roman Urdu, kisi mein bhi likh sakte hain.")

NEWS_GONE = ("📰 News wale commands (post karo, trending, band/chalu karo) ab band hain, "
             "kyun ke page ab Islamic hai. Page par posting ka naya kaam Claude se pooch kar shuru hoga.\n\n" + HELP)


def ask_gemini(text):
    if not GEMINI:
        return None
    prompt = ("You are 'Manager', the Telegram assistant of a Pakistani user who runs the YouTube channel "
              "'Islami Waqiat' (Urdu Islamic story Shorts) and a Facebook page that is becoming Islamic too "
              "(news posting is stopped). Reply briefly (max 5 lines) in simple Roman Urdu. "
              "You cannot change code or settings yourself; for actions tell him these commands: "
              "'video banao', 'hairat video banao', 'episode 1 banao', 'status', 'help', or send a clip/photo to save it in the library with a Gemini review. "
              "For bigger changes tell him to ask Claude in the Claude app.\n\nUser: " + text)
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"maxOutputTokens": 2048, "temperature": 0.5}}).encode()
    for model in ("gemini-3.8-flash", "gemini-flash-latest", "gemini-flash-lite-latest"):
        try:
            r = call(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                     body, {"Content-Type": "application/json", "x-goog-api-key": GEMINI}, timeout=40)
            parts = r["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if text:
                return text
        except Exception:  # noqa: BLE001
            continue
    return None


# ---------------------------------------------------------------- understanding messages
POST_W = {"post", "posts", "پوسٹ", "पोस्ट"}


def has(t, *words):
    return any(w in t for w in words)


def handle(text):
    t = text.lower().strip()
    words = re.findall(r"[\w؀-ۿऀ-ॿ]+", t)
    if not t or has(t, "/start", "help", "madad", "مدد", "मदद"):
        say(HELP)
    elif has(t, "episode", "seerah", "sirat", "qist", "एपिसोड", "سیرت", "قسط") and re.search(r"\d+", t):
        make_episode(re.search(r"\d+", t).group())
    elif has(t, "hairat", "hairaat", "fact", "हैरत", "حیرت"):
        n = re.search(r"\d+", t)
        make_facts(n.group() if n else "")
    elif has(t, "video", "ویڈیو", "वीडियो", "विडियो"):
        make_video()
    elif has(t, "status", "report", "aakhri", "akhri", "last", "स्टेटस", "रिपोर्ट", "आखिरी", "آخری", "رپورٹ"):
        status()
    elif any(w in POST_W for w in words) or has(t, "trend", "ट्रेंड", "ٹرینڈ") or t in {
            "band karo", "chalu karo", "बंद करो", "चालू करो", "بند کرو", "چالو کرو"}:
        say(NEWS_GONE)
    else:
        say(ask_gemini(text) or ("Main ye samajh nahi saka. 🙂\n\n" + HELP))


# ---------------------------------------------------------------- main
def main():
    if not TG:
        print("TELEGRAM_TOKEN secret missing")
        return 1
    updates = tg("getUpdates", timeout=0, allowed_updates='["message"]').get("result", [])
    if not updates:
        print("no new messages")
        return 0
    tg("getUpdates", offset=updates[-1]["update_id"] + 1, timeout=0)  # mark as read first: no double actions
    media = []
    save_asked = False
    for u in updates:
        msg = u.get("message") or {}
        chat = str((msg.get("chat") or {}).get("id", ""))
        text = msg.get("text") or ""
        if not CHAT:
            # first-time setup: tell the sender their chat id (it goes into the TELEGRAM_CHAT_ID secret)
            if msg.get("chat", {}).get("type") == "private":
                tg("sendMessage", chat_id=chat, text=f"Setup: aap ka chat ID ye hai:\n{chat}\n\n"
                   "Isay GitHub mein TELEGRAM_CHAT_ID naam ke secret mein daal dein (teeno repositories mein).")
            continue
        if chat != CHAT:
            continue  # only the owner can control the bot
        if not GH or not OWNER:
            say("GH_TOKEN secret missing hai, is liye main GitHub nahi chala sakta.")
            continue
        try:
            if not FOUND:
                find_repos()
            f = msg.get("video") or msg.get("animation") or msg.get("document") or (msg.get("photo") or [None])[-1]
            if f:
                mime = str(f.get("mime_type", "video/mp4" if not msg.get("photo") else "image/jpeg"))
                if mime.startswith(("video", "image")):
                    media.append({"id": f["file_id"], "u": f["file_unique_id"], "size": f.get("file_size", 0),
                                  "ext": "jpg" if mime.startswith("image") else "mp4", "cap": msg.get("caption") or ""})
                continue
            if has(text.lower(), "save", "library", "سیو", "सेव", "लाइब्रेरी"):
                save_asked = True
                continue
            handle(text)
        except urllib.error.HTTPError as e:
            say(f"⚠️ GitHub ne mana kar diya (error {e.code}). Shayad GH_TOKEN ki ijazat kam hai.")
        except Exception as e:  # noqa: BLE001
            say(f"⚠️ Kuch garbar hui: {type(e).__name__}")
    if media:
        try:
            gh(f"{VIDEO_REPO}/actions/workflows/{CLIPS_WF}/dispatches",
               {"ref": "main", "inputs": {"files": json.dumps(media)}}, "POST")
            say(f"🎞 {len(media)} clip/tasveer mil gayi. Library mein save kar ke check kar raha hoon, 3-5 minute mein report yahin aaye gi.")
        except Exception as e:  # noqa: BLE001
            say(f"⚠️ Clips save nahi ho sakin ({err(e)}).")
    elif save_asked:
        say("📥 Is dafa koi nayi tasveer/clip nahi mili. Pehle tasveer bhejein, main khud library mein save kar dunga "
            "(alag se 'save karo' likhna zaroori nahi).")
    print(f"handled {len(updates)} message(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
