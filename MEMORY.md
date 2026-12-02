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
- New: newspulse/islami/ = copy of Islami story maker + fb_reel.py; workflow islamreel.yml (4/day cron) is DISABLED until user says start.
- First test reel 1479518214305256 set to privacy SELF (hidden) via hide.yml.
- User must rename page himself in Facebook app (API can't). Suggested name "Islami Waqiat".
- newspulse secrets: GEMINI_KEY, GROQ_KEY, PAGE_ID, PAGE_TOKEN, TELEGRAM_*. (No PIXABAY_KEY there: reels use plain backgrounds unless user adds it.)
