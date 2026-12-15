#!/usr/bin/env python3
"""Manager bot: your Telegram control panel for News Pulse PK and Islami Waqiat.

GitHub runs this every 5 minutes. It reads new Telegram messages, answers only YOU
(TELEGRAM_CHAT_ID), and controls the other two repositories through the GitHub API.

Messages it understands (English, Roman Urdu, Hindi or Urdu script):
  post karo / पोस्ट करो / پوسٹ کرو          -> post one news item now (any time of day)
  Imran Khan par post karo                  -> post the newest news about that topic
  trending / ट्रेंडिंग                        -> Pakistan's Google trends + post news on them
  video banao / वीडियो बनाओ                  -> make an Islami Waqiat video now
  status / report / kitni posts             -> today's posts, last post, last video
  band karo / बंद करो                        -> stop automatic posting
  chalu karo / चालू करो                      -> start automatic posting again
  help / madad                              -> this list
Anything else is answered by Gemini (if GEMINI_KEY is set).
With the JARVIS_GEMINI_KEY secret, every message (text or voice note) goes to Jarvis (jarvis.py),
which does the work itself with tools. 'theek hai' approvals and pictures/clips work as before.

Nothing secret is ever printed: this repository's logs can be public.
"""
import base64
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TG = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
GH = os.environ.get("GH_TOKEN", "").strip()
OWNER = os.environ.get("OWNER", "").strip()
GEMINI = os.environ.get("GEMINI_KEY", "").strip()
NEWS_REPO, NEWS_WF = "newspulse", "post.yml"
VIDEO_REPO, VIDEO_WF = "islamiwaqiat", "make.yml"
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
    """Find the real repository and workflow names, so small spelling differences
    (islamiwaqiat / Islami-Waqiat, post.yml / Post.yml) don't break the bot."""
    global NEWS_REPO, VIDEO_REPO, NEWS_WF, VIDEO_WF
    try:
        req = urllib.request.Request("https://api.github.com/user/repos?per_page=100", headers={
            "Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json", "User-Agent": "manager-bot"})
        with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
            names = [x["name"] for x in json.loads(r.read())]
    except Exception:  # noqa: BLE001
        return
    norm = {re.sub(r"[^a-z0-9]", "", n.lower()): n for n in names}
    for key, n in norm.items():
        if "newspulse" in key:
            NEWS_REPO = n
        elif "islami" in key or "waqiat" in key or "waqyat" in key:
            VIDEO_REPO = n
    for repo, want, var in ((NEWS_REPO, "post", "NEWS_WF"), (VIDEO_REPO, "make", "VIDEO_WF")):
        try:
            wfs = gh(f"{repo}/actions/workflows").get("workflows", [])
            match = [w for w in wfs if want in w.get("path", "").lower()] or wfs
            if match:
                globals()[var] = match[0]["path"].split("/")[-1]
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
def post_now(topic=""):
    gh(f"{NEWS_REPO}/actions/workflows/{NEWS_WF}/dispatches", {
        "ref": "main", "inputs": {"dry_run": "false", "force": "true", "topic": topic}}, "POST")
    if topic:
        say(f"👍 Theek hai, '{topic}' ki taaza khabar dhoond kar post kar raha hoon. "
            "2-5 minute mein tasveer ke saath confirmation aa jaye gi.")
    else:
        say("👍 Theek hai, abhi ek post kar raha hoon. 2-5 minute mein tasveer ke saath confirmation aa jaye gi.")


def make_video():
    gh(f"{VIDEO_REPO}/actions/workflows/{VIDEO_WF}/dispatches", {"ref": "main"}, "POST")
    say("🎬 Video banna shuru ho gai. 3-6 minute mein video yahin aa jaye gi.")


def trending():
    xml = urllib.request.urlopen(urllib.request.Request(
        "https://trends.google.com/trending/rss?geo=PK", headers={"User-Agent": "Mozilla/5.0"}),
        timeout=30, context=CTX).read()
    terms = [i.findtext("title", "").strip() for i in ET.fromstring(xml).iter("item")]
    terms = [t for t in terms if t][:10]
    if not terms:
        say("Google Trends se abhi list nahi mili. Thori der baad try karein.")
        return
    say("📈 Pakistan mein abhi trending:\n" + "\n".join(f"{n}. {t}" for n, t in enumerate(terms, 1))
        + "\n\nIn mein se jis par taaza khabar mili, us ki post kar raha hoon.")
    gh(f"{NEWS_REPO}/actions/workflows/{NEWS_WF}/dispatches", {
        "ref": "main", "inputs": {"dry_run": "false", "force": "true", "topic": "|".join(terms[:8])}}, "POST")


