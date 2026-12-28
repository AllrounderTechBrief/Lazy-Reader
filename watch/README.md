# Watch-folder social autopilot

Drop vertical (9:16) videos in a folder. Twice a week (Tue and Fri, 14:00 Dublin = 19:30 India) the next one is published with an SEO title, caption, call to action and hashtags. New videos you drop go first; when they run out, library videos fill the slots, never the same video within 14 days.

**Dashboard:** https://raw.githack.com/AllrounderTechBrief/Lazy-Reader/social-library/watch/dashboard.html

| Folder | Goes to |
|---|---|
| `watch/9x16/` | every network that is switched on |
| `watch/tiktok/` | TikTok (Vista One) only |
| `watch/youtube/` | YouTube only (switched off for now) |
| `watch/instagram/` | Instagram only (switched off for now) |

**Add a video:** on GitHub open the folder on branch `social-library` → Add file → Upload files → Commit. Browser limit is 25 MB per file. The next run (06:05, 13:05, 14:05 UTC daily, or Actions → "Watch folder autopilot" → Run workflow) picks it up.

**Your own text (optional):** add `same-name.txt` next to the video: line 1 = title, the rest = caption. Or `same-name.json` with any of `app` (LR, VI, MV), `lang` (en, hi, gu), `topic`, `ai_people`, `title`, `caption`, `hashtags`. Without it the text is written from `seo.json` using the file name, so name files well: `hi-pdf-students.mp4`, `vista-magic-eraser-beach.mp4`, `media-vault-iphone-full.mp4`. Put `ai-presenter` in the name if AI people appear.

**Checks:** a video that isn't 9:16, is under 3 s, over 10 min or uses a banned word (WhatsApp, best, No.1, ratings, prices…) is rejected and listed on the dashboard.

## How it posts (`config.json` → `via`)

`auto` picks the first that works:
1. **TikTok API**, if secrets `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN` exist. Until TikTok approves (audits) the app, TikTok only allows private posts or drafts. The robot sends the video to the Vista One inbox as a draft, and you tap the notification and post.
2. **Buffer**, if a TikTok channel whose name contains `account` (ideawebsite191) is connected in Buffer. Posts go out publicly with no taps. The existing Buffer robot skips that channel (`autopilot/config.json` → `skipChannels`).
3. **Reminder**: a GitHub issue (email to you) with the video link and caption at each slot.

### TikTok API setup (once, free)
1. developers.tiktok.com → Manage apps → Create app (type Web). Add products **Login Kit** and **Content Posting API** (turn on Direct Post). Scopes: `user.info.basic`, `video.upload`, `video.publish`. Redirect URI: `https://lazyreader.thestreamic.in/`.
2. Add Vista One as a target user (Sandbox) or submit the app for review to post publicly.
3. On your PC: `python watch/engine/tiktok_auth.py <client key> <client secret> https://lazyreader.thestreamic.in/`
4. Repo → Settings → Secrets and variables → Actions → add the three secrets.

Switch everything off: Settings → Variables → `WATCH_AUTOPILOT` = `off`.
