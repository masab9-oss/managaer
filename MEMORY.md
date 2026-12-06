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
- Uploads to YouTube are done by Claude scheduled tasks (Composio YOUTUBE_MULTIPART_UPLOAD_VIDEO): "Dopahar upload" trig_013UBWK881VDb4KDvj5vwukZ 08:43 Lisbon (max 1 Islami + 1 Hairat from last 12h, skips ids in uploaded.json). "Roz ka check" trig_017XXgWSJXoiY9ytAoxaAUg3 15:41 Lisbon. Its prompt updated 6 Dec: expects Islami 'Make Video' TWICE daily (06:17 + 13:47 UTC) + Hairat twice; nothing else changed.
- Goal: YPP before Feb 2027 (1000 subs + 4000 h, or 10M Shorts views/90d).
- Ideas pending: weekly refresh of viral_titles.json (costs YouTube quota, keep small).

## Telegram Manager bot = JARVIS (repo managaer, PUBLIC repo; built 6 Dec)
- bot.yml runs `bot.py --listen 55` (Telegram long-poll, replies in seconds); cron */20 + concurrency keeps one listener alive. Secrets added later need a restart (cancel run + dispatch). `selftest=yes` dispatch tests AI + Charon voice (log shows only timings).
- jarvis.py = AI with tools (status, list_runs, list_workflows, run_workflow [upload/publish workflows need masab_confirmed], run_log, list/read/write_file [not .github/ or managaer *.py], remember, approve_episode, web_search). Never says "ask Claude".
- Brain: Groq first (GROQ_KEY; gpt-oss-120b -> qwen3.8-27b -> gpt-oss-20b; 8k tokens/min so prompts kept short), then Gemini (JARVIS_GEMINI_KEY, own Google project, NOT the Seerah/Shorts keys; flash-lite -> flash). Free Gemini ~20 req/day/model.
- Voice: voice note in (Gemini audio / Groq whisper); voice reply when he sends voice or asks "awaz": text -> Urdu script -> Charon (Gemini TTS, Jarvis key) -> fallback edge-tts UzmaNeural. Phone calls impossible for bots.
- Approval (fixed 6 Dec after a plain "ok" chat reply was taken as approval): ONLY "theek hai"/ok as a Telegram REPLY to the draft video, or with the episode named ("Ep4 theek hai"). Plain "ok" -> Jarvis. Then dispatches Islami-Waqiat ep_approve.yml for the single epNN_draft.mp4 in release 'seerah' (several -> asks which); yt_long uploads 8:30 PM PKT. Other messages go to Jarvis.
- GH_TOKEN can READ but NOT WRITE Islami-Waqiat contents (403): long/approvals.json never existed. Masab won't change token ("khud karo"). Jarvis history/memory = jdata/ saved encrypted (openssl, TELEGRAM_TOKEN) in managaer Actions cache.
- Media sent to bot -> Islami-Waqiat clips.yml (unchanged). newspulse post.yml is disabled.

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

## Seerah long videos (backup 3 Dec)
Backup of Claude project "Seerah wali videos" (project may be deleted). Files backed up in masab9-oss/Islami-Waqiat long/prompts/ (ep01-03 prompts, ep02/ep03 json + make_epNN.py, ep03_prompts.html, youtube-seo, channel-branding).

