# Lazy Reader – social autopilot plan

Owner: JP. Goal: reach readers across India (Hindi, Gujarati, English) with zero ad budget.
Website: https://lazyreader.thestreamic.in

## Accounts
- Metricool brand id 8767453, timezone Europe/Dublin. Connected: YouTube "Europe Trailblazer" (owner approved app Shorts there), TikTok "vistora74" (owner approved; TikTok is blocked in India, reaches diaspora). Free plan: max 20 posts per calendar month, and ONE POST TO TWO NETWORKS COUNTS AS TWO (checked on help.metricool.com, 18 Dec 2026). Count networks, not posts. December 2026 is planned to exactly 20. From January: one network per slot, Hindi and Gujarati videos to YouTube (TikTok is blocked in India), English videos to TikTok; keep 4 free for the Vault Studio rotation.
- Buffer organization 6b1bc2c5a04958034d6fe2e8 ("My organization"). Free plan: 3 channels, max 10 queued posts per channel. Connected: YouTube "Prerak's tech World" (channel 6b1bc8ed5ead0a865d931f3d) – a different channel from Metricool's, so post there too. Any channel added later (X etc.) is also used.

## Metricool priority (JP, 28 Dec 2026)
When the monthly cap is tight, fill slots in this order: 1) Lazy Reader and MobiArchive, 2) MyDesktopHub (promo video coming), 3) everything else (Vista Recorder, PC Care, Vault Studio, Vista Image Studio). Lower-priority posts move to later months rather than displace 1–2. Vista Recorder draft moved from 4 Jan to 4 Mar 2027; PC Care draft moved from 14 Jan to 11 Mar 2027.

## Schedule (researched)
India Shorts peak: 7–9 pm IST, Wed and Fri strongest, Sunday evening strong for educational content.
Slots: Wednesday, Friday, Sunday at 14:30 Europe/Dublin (= 20:00 IST). Keep 2 weeks queued ahead.
Buffer YouTube "Prerak's tech World": Tuesday, Thursday, Saturday at 14:30 Dublin, same rotation (slot 0 = Sat 2026-12-12; slots 0–9 to 2 Jan 2027 already scheduled), with titles different from the Metricool posts (tech/tutorial angle). YouTube category id 28.
Other Buffer channels (X etc., when connected): Wed/Fri/Sun 14:30 Dublin.

## Video rotation (public URLs)
Base: https://raw.githubusercontent.com/AllrounderTechBrief/Lazy-Reader/social-library/videos/
Slot 0 = Sun 2026-12-13. Slot n uses video ROTATION[n mod N], N = number of videos in the list below. Cycle = floor(n/N).
0 en-too-tired-to-read.mp4 (17 s, English)
1 gu-real-app-gujarati-reading.mp4 (43 s, Gujarati)
2 reel-english-50s-9x16.mp4 (51 s, English)
3 en-english-hindi-gujarati.mp4 (17 s, English)
4 gu-listen-and-follow.mp4 (34 s, Gujarati)
5 howto-english-9x16.mp4 (51 s, English)
6 en-open-anything.mp4 (20 s, English)
7 gu-bookmarks-notes-sleep.mp4 (38 s, Gujarati)
8 en-smart-clean-quick-listen.mp4 (26 s, English)
9 gu-full-guide.mp4 (171 s, Gujarati; YouTube type short is OK, under 3 min)
10 hi-ai-father-son-listen-9x16.mp4 (54 s, Hindi) [AI people]
11 en-ai-presenter-smart-clean.mp4 (33 s, English) [AI people]
12 en-dont-read-it-listen-quick-listen.mp4 (26 s, English)
13 en-ai-presenter-english-hindi-gujarati.mp4 (33 s, English) [AI people]
14 en-trailer-paste-text-or-link-9x16.mp4 (49 s, English) [AI people]
15 en-your-pdfs-can-talk.mp4 (20 s, English) [AI people]
16 en-bookmark-highlight-notes.mp4 (18 s, English) [AI people]
Slots 0–9 (13 Dec 2026 – 3 Jan 2027) are already scheduled. New approved videos from JP's promo folder are appended to the end of the numbered list above (next number) by the weekly "Lazy Reader promo folder sync" task (see manifest.json). Videos marked [AI people] contain AI-generated people: set YouTube isAiGeneratedContent/isAiGenerated true and TikTok isAigc true for them.

## Facts you may claim (nothing else)
- Reads text aloud: paste text or a web link, or open a PDF, e-book (EPUB) or Word file.
- English, Hindi and Gujarati. Highlights each sentence as it reads.
- Smart Clean skips page numbers, headers and footnotes. Quick listen gives key points or a 1, 5 or 10 minute version.
- Bookmarks, highlights, notes, notebook, sleep timer. Android can save as audio.
- Free on Microsoft Store and in the browser. No sign-up.
- Android app: invite-only beta; join by emailing thestreamic@gmail.com with a Gmail address.
Never claim: Gujarati/Hindi PDF import, offline use, ratings, user counts, testimonials, awards, "best", "No.1".
Never mention or show reading WhatsApp or other messaging chats.

## Caption template
Line 1–2: hook + benefit for the video's topic (in the video's language; Gujarati videos in Gujarati script, plus one English line).
Line 3: one Hindi line for Hindi search (e.g. "PDF पढ़कर सुनाने वाला फ्री ऐप").
Footer (always, exact):
Free on Microsoft Store and in your browser 👉 lazyreader.thestreamic.in
Android app: invite-only beta – email thestreamic@gmail.com with your Gmail to join.
Narration: AI voice · App sound: real Lazy Reader recording
Hashtags: #Shorts (if under 3 min) + 4–6 of #TextToSpeech #ReadAloud #PDFReader #StudyTips #Audiobook #Hindi #Gujarati #ગુજરાતી #HindiTextToSpeech #GujaratiTextToSpeech #Students #LazyReader
YouTube: title ≤ 90 chars with a search keyword (text to speech / read aloud / PDF / Hindi / Gujarati), type short, category SCIENCE_TECHNOLOGY, madeForKids false, 6–10 tags. Every cycle must use a NEW title and caption angle (students on the go, parents and grandparents, eye strain, commute, exam revision, bedtime listening, festival or season), never repeat an earlier title.
TikTok: title ≤ 60 chars, PUBLIC_TO_EVERYONE, commercialContentOwnBrand true.
X: ≤ 270 chars, hook + link + 2 hashtags + "AI voice" note, attach the video.
