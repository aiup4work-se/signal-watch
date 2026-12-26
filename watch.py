"""Saves the newest public posts of each channel in channels.txt, and every change made to them later."""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

KEEP_DAYS = 40
PAGES = 6               # about 20 posts each, only read when posts were missed
VOID = {"br", "img", "input", "hr", "meta", "link", "source", "wbr", "area", "col", "embed", "track"}


class Page(HTMLParser):
    """The posts on one page of t.me/s/channel. present: every post number seen, also of pictures in an album."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.posts, self.present = [], set()
        self.stack, self.post = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        names = (a.get("class") or "").split()
        inside = self.stack[-1][1] if self.stack else None
        if a.get("data-post") and "tgme_widget_message" in names:
            number = int(a["data-post"].rsplit("/", 1)[1])
            self.post = {"id": number, "text": "", "edited": False, "reply": None, "posted": None, "service": "service_message" in names}
            self.posts.append(self.post)
            self.present.add(number)
            inside = "post"
        elif self.post is not None:
            if "tgme_widget_message_reply" in names:
                inside = "reply"
                found = re.search(r"/(\d+)(?:\?|$)", a.get("href") or "")
                self.post["reply"] = int(found[1]) if found else None
            elif inside == "post" and "tgme_widget_message_text" in names:
                inside = "text"
            elif inside == "post" and "tgme_widget_message_meta" in names:
                inside = "meta"
            elif tag == "a" and "tgme_widget_message_photo_wrap" in names and (found := re.search(r"/(\d+)(?:\?|$)", a.get("href") or "")):
                self.present.add(int(found[1]))
            if tag == "time" and inside == "meta" and a.get("datetime"):
                self.post["posted"] = datetime.fromisoformat(a["datetime"]).timestamp()
            if tag == "br" and inside == "text":
                self.post["text"] += "\n"
        if tag not in VOID:
            self.stack.append((tag, inside))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if not any(inside for _, inside in self.stack):
            self.post = None

    def handle_data(self, data):
        inside = self.stack[-1][1] if self.stack else None
        if self.post is None:
            return
        if inside == "text":
            self.post["text"] += data
        elif inside == "meta" and "edited" in data.lower():
            self.post["edited"] = True


def read_page(html):
    page = Page()
    page.feed(html)
    page.posts = [p for p in page.posts if p["posted"] and not p["service"]]
    for p in page.posts:
        p["text"] = p["text"].strip()
    return page


def download(channel, before=None):
    url = f"https://t.me/s/{channel}" + (f"?before={before}" if before else "")
    for wait in (3, 8, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (signal-watch)"}), timeout=20) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError):
            if wait is None:
                raise
            time.sleep(wait)


def plain(text):
    return re.sub(r"[\s\ufe0f\u200b-\u200d]+", "", text)


def update(saved, pages, now):
    """Adds new posts, new versions of known ones, and marks the ones that are gone."""
    for page in pages:
        for p in page.posts:
            old = saved.get(str(p["id"]))
            version = {"text": p["text"], "seen": round(now), "edited": p["edited"]}
            if old is None:
                saved[str(p["id"])] = {"posted": p["posted"], "reply": p["reply"], "versions": [version]}
            else:
                old.pop("gone", None)
                if plain(old["versions"][-1]["text"]) != plain(p["text"]):
                    old["versions"].append(version)
    present = set().union(*(page.present for page in pages))
    if present:                                    # an empty page says nothing about what was deleted
        for number, old in saved.items():
            if int(number) >= min(present) and int(number) not in present and "gone" not in old:
                old["gone"] = round(now)
    for number in [n for n, p in saved.items() if p["posted"] < now - KEEP_DAYS * 86400]:
        del saved[number]
    return saved


def watch(channel, folder, now, get=download):
    path = folder / f"{channel.lower()}.json"
    saved = json.loads(path.read_text("utf-8")) if path.exists() else {}
    last = max(map(int, saved), default=None)
    pages = [read_page(get(channel))]
    if not pages[0].present:
        return "This channel has no public page"
    while last and min(pages[-1].present) > last + 1 and len(pages) < PAGES:
        older = read_page(get(channel, min(pages[-1].present)))
        if not older.present:
            break
        pages.append(older)
    update(saved, pages, now)
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=0), "utf-8")
    return ""


def main(folder=Path("posts"), get=download):
    folder.mkdir(exist_ok=True)
    names = [m[1] for line in Path("channels.txt").read_text("utf-8").splitlines() if (m := re.fullmatch(r"\s*(?:https?://)?(?:t\.me/(?:s/)?|@)?([A-Za-z]\w{3,31})/?\s*", line))]
    state = {}
    for name in dict.fromkeys(names):
        try:
            state[name.lower()] = watch(name, folder, time.time(), get)
        except Exception as err:
            state[name.lower()] = f"Could not be read ({type(err).__name__})"
        print(f"{name}: {state[name.lower()] or 'saved'}")
    (folder / "status.json").write_text(json.dumps({"at": round(time.time()), "channels": state}, indent=1), "utf-8")
    return 0 if any(not v for v in state.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