Project essentials:
- Masab (Lisbon, mobile only). Reply in Roman Urdu, short. Save usage: no polling, no reading long logs/video frames unless asked.
- Goal: Seerah long videos for YouTube "Islami Waqiat" (repo masab9-oss/Islami-Waqiat, GitHub via Composio). 8-10 min, chronological, ~2/week, monetize before Feb 2027.
- STYLE (ref = "Saad bin Abi Waqqas / Uhud" video by IlmNest): Hand-drawn graphic novel, fine ink cross-hatching, muted sand/brown/faded teal, matte paper texture, shallow depth of field, mostly close-ups (hands, bows, feet), wide shots of armies on ridges. Faces always wrapped in cloth, only a thin glowing white line for eyes.
- ISLAMIC RULES: Prophet ﷺ only as soft white light. Sahaba/people never show faces. No AI Quran recitation: Arabic on screen + Urdu translation voice only. Correct details (ababeel = small swallow-like birds, NOT crows; stones fall on army in desert, NO sea).
- WORKFLOW: 1) Claude writes COMPLETE copy-paste prompts (style line inside). 2) Masab makes them in Google Flow (Image first, then Frames to Video with short "Harkat" prompt). 3) Clips -> Telegram Manager bot -> library/clips in repo + Gemini review (clips.yml). 4) Claude builds full video (Charon Urdu voice, subtitles, map, nasheed, logo) from library clips, clip audio removed.
- STATUS (3 Dec): Ep1 (Ashab-ul-Feel) + Ep2 uploaded. Ep2 = https://youtu.be/0aEgEpy1yKc. Ep3 script/prompts ready, awaiting pictures; Ep3 prompts page https://claude.ai/artifact/JRo3taZA7kmPhyihcaXjJg (Ep2 template claude.ai/artifact/62KqcrS7LX364DDwL5BeYH). Islami-Waqiat PR 2 (Shorts-from-long + YouTube SEO changes) scheduled tomorrow morning (4 Dec).