def status():
    lines = ["📊 Report"]
    try:
        st = json.loads(gh(f"{NEWS_REPO}/contents/state.json", raw=True))
        today = datetime.now(PKT).date().isoformat()
        n = st.get("posted_today", 0) if st.get("last_posted") == today else 0
        lines.append(f"\n📰 News Pulse PK\nAaj ki posts: {n}\nAakhri post: {pk_time(st.get('last_time'))}")
        titles = st.get("recent_titles") or []
        if titles:
            lines.append(f"Aakhri khabar: {titles[-1][:120]}")
    except Exception as e:  # noqa: BLE001
        lines.append(f"\n📰 News Pulse: state nahi parh saka ({err(e)})")
    try:
        wf = gh(f"{NEWS_REPO}/actions/workflows/{NEWS_WF}")
        lines.append("Auto-posting: " + ("✅ chalu" if wf.get("state") == "active" else "⏸ band"))
        runs = gh(f"{NEWS_REPO}/actions/workflows/{NEWS_WF}/runs?per_page=1").get("workflow_runs", [])
        if runs:
            r = runs[0]
            res = {"success": "✅", "failure": "❌", "cancelled": "⚪"}.get(r.get("conclusion"), "⏳")
            lines.append(f"Aakhri run: {res} {pk_time(r.get('created_at'))}")
    except Exception as e:  # noqa: BLE001
        lines.append(f"(GitHub runs nahi dekh saka: {err(e)})")
    try:
        runs = gh(f"{VIDEO_REPO}/actions/workflows/{VIDEO_WF}/runs?per_page=10").get("workflow_runs", [])
        ok = [r for r in runs if r.get("conclusion") == "success"]
        lines.append("\n🎬 Islami Waqiat\nAakhri video: " + (pk_time(ok[0]["created_at"]) if ok else "abhi koi nahi"))
        if runs and runs[0].get("conclusion") == "failure":
            lines.append("⚠️ Sab se aakhri video run fail hua tha.")
    except Exception as e:  # noqa: BLE001
        lines.append(f"\n🎬 Islami Waqiat ({VIDEO_REPO}/{VIDEO_WF}) nahi dekh saka: {err(e)}")
    say("\n".join(lines))


def set_auto(on):
    gh(f"{NEWS_REPO}/actions/workflows/{NEWS_WF}/{'enable' if on else 'disable'}", {}, "PUT")
    say("✅ Auto-posting dobara chalu ho gai." if on else
        "⏸ Auto-posting band kar di. Dobara chalu karne ke liye likhein: chalu karo")


HELP = ("🤖 Main ye kaam kar sakta hoon:\n"
        "• post karo – abhi ek khabar post\n"
        "• Imran Khan par post karo – us topic ki khabar\n"
        "• trending – Pakistan ke trends + un par post\n"
        "• video banao – Islami Waqiat ki nai video\n"
        "• status – aaj kitni posts, aakhri post, aakhri video\n"
        "• band karo / chalu karo – auto-posting rokna / chalana\n"
        "Hindi, Urdu ya Roman Urdu, kisi mein bhi likh sakte hain.")


