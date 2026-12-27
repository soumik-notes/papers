"""Fetches the new papers of a few arXiv fields once a day and writes them down as plain JSON.

list.json         when it was last checked, and which days there are
days/<day>.json   the papers announced that day

One request a day. Only titles, authors, abstracts and fields are kept; papers themselves stay at arXiv.
"""
import datetime
import html
import json
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

FIELDS = ["cond-mat.mes-hall", "cond-mat.supr-con", "cond-mat.mtrl-sci", "cond-mat.str-el", "quant-ph"]
FEED = "https://rss.arxiv.org/rss/" + "+".join(FIELDS)
KEEP = 120  # days: every day since the archive (folder archive) was made stays, so nobody misses a paper
HERE = pathlib.Path(__file__).resolve().parent
ID = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})")
KIND = "{http://arxiv.org/schemas/atom}announce_type"
AUTHORS = "{http://purl.org/dc/elements/1.1/}creator"


ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307",
           "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "k": "\u0328", "r": "\u030a", "d": "\u0323", "b": "\u0331"}
LETTERS = {"o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å", "i": "ı", "j": "ȷ",
           "dh": "ð", "DH": "Ð", "th": "þ", "TH": "Þ", "dj": "đ", "DJ": "Đ"}
ACCENT = re.compile(r"""\\(?:(['`^"~=.])\s*|([uvHckrdb])(?:\s+|(?=\{)))(?:\{\s*(\\?[A-Za-z])\s*\}|(\\[ij])(?![A-Za-z])\s*|([A-Za-z]))""")
LETTER = re.compile(r"\\(" + "|".join(sorted(LETTERS, key=len, reverse=True)) + r")(?:\{\}|\s+|(?![A-Za-z]))")


def letters(text):
    """LaTeX accents and special letters as real letters: Nicol\\'as becomes Nicolás."""
    def accent(m):
        letter = (m[3] or m[4] or m[5]).lstrip("\\")  # \\i and \\j are the letters without their dot
        return unicodedata.normalize("NFC", letter + ACCENTS[m[1] or m[2]])

    text = LETTER.sub(lambda m: LETTERS[m[1]], ACCENT.sub(accent, text))
    text = re.sub(r"\\([&%#_])", r"\1", text)
    return re.sub(r"(\\[A-Za-z]+)?\{(\w)\}", lambda m: m[0] if m[1] else m[2], text)  # {ł} to ł, but not in \\cite{x}


def tidy(text):
    """One line of plain text. Formulas between dollar signs stay as they are."""
    text = re.sub(r"\\\((.+?)\\\)", r"$\1$", html.unescape(text or ""), flags=re.S)  # the other way to write a formula
    parts = re.split(r"(\$[^$]*\$)", text)
    return " ".join("".join(p if n % 2 else letters(p) for n, p in enumerate(parts)).split())


def people(text):
    """'A. One, B. Two (Some University, Town), C. Three' as a list; what is in brackets are places, not people."""
    text = tidy(text)
    while (shorter := re.sub(r"\s*\([^()]*\)", "", text)) != text:
        text = shorter
    return [n for n in (p.strip() for p in text.split(",")) if n]


def read(feed):
    """(day, papers) of a feed. New papers and those new in one of the fields, not corrected versions of old ones."""
    channel = ET.fromstring(feed).find("channel")
    day = datetime.datetime.strptime(channel.findtext("pubDate"), "%a, %d %b %Y %H:%M:%S %z").date().isoformat()
    papers, seen = [], set()
    for item in channel.iter("item"):
        if item.findtext(KIND) not in ("new", "cross"):
            continue
        number = re.sub(r"v\d+$", "", (item.findtext("link") or "").split("/abs/")[-1])
        title = tidy(item.findtext("title"))
        abstract = tidy(item.findtext("description")).partition("Abstract:")[2].strip()
        if not ID.fullmatch(number) or not title or not abstract:
            raise ValueError(f"Cannot read an entry of the feed: {number[:40]!r}")
        if number not in seen:
            seen.add(number)
            papers.append({"id": number, "title": title, "authors": people(item.findtext(AUTHORS)), "abstract": abstract,
                           "fields": [c.text for c in item.findall("category") if c.text]})
    return day, papers


def ask(url=FEED, tries=4, wait=40):
    for n in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "daily-paper-list/1.0"})
            with urllib.request.urlopen(request, timeout=60) as r:
                return r.read()
        except OSError as e:
            if n == tries - 1:
                raise
            print(f"arXiv did not answer ({e}), trying again", flush=True)
            time.sleep(wait * (n + 1))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")


def update(folder, feed, now):
    """Adds the day of the feed to the folder. On days without new papers only the time of the check changes."""
    day, papers = read(feed)
    if papers:
        write(folder / "days" / f"{day}.json", {"v": 1, "day": day, "papers": papers})
    oldest = (now.date() - datetime.timedelta(days=KEEP)).isoformat()
    days = []
    for p in sorted((folder / "days").glob("*.json"), reverse=True):
        if p.stem < oldest:
            p.unlink()
        else:
            days.append({"day": p.stem, "papers": len(json.loads(p.read_text("utf-8"))["papers"])})
    write(folder / "list.json", {"v": 1, "checked": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "fields": FIELDS, "days": days})
    return day, len(papers)


def just_done(folder, now, hours=2):
    """Whether the feed was read a moment ago. The date alone is no guide: arXiv renews the feed at about 05:00 UTC, so a run before that still finds the papers of the day before."""
    try:
        last = datetime.datetime.strptime(json.loads((folder / "list.json").read_text("utf-8"))["checked"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        return datetime.timedelta(0) <= now - last < datetime.timedelta(hours=hours)
    except (OSError, ValueError, KeyError):
        return False


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    if just_done(HERE, now) and not os.environ.get("AGAIN"):
        return print("Read a moment ago")
    day, n = update(HERE, ask(), now)
    print(f"{n} papers announced on {day}" if n else "No new papers today")


if __name__ == "__main__":
    sys.exit(main())