Project memory (copied as-is):
- Gemini keys: GEMINI_KEY_EPISODES + GEMINI_KEY_EPISODES_2 sirf Seerah lambi episodes ke liye. Shorts/Hairat Facts sirf purani key. Episode purani key tabhi use kare jab us din ke Shorts ban chuke hon. Ek run mein max 4 TTS requests.
- Masab: koi paid suggestion nahi (monetization tak). Roz 1 lambi video goal; upload 8:30 PM PKT, Shorts time se alag.
- Sakht rule: har beat ki tasveer sirf usi cheez ki jo narration mein zikr ho; mismatch ho to Telegram par na bhejo. Approved file bina trim ke YouTube + Facebook dono par (ep_trim trim=no). Upload ke baad tmp-ep-upload branch delete.
- SAKHT (3 Dec): Image prompts HAMESHA Ep1/Ep2 wale format mein do: Artifact web page (har beat card: Urdu line, prompt box, Copy button, "Bana liya" tick + progress bar). Ep3 ka pehla md format REJECTED; kabhi sirf .md file na bhejo.
- Har Sunday raat: memory ko poore hafte ke kaam se khud update karna. Masab har Monday nayi chat shuru karte hain.
- Voice (3 Dec): Asad (Microsoft) REJECTED, robotic. Order: Charon purana model -> Charon Model 1 -> Model 2 (alag daily limits). Teeno fail = line badal kar dobara.
- TAAFT free generator (theresanaiforthat.com, Masab ke account se login): Videos 100/day free (Masab ke mutabiq, unverified), commercial OK, image = reference only, ~10 min/video. No API, server se site block. Plan: laptop + Claude in Chrome.
- Tools checked (3 Dec): World Labs rejected (3D only, API paid, shuts 8 Jan 2027). Other free video tools ~1-5 clips/day, no free API. Decision: Google Flow.
- Channel: ek hi channel (Shorts + lambi), same logo (hara bg, sunehra chaand, ISLAMI WAQIAT; FB copy "ISLAMIC REELS"). Profile pic YouTube API se nahi lagti, Masab mobile se lagate hain.
- Growth (3 Dec, Masab: "zimmedari tumhari", "khud karo, mujhe mat bolo"): analytics PK 13% IN 9%. Har upload par: Roman Urdu | Urdu | Seerat un Nabi ﷺ Ep N title; Roman+Urdu+Hindi+English description + hashtags; defaultLanguage/defaultAudioLanguage ur; "Seerah Series" playlist; Shorts description -> lambi video link; lambi video par comment (playlist link); strong hook pehle 30 sec; roz same time. Checklist: long/YOUTUBE_SEO.md (branch youtube-reach). Related video/end screen baad mein laptop + Claude in Chrome.
- Composio YouTube alias: islami-waqiat (channel UCvNQEsBcww9tXC_z4ypXRrg). YouTube API quota reset 08:00 UTC.
- Shorts roz 2 (approved 3 Dec): 6:47 PM PKT wala Short = nayi lambi qist ka pehla 45s hook (long/ep_short.py, make.yml), Gemini nahi. long/shorts_cut.json = jin qiston ka Short ban chuka. long/youtube.json = playlist + episode video ids.
- ZERO GALTI (Masab 3 Dec raat): background picture HAMESHA wohi cheez dikhaye jis ka us waqt narration mein zikr ho; prompts likhte waqt aur video jodte waqt (beat timing) dono jagah har beat check karo.
- Voice: poori episode ki awaz pehle mukammal banao (saari lines), limit khatam hone se pehle; adhoori awaz par video kabhi na banao.
- 4 Dec 08:12 UTC SEO DONE: Ep1 = ULK1obV90Og, Ep2 = 0aEgEpy1yKc (re-uploaded 4 Dec 09:25 UTC on Masab's ask; old AjRH9sTAnuQ had 0 views, deleted; Composio uploads RJQI7RBM9Qw/FzjQcrxI76A/v1GadLueWxk (375MB and 217MB) ALL stuck at P0D processing; Masab uploaded from phone 11:19 UTC, Claude set metadata). LESSON: long Seerah episodes -> Masab uploads from phone, Claude sets title/desc/tags/playlist. Never delete a working video before the new one processes. Ep1 got madeForKids=true on 4 Dec (Masab to set No in Studio). naye Roman|Urdu titles, 4-zabaan descriptions, tags, category 27. Playlist 'Seerah Series | سیرت النبی ﷺ' = PLU5OqG9bXwYs (public, Ep1+Ep2). long/youtube.json committed. PR 2 merged 3 Dec.
- Re-upload path for >250MB video: run ep_reupload.yml (input ep) -> tmp-ep-upload branch 90MB parts -> workbench join -> upload_local_file -> YOUTUBE_UPLOAD_VIDEO (MULTIPART fails 413). Delete tmp-ep-upload after.
- PITFALL: Composio YOUTUBE_UPDATE_VIDEO defaultAudioLanguage ko en-US kar deta hai (language field nahi leta); proxy default account (Mk Islamic Videos) use karta hai, islami-waqiat nahi. Language Masab Studio app se Urdu karte hain. Naye uploads par upload ke waqt hi ur set karo.
- Episodes: Ep1 Ashab-ul-Feel (long/ep01.json). Ep2 birth -> Halima -> Shaq-e-Sadr -> Amina death -> Abdul Muttalib death. Ep3: Abu Talib, Sham safar + Bahira (age 12), bakriyan charana, Harb al-Fijar, Hilf al-Fudul, Sadiq-Ameen (61 beats); ends teasing Ep4 = Khadija ka tijarati qafila + nikah. make_epNN.py generates json + md (STYLE/FACE/LIGHT lines auto added). Image naam = beat number (e.g. 5.3) jab bot ko bhejo.

- SYNC FIX (4 Dec, Masab's repeated complaint 'tasveer awaz se pehle badal jati hai'): build_from_library.py now times every beat from the spoken voice (faster-whisper word times), cuts pauses with numpy (ffmpeg aselect did not shorten on CI), remakes a voice part if Gemini skipped a line, cuts tail babble, and STOPS unless log says 'SYNC CHECK OK'. Always run ep_build voice_only=1 first, then full build. Telegram gets only finished videos. Ep3 fixed build: run 47347812958 (7.8 min).

## Status 6 Dec 2026 (end of long chat)
- YouTube uploads now run in GitHub Actions via Composio (COMPOSIO_API_KEY): yt_pending 08:40/14:20/19:10 UTC Shorts (both channels), yt_long 15:30 UTC (8:30 PM PKT) Seerah episodes. Every upload sets video+audio language Urdu at upload time; never edit metadata afterwards.
- Plan: Ep2 re-upload 7 Dec, Ep3 8 Dec, both 8:30 PM PKT (long/yt_plan.json). Old Ep2 deleted only after new one processes and Masab OKs.
- Old GitHub artifacts cleaned up. Facebook posting paused (Masab's FB account issue).
- Ep4/Ep5 still need 4 pictures from Masab (send to the bot).
- All WRITING work (scripts, image prompts, titles, Shorts facts) -> give Masab a ready prompt for RusherAI (chat only, never credentials); Jarvis can also write.
