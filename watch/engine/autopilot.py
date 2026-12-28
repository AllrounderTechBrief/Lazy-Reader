"""Watch-folder social autopilot.

Drop 9:16 videos in watch/9x16 (all networks) or watch/tiktok, watch/youtube,
watch/instagram (one network). Each run: check the videos, write SEO captions,
plan the next slots, publish what is due, and rebuild watch/dashboard.html.
Standard library only, plus ffprobe/ffmpeg.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get("GITHUB_REPOSITORY", "AllrounderTechBrief/Lazy-Reader")
BRANCH = os.environ.get("WATCH_BRANCH", "social-library")
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/watch/"
DRY = os.environ.get("DRY_RUN", "") == "1"
POST_NOW = os.environ.get("POST_NOW", "") == "1"
NETS = ["tiktok", "youtube", "instagram"]
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LOG = []


def log(msg):
    LOG.append(msg)
    print(msg, flush=True)


def rj(name, default):
    try:
        with open(os.path.join(W, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def wj(name, data):
    with open(os.path.join(W, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def now_utc():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def http(method, url, body=None, headers=None, form=False, raw=None, timeout=120):
    h = dict(headers or {})
    data = raw
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json; charset=UTF-8")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(txt) if txt.strip().startswith(("{", "[")) else txt)
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(txt)
        except ValueError:
            return e.code, txt


# ---------------------------------------------------------------- videos

def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:stream_side_data=rotation:stream_tags=rotate:format=duration",
         "-of", "json", path], capture_output=True, text=True)
    if out.returncode:
        return None
    j = json.loads(out.stdout or "{}")
    st = (j.get("streams") or [{}])[0]
    w, h = st.get("width", 0), st.get("height", 0)
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        rot = int(float(sd.get("rotation", 0) or 0))
    rot = rot or int((st.get("tags") or {}).get("rotate", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return {"w": w, "h": h, "sec": round(float((j.get("format") or {}).get("duration", 0) or 0), 1)}


def check(info, size_mb, cfg):
    if not info or not info["w"]:
        return "not a readable video"
    r = info["h"] / info["w"]
    if r < 1.6 or r > 1.95:
        return f"not 9:16 ({info['w']}x{info['h']})"
    if info["sec"] < 3:
        return "shorter than 3 seconds"
    if info["sec"] > 600:
        return "longer than 10 minutes"
    if size_mb > cfg.get("max_mb", 280):
        return f"bigger than {cfg.get('max_mb', 280)} MB"
    return ""


def thumb(src, key):
    name = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:80] + ".jpg"
    out = os.path.join(W, "thumbs", name)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", src, "-frames:v", "1",
                        "-vf", "scale=240:-2", "-q:v", "5", out], capture_output=True)
    return "thumbs/" + name if os.path.exists(out) else ""


def fetch(url, dest):
    with urllib.request.urlopen(url, timeout=300) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)


# ---------------------------------------------------------------- SEO

def words(s):
    return re.findall(r"[a-z0-9]+", s.lower())


def detect(stem, seo):
    s = stem.lower()
    toks = set(words(s))
    app = "LR"
    best = 0
    for code, a in seo["apps"].items():
        score = sum(1 for k in a["detect"] if (k in toks or (len(k) > 3 and k in s)))
        if code != "LR":
            score *= 2
        if score > best:
            app, best = code, score
    lang = "en"
    if s.startswith("hi-") or "hindi" in toks and "english" not in toks:
        lang = "hi"
    if s.startswith("gu-") or "gujarati" in toks and "english" not in toks:
        lang = "gu"
    if s.startswith(("hi-", "gu-", "en-")):
        lang = s[:2]
    topics = seo["apps"][app]["topics"]
    topic = "general"
    tbest = 0
    for name, t in topics.items():
        sc = sum(1 for k in t["kw"] if k in s)
        if sc > tbest:
            topic, tbest = name, sc
    ai = bool(re.search(r"(^|[-_ ])ai([-_ ]|$)", s)) and any(k in s for k in ("presenter", "people", "father", "person", "avatar", "host"))
    return app, lang, topic, ai


def clean_ok(text, seo):
    low = " " + text.lower() + " "
    for w in seo["forbidden"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", low):
            return w
    return ""


def make_seo(stem, seo, n, sidecar):
    app, lang, topic, ai = detect(stem, seo)
    if sidecar.get("app") in seo["apps"]:
        app = sidecar["app"]
    lang = sidecar.get("lang", lang)
    topic = sidecar.get("topic", topic)
    ai = bool(sidecar.get("ai_people", ai))
    a = seo["apps"][app]
    t = a["topics"].get(topic) or a["topics"]["general"]
    pick = lambda arr: arr[n % len(arr)] if arr else ""
    by = lambda d: d.get(lang) or d.get("en") or []
    title = sidecar.get("title") or pick(by(t["title"]))
    if sidecar.get("caption"):
        body = sidecar["caption"]
    else:
        body = pick(by(t["body"]))
        if lang == "en" and a.get("hindi_line"):
            body += "\n" + a["hindi_line"]
    cta = pick(by(a["cta"]))
    tags = list(dict.fromkeys(t["tags"][n % 2:n % 2 + 3] + a["core_tags"]))
    if lang == "hi":
        tags.insert(0, "#Hindi")
    if lang == "gu":
        tags[0:0] = ["#Gujarati", "#ગુજરાતી"]
    tags = sidecar.get("hashtags", " ".join(tags[:5]))
    parts = [body]
    if ai:
        parts[0] += "\n" + seo["ai_people_note"]
    parts.append(cta)
    if a["footer"]:
        parts.append(a["footer"])
    parts.append(tags)
    cap = "\n\n".join(p for p in parts if p).strip()[:2200]
    return {"app": app, "lang": lang, "topic": topic, "ai_people": ai, "title": title[:60], "caption": cap}


def sidecar_for(path):
    stem = os.path.splitext(path)[0]
    if os.path.exists(stem + ".json"):
        with open(stem + ".json", encoding="utf-8") as f:
            return json.load(f)
    if os.path.exists(stem + ".txt"):
        with open(stem + ".txt", encoding="utf-8") as f:
            lines = f.read().strip().splitlines()
        if lines:
            return {"title": lines[0].strip(), "caption": "\n".join(lines[1:]).strip() or lines[0].strip()}
    return {}


# ---------------------------------------------------------------- scan

def scan(state, cfg, seo):
    items = state.setdefault("items", {})
    enabled = [n for n in NETS if cfg["networks"].get(n, {}).get("enabled")]
    seen = set()
    for folder in ["9x16"] + NETS:
        d = os.path.join(W, folder)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.lower().endswith(VIDEO_EXT):
                continue
            rel = f"{folder}/{fn}"
            p = os.path.join(d, fn)
            key = "file:" + rel
            seen.add(key)
            size = os.path.getsize(p)
            it = items.get(key)
            sc_raw = b""
            for ext in (".txt", ".json"):
                sp = os.path.splitext(p)[0] + ext
                if os.path.exists(sp):
                    sc_raw += open(sp, "rb").read()
            sig = f"{size}:{hashlib.sha1(sc_raw).hexdigest()[:10]}"
            if it and it.get("sig") == sig and not it.get("gone"):
                continue
            info = probe(p)
            reason = check(info, size / 1048576, cfg)
            sc = sidecar_for(p)
            meta = make_seo(os.path.splitext(fn)[0], seo, 0, sc) if not reason else {}
            bad = clean_ok(meta.get("caption", "") + " " + meta.get("title", ""), seo) if meta else ""
            if bad:
                reason = f"caption has a word that is not allowed: '{bad}'"
            items[key] = {
                **(it or {}), **meta,
                "id": key, "name": fn, "source": "folder",
                "url": RAW + urllib.parse.quote(rel),
                "path": rel, "sig": sig, "mb": round(size / 1048576, 1),
                "sec": (info or {}).get("sec"), "dims": f"{(info or {}).get('w')}x{(info or {}).get('h')}",
                "networks": enabled if folder == "9x16" else [folder],
                "rejected": reason, "custom": bool(sc), "gone": False,
                "first_seen": (it or {}).get("first_seen") or iso(now_utc()),
                "thumb": thumb(p, key) if not reason else "",
            }
            log(("REJECTED " if reason else "Found ") + rel + (": " + reason if reason else f" -> {meta['app']} {meta['lang']} '{meta['title']}'"))
    for key, it in items.items():
        if it.get("source") == "folder" and key not in seen and not it.get("gone"):
            it["gone"] = True
            log("Removed from folder: " + it["path"])
    for s in rj("seed.json", {"items": []})["items"]:
        if s["id"] not in items:
            items[s["id"]] = {**s, "source": "library", "name": s["url"].rsplit("/", 1)[1],
                              "first_seen": "2000-01-01T00:00:00Z", "rejected": ""}


def ensure_thumb(it):
    if it.get("thumb") or it.get("source") != "library":
        return
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "v.mp4")
        try:
            fetch(it["url"], p)
            info = probe(p)
            it["sec"] = (info or {}).get("sec")
            it["dims"] = f"{(info or {}).get('w')}x{(info or {}).get('h')}"
            it["mb"] = round(os.path.getsize(p) / 1048576, 1)
            it["thumb"] = thumb(p, it["id"])
        except Exception as e:  # noqa: BLE001
            log(f"Thumbnail skipped for {it['name']}: {e}")


# ---------------------------------------------------------------- plan

def slot_times(cfg, start, days):
    tz = ZoneInfo(cfg["timezone"])
    hh, mm = map(int, cfg["slots"]["time"].split(":"))
    want = {DAYS.index(d[:3].title()) for d in cfg["slots"]["days"]}
    local = start.astimezone(tz).date()
    out = []
    for i in range(days + 1):
        day = local + dt.timedelta(days=i)
        if day.weekday() in want:
            out.append(dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(dt.timezone.utc))
    return out


def plan(state, cfg):
    now = now_utc()
    items = state["items"]
    gap = dt.timedelta(days=cfg.get("min_gap_days_same_video", 14))
    for net in NETS:
        if not cfg["networks"].get(net, {}).get("enabled"):
            continue
        slots = state.setdefault("slots", {}).setdefault(net, {})
        # free planned slots whose item disappeared
        for k, s in list(slots.items()):
            it = items.get(s["item"], {})
            if s["status"] == "planned" and (it.get("gone") or it.get("rejected") or net not in it.get("networks", [])):
                del slots[k]
        for t in slot_times(cfg, now - dt.timedelta(hours=6), cfg.get("plan_ahead_days", 14)):
            k = iso(t)
            if k in slots or t < now - dt.timedelta(hours=6):
                continue
            used = [(parse(sk), s["item"]) for sk, s in slots.items() if s["status"] not in ("failed", "skipped")]
            cands = []
            for it in items.values():
                if it.get("rejected") or it.get("gone") or net not in it.get("networks", []):
                    continue
                times = [ut for ut, iid in used if iid == it["id"]]
                if any(abs(ut - t) < gap for ut in times):
                    continue
                fresh = 0 if not times else 1
                src = 0 if it["source"] == "folder" else 1
                last = max(times) if times else dt.datetime.min.replace(tzinfo=dt.timezone.utc)
                cands.append(((fresh, src, last, it.get("first_seen", "")), it))
            if not cands:
                log(f"{net}: nothing eligible for {k}")
                continue
            cands.sort(key=lambda c: c[0])
            it = cands[0][1]
            n = sum(1 for _, iid in used if iid == it["id"])
            slots[k] = {"item": it["id"], "status": "planned", "use": n + 1}
            log(f"{net}: planned {k} -> {it['name']}")


def text_for(it, use, seo):
    """First use keeps the written caption; repeats get a fresh title and opening line."""
    if use <= 1 or it.get("custom"):
        return it["title"], it["caption"]
    stem = os.path.splitext(it["name"])[0]
    m = make_seo(stem, seo, use - 1, {"app": it.get("app"), "ai_people": it.get("ai_people")})
    return m["title"], m["caption"]


# ---------------------------------------------------------------- publishers

class TikTok:
    API = "https://open.tiktokapis.com"

    def __init__(self):
        self.key = os.environ.get("TIKTOK_CLIENT_KEY")
        self.secret = os.environ.get("TIKTOK_CLIENT_SECRET")
        self.refresh = os.environ.get("TIKTOK_REFRESH_TOKEN")
        self.token = None

    def ready(self):
        return all([self.key, self.secret, self.refresh])

    def auth(self, state):
        if self.token:
            return
        code, r = http("POST", self.API + "/v2/oauth/token/", {
            "client_key": self.key, "client_secret": self.secret,
            "grant_type": "refresh_token", "refresh_token": self.refresh}, form=True)
        if code != 200 or "access_token" not in r:
            raise RuntimeError(f"TikTok sign-in failed ({code}): {str(r)[:200]}")
        self.token = r["access_token"]
        days = int(r.get("refresh_expires_in", 0)) // 86400
        state["tiktok_token"] = {"checked": iso(now_utc()), "refresh_days_left": days,
                                 "rotated": r.get("refresh_token") not in (None, self.refresh)}

    def call(self, path, body):
        return http("POST", self.API + path, body, {"Authorization": "Bearer " + self.token})

    def upload(self, init_path, body, path):
        size = os.path.getsize(path)
        chunk = size if size <= 64 * 1048576 else 10 * 1048576
        count = max(1, size // chunk)
        body["source_info"] = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
        code, r = self.call(init_path, body)
        err = (r.get("error") or {}) if isinstance(r, dict) else {}
        if code != 200 or err.get("code", "ok") != "ok":
            return None, err.get("code") or str(code), err.get("message", str(r)[:200])
        pid, url = r["data"]["publish_id"], r["data"]["upload_url"]
        with open(path, "rb") as f:
            for i in range(count):
                start = i * chunk
                end = size - 1 if i == count - 1 else start + chunk - 1
                f.seek(start)
                data = f.read(end - start + 1)
                c, rr = http("PUT", url, raw=data, headers={
                    "Content-Type": "video/mp4", "Content-Length": str(len(data)),
                    "Content-Range": f"bytes {start}-{end}/{size}"}, timeout=600)
                if c not in (200, 201, 206):
                    return None, f"upload {c}", str(rr)[:200]
        return pid, "", ""

    def publish(self, it, title, caption, cfg, state, path):
        self.auth(state)
        net = cfg["networks"]["tiktok"]
        code, ci = self.call("/v2/post/publish/creator_info/query/", {})
        opts = (ci.get("data") or {}).get("privacy_level_options", []) if isinstance(ci, dict) else []
        privacy = net.get("privacy", "PUBLIC_TO_EVERYONE")
        if opts and privacy not in opts:
            privacy = "SELF_ONLY" if "SELF_ONLY" in opts else opts[0]
        maxsec = (ci.get("data") or {}).get("max_video_post_duration_sec") if isinstance(ci, dict) else None
        if maxsec and it.get("sec") and it["sec"] > maxsec:
            return {"status": "failed", "note": f"video is {it['sec']} s, account allows {maxsec} s"}
        body = {"post_info": {
            "title": caption, "privacy_level": privacy,
            "disable_duet": False, "disable_comment": False, "disable_stitch": False,
            "video_cover_timestamp_ms": 1000,
            "brand_organic_toggle": bool(net.get("brand_organic", True)),
            "is_aigc": bool(it.get("ai_people"))}}
        pid, ecode, emsg = self.upload("/v2/post/publish/video/init/", body, path)
        if pid:
            st = self.wait(pid)
            note = "posted" if privacy == "PUBLIC_TO_EVERYONE" else f"posted as {privacy}: make it public in the TikTok app"
            return {"status": "posted" if st in ("PUBLISH_COMPLETE", "PROCESSING_UPLOAD", "PROCESSING_DOWNLOAD") else "failed",
                    "note": f"{note} ({st})", "ref": pid, "privacy": privacy}
        if "unaudited" in ecode or "privacy" in ecode or "scope" in ecode:
            pid, e2, m2 = self.upload("/v2/post/publish/inbox/video/init/", {}, path)
            if pid:
                return {"status": "draft", "ref": pid,
                        "note": "sent to the TikTok app inbox as a draft (app not approved for direct posting yet): open TikTok, tap the notification, paste the caption, post"}
            return {"status": "failed", "note": f"{ecode}: {emsg}; draft upload also failed: {e2} {m2}"}
        return {"status": "failed", "note": f"{ecode}: {emsg}"}

    def wait(self, pid):
        import time
        st = "PROCESSING_UPLOAD"
        for _ in range(24):
            time.sleep(5)
            c, r = self.call("/v2/post/publish/status/fetch/", {"publish_id": pid})
            st = ((r or {}).get("data") or {}).get("status", st) if isinstance(r, dict) else st
            if st in ("PUBLISH_COMPLETE", "FAILED", "SEND_TO_USER_INBOX"):
                break
        return st


class Buffer:
    def __init__(self):
        self.key = os.environ.get("BUFFER_API_KEY")
        self.channels = None

    def q(self, query, variables=None):
        c, r = http("POST", "https://api.buffer.com", {"query": query, "variables": variables or {}},
                    {"Authorization": "Bearer " + self.key})
        if c != 200 or not isinstance(r, dict) or r.get("errors"):
            raise RuntimeError(f"Buffer error {c}: {str(r)[:200]}")
        return r["data"]

    def channel(self, service, account):
        if not self.key:
            return None
        if self.channels is None:
            try:
                org = self.q("query { account { organizations { id } } }")["account"]["organizations"][0]["id"]
                self.channels = self.q('query { channels(input: { organizationId: %s }) { id name displayName service } }' % json.dumps(org))["channels"]
            except Exception as e:  # noqa: BLE001
                log(f"Buffer not reachable: {e}")
                self.channels = []
        acc = (account or "").lower().lstrip("@")
        for ch in self.channels:
            if ch["service"].lower() == service and acc and acc in (ch["name"] + " " + (ch.get("displayName") or "")).lower():
                return ch
        return None

    def book(self, ch, it, title, caption, when):
        meta = {}
        svc = ch["service"].lower()
        if svc == "tiktok":
            meta = {"tiktok": {"title": title[:80]}}
        elif svc == "youtube":
            meta = {"youtube": {"title": (title + " #Shorts")[:100], "categoryId": "28", "type": "short", "privacy": "public", "madeForKids": False}}
        elif svc == "instagram":
            meta = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
        inp = {"channelId": ch["id"], "schedulingType": "automatic", "mode": "customScheduled",
               "dueAt": when.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "text": caption,
               "assets": [{"video": {"url": it["url"]}}], "metadata": meta}
        m = "mutation($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"
        r = self.q(m, {"input": inp})["createPost"]
        if r.get("post"):
            return {"status": "booked", "ref": r["post"]["id"], "note": "scheduled in Buffer"}
        return {"status": "failed", "note": "Buffer: " + str(r.get("message"))}


def issue(it, net, label, title, caption, when):
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        return {"status": "failed", "note": "no GitHub token for the reminder"}
    body = (f"**Post this on {label} now** (slot {when}).\n\n"
            f"1. Video: {it['url']}\n2. Title: `{title}`\n3. Caption (copy all):\n\n```\n{caption}\n```\n\n"
            + ("4. Turn on **AI-generated content** (AI people in this video).\n" if it.get("ai_people") else "")
            + "\nClose this issue once it is up. Automatic posting starts once TikTok API keys or a Buffer channel are added (see watch/README.md).")
    c, r = http("POST", f"https://api.github.com/repos/{REPO}/issues",
                {"title": f"{label}: post today – {title}", "body": body, "labels": ["social-autopilot"]},
                {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"})
    if c == 201:
        return {"status": "reminder", "ref": r.get("html_url"), "note": "GitHub issue opened (you get an email)"}
    return {"status": "failed", "note": f"could not open reminder issue ({c})"}


def run_due(state, cfg, seo):
    now = now_utc()
    tt, buf = TikTok(), Buffer()
    for net in NETS:
        ncfg = cfg["networks"].get(net, {})
        if not ncfg.get("enabled"):
            continue
        via = ncfg.get("via", "auto")
        ch = buf.channel(net, ncfg.get("account")) if via in ("auto", "buffer") else None
        if via == "auto":
            via = "api" if (net == "tiktok" and tt.ready()) else ("buffer" if ch else "reminder")
        state.setdefault("mode", {})[net] = via
        slots = state["slots"].get(net, {})
        for k in sorted(slots):
            s = slots[k]
            t = parse(k)
            if s["status"] != "planned":
                continue
            due = t <= now < t + dt.timedelta(hours=6)
            if POST_NOW and not due and t > now:
                due = True
            if t + dt.timedelta(hours=6) <= now:
                s.update(status="missed", note="the run did not happen in time")
                continue
            it = state["items"][s["item"]]
            title, caption = text_for(it, s.get("use", 1), seo)
            s["title"] = title
            if via == "buffer" and t < now + dt.timedelta(days=7) and t > now + dt.timedelta(minutes=20):
                res = {"status": "booked", "note": "dry run"} if DRY else buf.book(ch, it, title, caption, t)
            elif due and via == "api":
                if DRY:
                    res = {"status": "posted", "note": "dry run"}
                else:
                    with tempfile.TemporaryDirectory() as tmp:
                        p = os.path.join(tmp, "v.mp4")
                        if it["source"] == "folder":
                            p = os.path.join(W, it["path"])
                        else:
                            fetch(it["url"], p)
                        try:
                            res = tt.publish(it, title, caption, cfg, state, p)
                        except Exception as e:  # noqa: BLE001
                            res = {"status": "failed", "note": str(e)[:300]}
            elif due and via == "reminder":
                res = {"status": "reminder", "note": "dry run"} if DRY else issue(it, net, ncfg.get("label", net), title, caption, k)
            else:
                continue
            res["at"] = iso(now)
            s.update(res)
            log(f"{net} {k}: {res['status']} {it['name']} – {res.get('note', '')}")
            if POST_NOW:
                return


# ---------------------------------------------------------------- dashboard

def esc(x):
    return html.escape(str(x if x is not None else ""))


def dashboard(state, cfg):
    tz = ZoneInfo(cfg["timezone"])
    now = now_utc()
    items = state["items"]
    rows, hist = [], []
    for net, slots in state.get("slots", {}).items():
        for k, s in slots.items():
            it = items.get(s["item"], {})
            r = {"net": net, "t": parse(k), "s": s, "it": it}
            (rows if s["status"] in ("planned", "booked") and parse(k) >= now - dt.timedelta(hours=6) else hist).append(r)
    rows.sort(key=lambda r: r["t"])
    hist.sort(key=lambda r: r["t"], reverse=True)
    rejected = [i for i in items.values() if i.get("rejected") and not i.get("gone")]
    pool = [i for i in items.values() if not i.get("rejected") and not i.get("gone")]
    month = now.astimezone(tz).strftime("%Y-%m")
    posted_m = sum(1 for r in hist if r["s"]["status"] in ("posted", "draft", "reminder", "booked") and r["t"].astimezone(tz).strftime("%Y-%m") == month)
    mode = state.get("mode", {})
    mode_txt = {"api": "Posting automatically (TikTok API)", "buffer": "Posting automatically (via Buffer)",
                "reminder": "Reminder mode: you get an email with video + caption at each slot"}
    color = {"planned": "#0b5d63", "booked": "#0b5d63", "posted": "#15803d", "draft": "#b45309", "reminder": "#b45309", "failed": "#b91c1c", "missed": "#6b7280", "skipped": "#6b7280"}
    upload = f"https://github.com/{REPO}/upload/{BRANCH}/watch/"

    def card(r, big=False):
        it, s = r["it"], r["s"]
        lt = r["t"].astimezone(tz)
        th = f'<img src="{esc(RAW + it["thumb"])}" alt="" loading="lazy">' if it.get("thumb") else '<div class="ph"></div>'
        cap = esc(s.get("title") or it.get("title"))
        return (f'<article class="card">{th}<div><div class="when">{lt:%a %d %b · %H:%M}</div>'
                f'<b>{cap}</b><div class="meta"><span class="pill">{esc(r["net"])}</span>'
                f'<span class="pill">{esc(it.get("app", ""))} · {esc(it.get("lang", ""))}</span>'
                f'<span class="st" style="--c:{color.get(s["status"], "#555")}">{esc(s["status"])}</span>'
                + ('<span class="pill ai">AI people</span>' if it.get("ai_people") else "") + "</div>"
                + (f'<p class="note">{esc(s.get("note", ""))}</p>' if s.get("note") else "")
                + (f'<details><summary>Caption</summary><pre>{esc(it.get("caption", ""))}</pre></details>' if big else "")
                + "</div></article>")

    nxt = rows[0] if rows else None
    tiles = [("Next post", f'{nxt["t"].astimezone(tz):%a %d %b %H:%M}' if nxt else "—"),
             ("Planned (14 days)", len(rows)), ("Done this month", posted_m),
             ("Videos in library", len(pool)), ("Rejected", len(rejected))]
    css = """:root{color-scheme:light dark;--bg:light-dark(#f4f6f7,#0d1416);--pn:light-dark(#fff,#132024);--ink:light-dark(#14161a,#e6ecec);--mut:light-dark(#5b636b,#9aa7aa);--rule:light-dark(#dfe3e6,#24323a);--ac:#0b5d63}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif}
header{background:var(--ac);color:#fff;padding:20px 16px}header>div,main{max-width:1240px;margin:auto}
h1{font:600 28px/1.1 Inter,system-ui;margin:0 0 6px}header p{margin:2px 0;opacity:.9}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:14px}
.tile{background:rgba(255,255,255,.12);border-radius:8px;padding:10px 12px}.tile b{display:block;font-size:22px}.tile span{font-size:13px;opacity:.85}
main{padding:16px}section{background:var(--pn);border:1px solid var(--rule);border-radius:10px;padding:14px;margin-bottom:16px}
h2{font-size:18px;margin:0 0 10px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.card{display:grid;grid-template-columns:72px minmax(0,1fr);gap:10px;border:1px solid var(--rule);border-radius:8px;padding:8px}
.card img,.ph{width:72px;height:128px;object-fit:cover;border-radius:6px;background:var(--rule)}
.when{font-weight:600;color:var(--ac)}:root .when{color:light-dark(#0b5d63,#5fc3c9)}
.meta{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.pill,.st{font-size:12px;border:1px solid var(--rule);border-radius:10px;padding:0 7px}
.st{background:var(--c);color:#fff;border-color:var(--c)}.ai{border-color:#c2410c}
.note{font-size:13px;color:var(--mut);margin:4px 0 0}pre{white-space:pre-wrap;font:13px/1.45 Inter,sans-serif}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:6px;border-bottom:1px solid var(--rule)}
.btn{display:inline-block;background:var(--ac);color:#fff;padding:10px 14px;border-radius:6px;text-decoration:none;margin:4px 6px 4px 0;font-weight:600}
.mut{color:var(--mut);font-size:13px}"""
    h = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Social autopilot</title><style>{css}</style></head><body><header><div>'
         f'<h1>Social autopilot · {esc(cfg["networks"]["tiktok"].get("label", "TikTok"))}</h1>'
         f'<p>Posts {esc(", ".join(cfg["slots"]["days"]))} at {esc(cfg["slots"]["time"])} {esc(cfg["timezone"])}. '
         + " · ".join(f'{esc(n)}: {esc(mode_txt.get(m, m))}' for n, m in mode.items())
         + f'</p><p class="mut" style="color:#fff">Updated {now.astimezone(tz):%a %d %b %Y %H:%M}</p><div class="tiles">'
         + "".join(f'<div class="tile"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for k, v in tiles)
         + "</div></div></header><main>"]
    h.append('<section><h2>Add videos</h2>'
             f'<a class="btn" href="{upload}9x16">Upload to 9x16 (all networks)</a>'
             f'<a class="btn" href="{upload}tiktok">Upload to TikTok only</a>'
             f'<a class="btn" href="{upload}youtube">YouTube only</a><a class="btn" href="{upload}instagram">Instagram only</a>'
             '<p class="mut">Vertical 9:16 only, up to 25 MB per file in the browser. Optional: add a .txt with the same name (line 1 = title, rest = caption) to write your own text; otherwise SEO text is written for you. New videos go before library videos.</p></section>')
    if tt_warn := state.get("tiktok_token", {}):
        if tt_warn.get("refresh_days_left", 999) < 30:
            h.append(f'<section><h2>Action needed</h2><p>TikTok sign-in expires in {tt_warn["refresh_days_left"]} days: run watch/engine/tiktok_auth.py again and update the secret.</p></section>')
    h.append('<section><h2>Coming up</h2><div class="grid">' + ("".join(card(r, True) for r in rows) or "<p>Nothing planned.</p>") + "</div></section>")
    h.append('<section><h2>History</h2><div class="grid">' + ("".join(card(r) for r in hist[:40]) or '<p class="mut">No posts yet.</p>') + "</div></section>")
    if rejected:
        h.append("<section><h2>Rejected videos</h2><table><tr><th>File</th><th>Why</th></tr>"
                 + "".join(f'<tr><td>{esc(i["path"])}</td><td>{esc(i["rejected"])}</td></tr>' for i in rejected) + "</table></section>")
    lib = sorted(pool, key=lambda i: (i["source"] != "folder", i.get("name", "")))
    h.append("<section><h2>Library</h2><table><tr><th>Video</th><th>App</th><th>Length</th><th>From</th></tr>"
             + "".join(f'<tr><td>{esc(i["name"])}</td><td>{esc(i.get("app"))} {esc(i.get("lang"))}</td><td>{esc(str(i["sec"]) + " s" if i.get("sec") else "")}</td><td>{esc(i["source"])}</td></tr>' for i in lib)
             + "</table></section>")
    h.append('<section><h2>Last run</h2><pre>' + esc("\n".join(LOG[-40:]) or "nothing to do") + "</pre></section></main></body></html>")
    with open(os.path.join(W, "dashboard.html"), "w", encoding="utf-8") as f:
        f.write("".join(h))


def main():
    cfg, seo = rj("config.json", {}), rj("seo.json", {})
    state = rj("state.json", {"items": {}, "slots": {}})
    scan(state, cfg, seo)
    plan(state, cfg)
    for net, slots in state.get("slots", {}).items():
        for s in slots.values():
            if s["status"] in ("planned", "booked"):
                ensure_thumb(state["items"][s["item"]])
    run_due(state, cfg, seo)
    state["last_run"] = iso(now_utc())
    state["log"] = (state.get("log", []) + [f"{state['last_run']} {m}" for m in LOG])[-200:]
    wj("state.json", state)
    dashboard(state, cfg)
    if any(s.get("status") == "failed" and s.get("at") == state["last_run"] for sl in state["slots"].values() for s in sl.values()):
        sys.exit(2)


if __name__ == "__main__":
    main()
