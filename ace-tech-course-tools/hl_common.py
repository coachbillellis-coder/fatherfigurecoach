"""Shared helpers for talking to the HighLevel (LeadConnector) API with curl.

Set HL_TOKEN to a Private Integration token (never commit it). In an environment whose network proxy injects the
credential for you, leave HL_TOKEN unset.
"""
import json, os, subprocess

LOCATION_ID = os.environ.get("HL_LOCATION_ID", "")      # the sub-account's Location ID
BASE = "https://services.leadconnectorhq.com"


def _auth():
    t = os.environ.get("HL_TOKEN")
    return ["-H", f"Authorization: Bearer {t}"] if t else []


def call(method, path, body=None, version="v3"):
    """JSON call to a /courses/... endpoint (Version header must be 'v3'). Returns (http_status, response_text)."""
    cmd = ["curl", "-sS", "-m", "90", "-X", method, "-w", "\n%{http_code}", "-H", f"Version: {version}",
           "-H", "Accept: application/json", "-H", "Content-Type: application/json"] + _auth()
    if body is not None: cmd += ["-d", "@-"]
    cmd.append(f"{BASE}{path}?locationId={LOCATION_ID}")
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    out, code = r.stdout.rsplit("\n", 1)
    return int(code), out


def upload_image(path, name):
    """Upload an image to the sub-account media library. Returns its public URL."""
    cmd = ["curl", "-sS", "-m", "90", "-X", "POST", "-H", "Version: 2021-07-28", "-H", "Accept: application/json"] + _auth() + [
        "-F", f"file=@{path};type=image/png", "-F", f"name={name}", "-F", "hosted=false",
        f"{BASE}/medias/upload-file?altType=location&altId={LOCATION_ID}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(r.stdout)["url"]
