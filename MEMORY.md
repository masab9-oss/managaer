# Masab automation: memory (read this first, instead of old chats)
Owner: Masab, Lisbon, mobile only. Reply in Roman Urdu (never Devanagari), short. Save usage: no polling loops, no reading long logs/video frames unless asked.

## Hard rules
- Never ask for, read, print or type secrets/passwords/codes. User adds secrets in GitHub UI himself. Listing secret names is OK.
- Ask before: publishing/posting, deleting, spending money, starting any new automatic posting. (Mistake on 2 Dec: Islamic reels started without asking; user wanted to wait.)
- Islamic content: Prophet (saw) only as soft white light; people never show faces; never AI-recite Quran (Arabic on screen + Urdu translation voice); no other people's recitations/bayanat (copyright: Dosari recitation got blocked on YouTube, 1 Dec).
- halal-trader stays PAPER=True, never real trades.
- Composio account: GitHub owner masab9-oss; repos: Islami-Waqiat, newspulse, managaer (Telegram Manager bot), halal-trader.
- YouTube Data API quota is small: avoid search calls (100 units each).

## Systems
- Islami Waqiat YouTube shorts: Islami-Waqiat/make.py, make.yml 2/day, viral hook line (hook.py). Hairat Facts: hairatfacts/, facts.yml.
- Upload to YouTube: scheduled task "Dopahar upload" 08:43 Lisbon. Daily check task 15:41.
- Telegram Manager bot (managaer/bot.py, every 5 min): owner-only; clips/photos sent to it -> Islami-Waqiat clips.yml saves to library/clips + Gemini review on Telegram.
- Seerah long videos: separate chat. Flow (Google, paid) clips made by user, Saad bin Abi Waqqas graphic-novel style. long.yml schedule DISABLED.

