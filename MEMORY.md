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
- bot.py runs every 5 min (bot.yml), obeys only TELEGRAM_CHAT_ID. Commands: post karo / <topic> par post karo, trending, video banao, status, band karo / chalu karo, help; anything else -> Gemini reply.
- Since 2 Dec: media sent to bot -> dispatches Islami-Waqiat clips.yml (save + Gemini review). News commands point to newspulse post.yml, which is now DISABLED (page became Islamic) - update bot text/commands if needed.

## halal-trader (repo halal-trader)
- Paper trading agent, halal stocks only. MUST stay PAPER = True. Claude never places trades, never real money. Real money only later, with user's own keys and his decision, start small.
- Status 3 Dec: 0 trades ever (runs exited in ~2s: Alpaca clock said closed, silent return; Telegram details only went out before 14 UTC).
- PR #1 (branch intraday-trader, 3 Dec): all-day intraday shifts (2 crons, loop every 2 min, 5-min bars, flat by 15:50 NY), $100 paper budget/day, max $25/stock, 4 positions, -$3 daily stop, plain Roman Urdu Telegram per trade + daily report + report card (real-money test only after 40+ days, 100+ trades, net profit, 55%+ green days). Claude max 40 calls/day.
- Needs repo PUBLIC (~400 Actions min/day). User asked if safe: told him secrets stay hidden; make repo PRIVATE again before any real money (logs would show real trades).
- User wants 10-20%/day: told unrealistic; agent aims small steady gains, never loosen risk to chase it.
- PR #1 MERGED 3 Dec 11:23 UTC; repo made PUBLIC 3 Dec (user approved).
- User (3 Dec) knows nothing about trading and gave Claude responsibility to keep training/improving the agent (less loss, more profit, read charts, watch news). His wish: ~$10/day on $100 via many short trades (~$1 each). Told him: $1 on a $25 trade = 4% move, unrealistic; realistic is cents per trade; judge by report card, not $10/day. Never loosen risk limits to chase it.
- PR #2 news-check (headlines in AI prompt before buy + remove __pycache__): opened 3 Dec, merge needs user OK.
- User standing wish (3 Dec): keep improving the agent with good ideas from anywhere (other repos/research), goal = profit or at least not lose all. Decision: wait 1-2 weeks of baseline record first, then add cheap TradingAgents-style 'bull vs bear + risk manager' AI debate before each buy, and compare. Reviewed repos: TradingAgents (research, costly), ai-hedge-fund (educational), freqtrade (crypto only), Lean (too heavy).

## Facebook page = same videos as YouTube (setup 2 Dec, user said start)
- Shorts: make.yml posts the SAME out/video.mp4 to FB right after making (fb_caption.py + fb_send.sh), no approval needed (user 3 Dec). Never Hairat Facts.
- Seerah long videos: user approves them; FB only AFTER it is on YouTube. seerah_fb.yml (16:30 UTC) skips while branch tmp-ep-upload exists (ep_trim makes it, deleted after YouTube upload); then posts newest new fixed-video artifact (or release asset). Whoever uploads Seerah to YouTube must delete tmp-ep-upload afterwards.
- Logo swap (fb_logo.py, fb_logo_sample.yml, 'ISLAMIC REELS') exists but NOT used: user wants videos exactly as on YouTube.
- Seerah: seerah_fb.yml daily 16:30 UTC (9:30 PM PKT) posts next episode as a normal page video (too long for reel). Source = GitHub release "seerah" asset epNN.mp4; posted list in long/fb_posted.json; title/description from long/epNN.json. If no new ep -> Telegram "koi nai qist nahi".
- NO new videos are generated for FB: only the same files made for YouTube. There is NO automatic daily long video: Seerah episodes are made by hand (ep_build -> ep_trim). Pass input ep="02" etc. to ep_trim and it also saves the final video to the release for FB (or run seerah_save.yml later). Ep01 saved from ep_trim run 46902600118.
- Token: Islami-Waqiat has NO page token. fb_send.sh hands the video to newspulse: pushes video+caption+fb_post.py+workflow to newspulse branch "fbqueue" using secret NEWSPULSE_DEPLOY_KEY (deploy key id 171862131 on newspulse, write). newspulse fbqueue.yml then posts with its PAGE_TOKEN. (If PAGE_TOKEN ever added to Islami-Waqiat, it posts directly.)
- ONLY Islamic shorts (make.yml) go to FB. Hairat Facts (facts.yml) must NOT go to FB (user, 2 Dec).
- seerah_fb.yml also picks new ep_trim "fixed-video" artifacts (made after 2 Dec 16:00Z) if no release asset; ep number = last posted + 1; title from long/epNN.json or generic. Final Seerah video MUST go through ep_trim.
- Seerah Ep1 posted to FB 2 Dec as page video 29245407928455170 (6 min). Ep1 already on YouTube.
- newspulse hide.py hides ALL reels: never run hide.yml again. show.yml (input video_id) makes one reel public.
- newspulse islamreel.yml (own separate reels) stays DISABLED, not used anymore.
- Test reel 1479518214305256 made PUBLIC 2 Dec (user asked).

