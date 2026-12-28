"""One-time TikTok sign-in for the watch-folder autopilot. Run on your own PC:

    python tiktok_auth.py CLIENT_KEY CLIENT_SECRET https://lazyreader.thestreamic.in/

It opens TikTok in your browser. Sign in as Vista One and allow access. The browser
then lands on the redirect page; copy the whole address from the address bar and
paste it here. The script prints the refresh token: put it in the GitHub secret
TIKTOK_REFRESH_TOKEN. Never paste it into an issue, a commit or a chat.
"""
import json
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser

key, secret, redirect = sys.argv[1], sys.argv[2], sys.argv[3]
state = secrets.token_urlsafe(16)
url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
    "client_key": key, "scope": "user.info.basic,video.publish,video.upload",
    "response_type": "code", "redirect_uri": redirect, "state": state})
print("Opening:", url)
webbrowser.open(url)
back = input("Paste the full address you landed on: ").strip()
q = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)
if q.get("state", [""])[0] != state:
    sys.exit("That address is not from this sign-in. Run again.")
data = urllib.parse.urlencode({"client_key": key, "client_secret": secret, "code": q["code"][0],
                               "grant_type": "authorization_code", "redirect_uri": redirect}).encode()
req = urllib.request.Request("https://open.tiktokapis.com/v2/oauth/token/", data=data,
                             headers={"Content-Type": "application/x-www-form-urlencoded"})
r = json.load(urllib.request.urlopen(req))
if "refresh_token" not in r:
    sys.exit(f"TikTok said: {r}")
print("\nTIKTOK_REFRESH_TOKEN =", r["refresh_token"])
print("Valid for", int(r.get("refresh_expires_in", 0)) // 86400, "days. Scopes:", r.get("scope"))