## Facebook page (id 1502976892898738, was "News Pulse PK") - status 2 Dec
- News posting STOPPED: newspulse post.yml + reelpost.yml disabled.
- cleanup.yml (mode count/delete) deleted the 106 old posts/reels (run 2 Dec).
- New: newspulse/islami/ = copy of Islami story maker + fb_reel.py; workflow islamreel.yml is DISABLED and replaced (see below).
- First test reel 1479518214305256 set to privacy SELF (hidden) via hide.yml.
- User must rename page himself in Facebook app (API can't). Suggested name "Islami Waqiat".
- newspulse secrets: GEMINI_KEY, GROQ_KEY, PAGE_ID, PAGE_TOKEN, TELEGRAM_*. (No PIXABAY_KEY there: reels use plain backgrounds unless user adds it.)

## YouTube Shorts (Islami Waqiat + Hairat Facts) - details
- Islami: Islami-Waqiat/make.py, 32+ STORIES (Quran/Sahih Bukhari with source), Charon voice (gemini_tts, edge-tts ur-PK-AsadNeural fallback), CTA like/share/subscribe at end, viral hook first line (hook.py + viral_titles.json; never adds new facts). make.yml crons 06:17 + 13:47 UTC. Video goes to Telegram; artifact "video" (3 days).
- Hairat: hairatfacts/make.py + facts.json, Fenrir voice, shape() up to 9 sentences + SUBSCRIBE line, hook too. facts.yml (input n).
- Uploads to YouTube are done by Claude scheduled tasks (Composio YOUTUBE_MULTIPART_UPLOAD_VIDEO): "Dopahar upload" trig_013UBWK881VDb4KDvj5vwukZ 08:43 Lisbon (max 1 Islami + 1 Hairat from last 12h, skips ids in uploaded.json). "Roz ka check" trig_017XXgWSJXoiY9ytAoxaAUg3 15:41 Lisbon (its prompt still says Islami runs once a day; really twice).
- Goal: YPP before Feb 2027 (1000 subs + 4000 h, or 10M Shorts views/90d).
- Ideas pending: weekly refresh of viral_titles.json (costs YouTube quota, keep small).

## Telegram Manager bot (repo managaer)
- bot.py runs every 5 min (bot.yml), obeys only TELEGRAM_CHAT_ID. Media sent to bot -> dispatches Islami-Waqiat clips.yml (save to library + Gemini review).
- Commands (since 2 Dec, PR #1): video banao (make.yml), hairat video banao [n] (facts.yml), episode N banao / seerah episode N (ep_build.yml with long/epNN.json, checks file exists), save karo (media auto-saves anyway; text only confirms/warns if no new media), status (last Islami/Hairat/episode video + last clips save), help; anything else -> Gemini reply. All results only go to Telegram (no posting).
- User chose to keep the 5-min cron (2 Dec). PROBLEM: GitHub schedule often skips (no scheduled run 16:56-18:44 UTC on 2 Dec), so pics wait; Claude ran bot.yml by hand (workflow_dispatch) twice. Fix idea: free external pinger (cron-job.org) calling workflow_dispatch every 5 min, needs user's own token. Instant reply options discussed: Actions 24/7 loop (against GitHub terms, rejected), free Cloudflare webhook (maybe later).
- Old news commands (post karo, <topic> par post karo, trending, band/chalu karo) REMOVED; bot now answers them with "news band hai" message. Any new posting/pause command (e.g. FB reel post, pause make.yml) only after asking user.

## halal-trader (repo halal-trader)
- Paper trading agent, halal stocks only. MUST stay PAPER = True. Claude never places trades, never real money. Real money only later, with user's own keys and his decision, start small.

## Facebook page = same videos as YouTube (setup 2 Dec, user said start)
- Islami-Waqiat make.yml (06:17 + 13:47 UTC) now also posts the SAME out/video.mp4 to the FB page via fb_post.py (<=90s vertical -> Reel, else normal page video), then Telegram message with link. Step is continue-on-error.
- Seerah: seerah_fb.yml daily 16:30 UTC (9:30 PM PKT) posts next episode as a normal page video (too long for reel). Source = GitHub release "seerah" asset epNN.mp4; posted list in long/fb_posted.json; title/description from long/epNN.json. If no new ep -> Telegram "koi nai qist nahi".
- NO new videos are generated for FB: only the same files made for YouTube. There is NO automatic daily long video: Seerah episodes are made by hand (ep_build -> ep_trim). Pass input ep="02" etc. to ep_trim and it also saves the final video to the release for FB (or run seerah_save.yml later). Ep01 saved from ep_trim run 46902600118.
- Token: Islami-Waqiat has NO page token. fb_send.sh hands the video to newspulse: pushes video+caption+fb_post.py+workflow to newspulse branch "fbqueue" using secret NEWSPULSE_DEPLOY_KEY (deploy key id 171862131 on newspulse, write). newspulse fbqueue.yml then posts with its PAGE_TOKEN. (If PAGE_TOKEN ever added to Islami-Waqiat, it posts directly.)
- ONLY Islamic shorts (make.yml) go to FB. Hairat Facts (facts.yml) must NOT go to FB (user, 2 Dec).
- Seerah Ep1 posted to FB 2 Dec as page video 29245407928455170 (6 min). Ep1 already on YouTube.
- newspulse hide.py hides ALL reels: never run hide.yml again. show.yml (input video_id) makes one reel public.
- newspulse islamreel.yml (own separate reels) stays DISABLED, not used anymore.
- Test reel 1479518214305256 made PUBLIC 2 Dec (user asked).

## User wishes (2 Dec)
- Facebook page must post the SAME Islami Waqiat shorts that go to YouTube (not separately generated ones). DONE 2 Dec (see section above). Daily = 2 shorts + 1 Seerah episode.
- Seerah long videos: when ready, upload to YouTube AND to the Facebook page (reels/video).
- Weekly: user opens a new chat per project and deletes the old one; update MEMORY.md before that.