## User wishes (2 Dec)
- Facebook page must post the SAME Islami Waqiat shorts that go to YouTube (not separately generated ones). DONE 2 Dec (see section above). Daily = 2 shorts + 1 Seerah episode.
- Seerah long videos: when ready, upload to YouTube AND to the Facebook page (reels/video).
- Weekly: user opens a new chat per project and deletes the old one; update MEMORY.md before that.

## AI tools checked (3 Dec) - user's lists, verdict per project
Rule (user): check every new tool against ALL projects (Islami Waqiat, Hairat Facts, Seerah, FB page, Telegram bot, halal-trader, architecture channel).
- OpenMontage (open-source, agentic video pipeline; runs with Claude Code, FFmpeg, Piper TTS, Remotion): USEFUL, can run in GitHub Actions free. Hairat Facts = stock-footage mode (long videos too; facts only from facts.json, Gemini only writes, user approves on Telegram before upload; YouTube "reused content" risk -> own script/voice/subtitles). Islami/Seerah = image-to-video mode only (stock footage has faces/modern world).
- World Labs Marble (3D worlds from text/image, has API, paid): Seerah empty backgrounds; architecture walkthrough of finished house.
- Image2Layer (flat image -> layers): parallax shots/thumbnails, manual (no API).
- Floor Plan AI, Modelfy 3D: architecture channel only.
- Google AI Studio: already used (GEMINI_KEY), test prompts/voices.
- Arena AI (lmarena, free chat with top models): try scripts/titles on phone, not for automation.
- TAAFT free video generator (theresanaiforthat.com/@taaft/video-generator): 100 free/day, 5-8s clips, 864x480, model unknown, no API, Cloudflare blocks cloud browser (user makes clips on phone). Test 3 Dec: style OK but showed faces, camels turned into horses, medieval helmets. Use only for free prompt practice / faceless backgrounds; final clips from Flow.
- Freebuff (free ad-funded coding agent, open-source models, CLI/desktop/web/Android, daily "free bucks", best model ~3h/day): backup only when Claude limit ends; NEVER on halal-trader repo; give access to one repo only.
- NOT useful: Animot (faces), Music2StoryboardGen, UluP Desktop, PeelPals, Palmier Pro (Mac only), Meta AI (faces/avatars), Meetily (meetings), Voicebox (desktop only; Charon voice fine).
- AVOID: OmniRoute / 9router ("free unlimited Claude" via others' free accounts, TLS stealth) - ban risk, keys/data leak.
- Video models (Dec 2026): Sora shut down; Kling 3.0 best value (beat Veo 3.1 in one test); Veo 3.1 (Flow) best cinematic. Flow free = 50 credits/day (~5 Veo 3.1 Lite clips); Google AI Pro = 1000/month.

## Architecture channel (paused)
- Idea: viral "construction timelapse" shorts: fixed camera, empty plot -> house built (or renovation before -> after). Earlier attempts were slow and bad quality.
- Method found: 1) Nano Banana makes 5-9 stage images, same camera angle (plot, digging, foundation, columns, walls, roof, plaster, paint, finished). 2) Flow "Frames to Video": start+end frame per clip, prompt says camera fully static. 3) GitHub workflow joins clips + work sounds/music. 8s per clip -> 9 images/8 clips ~ 64s. Free credits too low for good quality; paid plan (Google AI Pro or Kling) is user's decision.