def ask_gemini(text):
    if not GEMINI:
        return None
    prompt = ("You are 'Manager', the Telegram assistant of a Pakistani user who runs a Facebook news page "
              "'News Pulse PK' (auto-posts news every hour, 8am-11pm PKT) and a YouTube channel "
              "'Islami Waqiat' (Urdu Islamic story videos). Reply briefly (max 5 lines) in simple Roman Urdu. "
              "You cannot change code or settings yourself; for actions tell him these commands: "
              "'post karo', '<topic> par post karo', 'trending', 'video banao', 'status', 'band karo', 'chalu karo'. "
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
FILLER = {"pm", "cm", "par", "pe", "pr", "per", "post", "karo", "kro", "kar", "kardo", "kr", "do", "on", "about", "ki", "ke", "ka",
          "khabar", "khabrain", "news", "wali", "wala", "aaj", "bhi", "abhi", "ek", "please", "plz", "now", "a", "the",
          "پر", "پوسٹ", "کرو", "کریں", "کی", "خبر", "والی", "آج", "بھی", "ابھی", "ایک", "دو",
          "पर", "पे", "पोस्ट", "करो", "करें", "की", "के", "खबर", "ख़बर", "वाली", "आज", "भी", "अभी", "एक", "दो"}


def has(t, *words):
    return any(w in t for w in words)


APPROVE_W = {"theek", "thik", "theak", "approve", "approved", "ok", "okay", "ٹھیک", "منظور", "ठीक", "मंजूर", "ओके"}


APPROVE_FILL = {"hai", "he", "ha", "h", "ji", "jee", "bilkul", "sahi", "hy", "hain", "bhai", "video", "ye", "yeh",
                "है", "जी", "बिल्कुल", "सही", "ہے", "جی", "بالکل", "صحیح"}


def next_slot():
    """Same rule as yt_long.yml: today if before 15:05 UTC, but always the day after the last scheduled episode."""
    now = datetime.now(timezone.utc)
    d = now.date() + (timedelta(days=1) if now.hour * 60 + now.minute > 15 * 60 + 5 else timedelta())
    try:
        ds = json.loads(gh("Islami-Waqiat/contents/long/youtube.json", raw=True)).get("dates", {}).values()
        if ds:
            d = max(d, max(datetime.fromisoformat(x).date() for x in ds) + timedelta(days=1))
    except Exception:  # noqa: BLE001
        pass
    day = f"{d.day} {d.strftime('%b')}"
    if d == now.date():
        return f"Aaj ({day})"
    if d == now.date() + timedelta(days=1):
        return f"Kal ({day})"
    return day


def approve(text, ep=None):
    """Masab approves a Seerah episode by replying 'theek hai' etc.
    The newest waiting draft (release 'seerah', epNN_draft.mp4) is approved with ep_approve.yml;
    yt_long.yml then uploads it at 8:30 PM PKT (Urdu language set by the upload script)."""
    try:
        assets = gh("Islami-Waqiat/releases/tags/seerah").get("assets", [])
    except Exception as e:  # noqa: BLE001
        say(f"⚠️ Qist ki list nahi mil saki ({err(e)}). Thori der baad dobara 'theek hai' bhejein.")
        return
    drafts = sorted(re.findall(r"ep(\d\d)_draft\.mp4", " ".join(a["name"] for a in assets)))
    if not drafts:
        say("ℹ️ Abhi koi nayi qist approval ke liye intezar mein nahi hai, is liye kuch approve nahi kiya.")
        return
    if ep:
        ep = str(ep).zfill(2)[-2:]
        if ep not in drafts:
            say(f"ℹ️ Ep{ep} approval ke liye intezar mein nahi hai. Intezar mein: "
                + (", ".join("Ep" + d for d in drafts) or "koi nahi") + ".")
            return
        drafts = [ep]
    if len(drafts) > 1:
        say("Kai qistein intezar mein hain: " + ", ".join("Ep" + d for d in drafts)
            + ". Likhein masalan: 'Ep" + drafts[0] + " theek hai'.")
        return
    ep = drafts[0]
    try:
        gh("Islami-Waqiat/actions/workflows/ep_approve.yml/dispatches", {"ref": "main", "inputs": {"ep": ep}}, "POST")
        say(f"✅ Ep{ep} approve ho gayi. {next_slot()} raat 8:30 PM (Pakistan) YouTube par public hogi "
            "(pehle private upload + schedule), Urdu video + audio language ke saath.")
    except Exception as e:  # noqa: BLE001
        say(f"⚠️ Approval nahi chal saki ({err(e)}). Dobara 'theek hai' bhejein.")


def handle(text):
    t = text.lower().strip()
    words = re.findall(r"[\w؀-ۿऀ-ॿ]+", t)
    if not t or has(t, "/start", "help", "madad", "مدد", "मदद"):
        say(HELP)
    elif has(t, "trend", "ट्रेंड", "ٹرینڈ"):
        trending()
    elif has(t, "video", "ویڈیو", "वीडियो", "विडियो"):
        make_video()
    elif has(t, "status", "report", "kitni", "aakhri", "akhri", "last", "स्टेटस", "रिपोर्ट", "कितनी", "आखिरी",
             "آخری", "کتنی", "رپورٹ"):
        status()
    elif has(t, "chalu", "shuru", "resume", "चालू", "शुरू", "چالو", "شروع"):
        set_auto(True)
    elif has(t, "band", "stop", "roko", "बंद", "रोको", "بند", "روکو"):
        set_auto(False)
    elif any(w in POST_W for w in words):
        topic_words = [w for w in re.findall(r"\S+", text.strip()) if w.lower().strip("?.!,") not in FILLER]
        post_now(" ".join(topic_words).strip(" ?.!,"))
    else:
        say(ask_gemini(text) or ("Main ye samajh nahi saka. 🙂\n\n" + HELP))


# ---------------------------------------------------------------- main
def process(updates):
    import jarvis
    media = []
    for u in updates:
        cb = u.get("callback_query") or {}
        if cb:
            if str(((cb.get("message") or {}).get("chat") or {}).get("id", "")) == CHAT and str(cb.get("data", "")).startswith("pics:"):
                set_channel(cb["data"][5:])
            try:
                tg("answerCallbackQuery", callback_query_id=cb.get("id", ""))
            except Exception:  # noqa: BLE001
                pass
            continue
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
            if NEWS_WF == "post.yml" and VIDEO_WF == "make.yml" and not getattr(main, "found", False):
                find_repos()
                main.found = True
            f = msg.get("video") or msg.get("animation") or msg.get("document") or (msg.get("photo") or [None])[-1]
            if f:
                mime = str(f.get("mime_type", "video/mp4" if not msg.get("photo") else "image/jpeg"))
                if mime.startswith(("video", "image")):
                    media.append({"id": f["file_id"], "u": f["file_unique_id"], "size": f.get("file_size", 0),
                                  "ext": "jpg" if mime.startswith("image") else "mp4", "cap": msg.get("caption") or ""})
                continue
            t = text.lower().strip()
            if (MEDIA_Q or media) and not MEDIA_CH[0] and len(t.split()) <= 12:   # "kis channel ke liye?" (asked or said)
                ch = channel_word(t)
                if ch:
                    set_channel(ch)
                    continue
            words = re.findall(r"[\w\u0600-\u06ff\u0900-\u097f]+", t)
            # Approval ONLY when it clearly points at an episode: a reply to the draft video message,
            # or the episode named ("Ep4 theek hai"). A plain "ok" in chat is never an approval.
            ok_word = any(w in APPROVE_W for w in words)
            rep = msg.get("reply_to_message") or {}
            rep_video = bool(rep.get("video") or rep.get("document") or rep.get("animation"))
            named = re.search(r"(?:ep|episode|qist|qisat|kist|ایپی|قسط|एपिसोड|क़िस्त|किस्त)\s*0?(\d{1,2})", t)
            if ok_word and (rep_video or named) and len(words) <= 8:
                approve(text, named.group(1) if named else None)
            elif jarvis.enabled():
                if text or msg.get("voice") or msg.get("audio"):
                    if not jarvis.reply(msg, last_try=False):
                        msg["_told_wait"] = True
                        RETRY.append([time.time() + 60, 1, msg])
            elif text:
                handle(text)
        except urllib.error.HTTPError as e:
            say(f"⚠️ GitHub ne mana kar diya (error {e.code}). Shayad GH_TOKEN ki ijazat kam hai.")
        except Exception as e:  # noqa: BLE001
            say(f"⚠️ Kuch garbar hui: {type(e).__name__}")
    if media:
        MEDIA_Q.extend(media)
        MEDIA_T[0] = time.time()


# Pictures wait here and go to clips.yml in ONE batch. GitHub keeps only one waiting run per
# concurrency group and CANCELS the others, so sending an album as several quick dispatches lost
# pictures (6 Dec). Now: wait until no new picture for 20 s and no clips run is waiting, then send all.
MEDIA_Q, MEDIA_T = [], [0.0]
# 15 Dec (Masab): before saving/checking pictures the bot ASKS which channel they are for (Seerah or Hairat Facts),
# once per batch, with buttons; then the check uses that channel's rules. A caption that already says it is enough.
MEDIA_CH, ASKED = [""], [0.0]


def channel_word(t):
    t = t.lower()
    if re.search(r"hairat|hayrat|حیرت|हैरत", t):
        return "hairat"
    if re.search(r"seerah|sirah|sirat|seerat|سیرت|سیرہ|सीरत|सीरा|\bep\s*\d", t):
        return "seerah"
    return ""


def set_channel(ch):
    MEDIA_CH[0] = ch
    say("✅ Theek hai: ye tasveerein " + ("Seerah (Islami Waqiat)" if ch == "seerah" else "Hairat Facts") +
        " ke liye hain. Usi ke rules se check hongi.")


def need_channel():
    """True while we still wait for Masab's answer (the batch is held, nothing saved yet)."""
    if MEDIA_CH[0]:
        return False
    for m in MEDIA_Q:
        ch = channel_word(m.get("cap", ""))
        if ch:
            MEDIA_CH[0] = ch
            return False
    if not ASKED[0]:
        ASKED[0] = time.time()
        try:
            tg("sendMessage", chat_id=CHAT, text=f"🖼 {len(MEDIA_Q)} tasveerein mili hain. Ye kis channel ke liye hain?",
               reply_markup=json.dumps({"inline_keyboard": [[{"text": "Seerah (Islami Waqiat)", "callback_data": "pics:seerah"},
                                                             {"text": "Hairat Facts", "callback_data": "pics:hairat"}]]}))
        except Exception as e:  # noqa: BLE001
            print("ask failed:", err(e))
    return True
RETRY = []   # [when, tries, msg]: questions the AI couldn't answer yet (per-minute limits) - answered later, never dropped


def run_retries():
    import jarvis
    for item in list(RETRY):
        when, tries, msg = item
        if time.time() < when:
            continue
        RETRY.remove(item)
        try:
            if not jarvis.reply(msg, last_try=tries >= 3):
                RETRY.append([time.time() + 60 * (tries + 1), tries + 1, msg])
        except Exception as e:  # noqa: BLE001
            print("retry failed:", type(e).__name__)


def flush_media(force=False):
    if not MEDIA_Q:
        return
    if not force and time.time() - MEDIA_T[0] < 20:
        return
    if need_channel() and not force:
        return
    ch = MEDIA_CH[0] or "hairat"      # listener stopping without an answer: Masab's own pictures are Hairat by default
    for m in MEDIA_Q:
        if not channel_word(m.get("cap", "")):
            m["cap"] = (f"[{ch}] " + m.get("cap", "")).strip()
    try:
        for st in ("queued", "pending", "waiting", "requested"):
            if gh(f"{VIDEO_REPO}/actions/workflows/clips.yml/runs?status={st}&per_page=1").get("total_count"):
                print("clips run waiting, holding", len(MEDIA_Q))
                return
    except Exception as e:  # noqa: BLE001
        print("clips status check failed:", err(e))
    batch = MEDIA_Q[:250]
    try:
        gh(f"{VIDEO_REPO}/actions/workflows/clips.yml/dispatches",
           {"ref": "main", "inputs": {"files": json.dumps(batch)}}, "POST")
        del MEDIA_Q[:len(batch)]
        if not MEDIA_Q:
            MEDIA_CH[0], ASKED[0] = "", 0.0
        pics = sum(1 for m in batch if m["ext"] == "jpg")
        what = f"{pics} tasveerein" + (f" aur {len(batch) - pics} video clips" if len(batch) > pics else "")
        say(f"🖼 {what} ({'Seerah' if ch == 'seerah' else 'Hairat Facts'}) mil gayin. Save ho rahi hain, 3-5 minute mein report yahin aayegi. Dobara bhejne ki zaroorat nahi.")
    except Exception as e:  # noqa: BLE001
        print("clips dispatch failed:", err(e))   # stays in the queue, tried again next round


def main():
    """Without arguments: read new messages once. With --listen N: keep listening for N minutes,
    so replies come within seconds (GitHub starts the next listener when this one ends)."""
    if not TG:
        print("TELEGRAM_TOKEN secret missing")
        return 1
    if "--selftest" in sys.argv:
        import jarvis
        jarvis.selftest()
        return 0
    minutes = int(sys.argv[sys.argv.index("--listen") + 1]) if "--listen" in sys.argv else 0
    end = time.time() + minutes * 60
    import jarvis
    if jarvis.enabled() and GH and OWNER:
        jarvis.load_history()
        if minutes:
            try:
                jarvis.health()
            except Exception as e:  # noqa: BLE001
                print("health check crashed:", type(e).__name__)
    offset, handled = None, 0
    while True:
        wait = max(0, min(10 if (MEDIA_Q or RETRY) else 50, int(end - time.time()))) if minutes else 0
        params = {"timeout": wait, "allowed_updates": '["message","callback_query"]'}
        if offset:
            params["offset"] = offset
        try:
            updates = call(f"https://api.telegram.org/bot{TG}/getUpdates",
                           urllib.parse.urlencode(params).encode(), timeout=wait + 20).get("result", [])
        except Exception as e:  # noqa: BLE001
            print("getUpdates failed:", err(e))
            updates = []
            time.sleep(5)
        if updates:
            offset = updates[-1]["update_id"] + 1
            tg("getUpdates", offset=offset, timeout=0)  # mark as read first: no double actions
            process(updates)
            if not minutes:
                flush_media(force=True)
            handled += len(updates)
            if jarvis.enabled():
                jarvis.save_history()
        flush_media(force=time.time() >= end)
        run_retries()
        if minutes and jarvis.enabled():
            jarvis.tick()
        if time.time() >= end:
            stop = time.time() + 240
            while RETRY and time.time() < stop:   # don't leave unanswered questions behind
                time.sleep(10)
                run_retries()
            if MEDIA_Q:          # never leave pictures behind when this listener stops
                for _ in range(45):
                    flush_media(force=True)
                    if not MEDIA_Q:
                        break
                    time.sleep(10)
            break
    print(f"handled {handled} message(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
