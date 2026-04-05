import requests
import feedparser
import urllib.parse

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.8",
}

query = '"سمة" site:alriyadh.com when:7d'
encoded = urllib.parse.quote(query)
url = f"https://news.google.com/rss/search?q={encoded}&hl=ar&gl=SA&ceid=SA:ar"

print("URL:", url)

resp = requests.get(url, headers=headers, timeout=20)
print("STATUS:", resp.status_code)
print("CONTENT-TYPE:", resp.headers.get("Content-Type"))
print("TEXT PREVIEW:")
print(resp.text[:500])

feed = feedparser.parse(resp.content)
print("BOZO:", getattr(feed, "bozo", None))
print("ENTRIES:", len(feed.entries))
if feed.entries:
    print("FIRST TITLE:", feed.entries[0].get("title"))