"""回帰試験用: urllib の通信を fixtures/web のファイルに差し替える。未登録URLは失敗させる(実通信はしない)。"""
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "web")
FILES = {
    "https://api.pota.app/program/parks/JP": "parks.json",
    "https://maps.gsi.go.jp/js/muni.js": "muni.js",
    "https://geolonia.github.io/japanese-addresses/api/ja.json": "ja.json",
    "https://www.jarl.org/Japanese/A_Shiryo/A-2_jcc-jcg/jcc-list.txt": "jcc-list.txt",
    "https://www.jarl.org/Japanese/A_Shiryo/A-2_jcc-jcg/jcg-list.txt": "jcg-list.txt",
    "https://www.jarl.org/Japanese/A_Shiryo/A-2_jcc-jcg/ku-list.txt": "ku-list.txt",
    "https://www.jarl.org/Japanese/5_Nyukai/noqsl.html": "noqsl.html",
}


def _read(name):
    with open(os.path.join(WEB, name), "rb") as f:
        return f.read()


def urlopen(req, *args, **kwargs):
    url = req if isinstance(req, str) else req.full_url
    if url in FILES:
        return io.BytesIO(_read(FILES[url]))
    if url.startswith("https://mreversegeocoder.gsi.go.jp/"):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        cd = json.loads(_read("revgeo.json")).get(f"{q['lat'][0]},{q['lon'][0]}")
        return io.BytesIO(json.dumps({"results": {"muniCd": cd}} if cd else {}).encode())
    raise urllib.error.URLError(f"回帰試験では未登録のURL: {url}")


urllib.request.urlopen = urlopen
