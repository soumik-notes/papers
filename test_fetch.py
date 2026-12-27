import datetime
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fetch

ITEM = """<item><title>{title}</title><link>https://arxiv.org/abs/{id}</link><description>arXiv:{id}v1 Announce Type: {kind} 
Abstract: We show $a &lt; b$.
  It works.</description><category>quant-ph</category><category>cond-mat.mes-hall</category>
<arxiv:announce_type>{kind}</arxiv:announce_type><dc:creator>{people}</dc:creator></item>"""


def feed(*items, date="Fri, 25 Dec 2026 00:00:00 -0500"):
    full = [{"title": "A title", "kind": "new", "people": "A. One, B. Two", **i} for i in items]
    return ("<?xml version='1.0'?><rss xmlns:arxiv='http://arxiv.org/schemas/atom' xmlns:dc='http://purl.org/dc/elements/1.1/' version='2.0'><channel>"
            f"<pubDate>{date}</pubDate>" + "".join(ITEM.format(**i) for i in full) + "</channel></rss>").encode()


def at(text):
    return datetime.datetime.fromisoformat(text + "+00:00")


class Test(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())

    def index(self):
        return json.loads((self.dir / "list.json").read_text("utf-8"))

    def test_reads_new_papers_and_not_corrections(self):
        day, papers = fetch.read(feed({"id": "2612.00001", "title": "Dots &amp; \n wires"}, {"id": "2612.00002", "kind": "cross"},
                                      {"id": "2601.00003", "kind": "replace"}, {"id": "2601.00004", "kind": "replace-cross"}, {"id": "2612.00001"}))
        self.assertEqual((day, [p["id"] for p in papers]), ("2026-12-25", ["2612.00001", "2612.00002"]))
        self.assertEqual(papers[0], {"id": "2612.00001", "title": "Dots & wires", "authors": ["A. One", "B. Two"], "abstract": "We show $a < b$. It works.",
                                     "fields": ["quant-ph", "cond-mat.mes-hall"]})

    def test_places_are_no_people(self):
        self.assertEqual(fetch.people("A. One (1), B. Two (2 and 3) ((1) Institute (IIT), Town, (2) Lab), C. Three"), ["A. One", "B. Two", "C. Three"])

    def test_accents_become_letters_and_formulas_stay(self):
        for tex, plain in ((r"Nicol\'as", "Nicolás"), (r"D\'aire", "Dáire"), (r"Fran\c{c}ois", "François"), (r"\v{S}imon \v Cech", "Šimon Čech"), (r"{\L}ukasz", "Łukasz"),
                           (r"Mart\'{\i}n", "Martín"), (r"Mart\'\i n", "Martín"), (r'J\"org M{\"u}ller', "Jörg Müller"), (r"S{\o}ren \O rsted", "Søren Ørsted"), (r"\AA ngstr\"om", "Ångström"),
                           (r"Erd\H{o}s", "Erdős"), (r"moir\'e at 5\% \& more", "moiré at 5% & more"), (r"$\'e \alpha$ in $\mathcal{PT}$", r"$\'e \alpha$ in $\mathcal{PT}$"),
                           (r"\textit{ab initio}, \cite{x}", r"\textit{ab initio}, \cite{x}"), (r"a \(\pi\)-junction", r"a $\pi$-junction"), ("O'Neil", "O'Neil")):
            self.assertEqual(fetch.tidy(tex), plain)

    def test_a_feed_it_does_not_understand_changes_nothing(self):
        fetch.update(self.dir, feed({"id": "2612.00001"}), at("2026-12-25T05:40:00"))
        before = {p: p.read_bytes() for p in self.dir.rglob("*.json")}
        for bad in (b"<html>busy</html>", b"", feed({"id": "../../x"}), feed({"id": "2612.00002", "title": " "})):
            with self.assertRaises(Exception):
                fetch.update(self.dir, bad, at("2026-12-26T05:40:00"))
        self.assertEqual({p: p.read_bytes() for p in self.dir.rglob("*.json")}, before)

    def test_days_without_papers_and_old_days(self):
        fetch.update(self.dir, feed({"id": "2612.00001"}, date="Thu, 27 Aug 2026 00:00:00 -0400"), at("2026-08-27T05:40:00"))
        fetch.update(self.dir, feed({"id": "2612.00002"}, {"id": "2612.00003"}), at("2026-12-22T05:40:00"))
        self.assertEqual(self.index()["days"], [{"day": "2026-12-25", "papers": 2}, {"day": "2026-08-27", "papers": 1}])
        fetch.update(self.dir, feed(date="Sat, 26 Dec 2026 00:00:00 -0500"), at("2026-12-26T05:40:00"))
        self.assertEqual((self.index()["checked"], self.index()["days"]), ("2026-12-26T05:40:00Z", [{"day": "2026-12-25", "papers": 2}]))
        self.assertEqual([p.name for p in (self.dir / "days").iterdir()], ["2026-12-25.json"])

    def test_an_early_run_does_not_cost_a_day(self):
        """arXiv renews the feed at about 05:00 UTC. A run at 03:00 finds the papers of the day before; the one at 05:37 has to ask again."""
        self.assertFalse(fetch.just_done(self.dir, at("2026-12-25T09:23:00")))
        fetch.update(self.dir, feed({"id": "2612.00001"}, date="Thu, 24 Dec 2026 00:00:00 -0500"), at("2026-12-25T03:00:00"))
        self.assertTrue(fetch.just_done(self.dir, at("2026-12-25T03:20:00")))
        self.assertFalse(fetch.just_done(self.dir, at("2026-12-25T05:37:00")))
        fetch.update(self.dir, feed({"id": "2612.00002"}), at("2026-12-25T05:37:00"))
        self.assertEqual([d["day"] for d in self.index()["days"]], ["2026-12-25", "2026-12-24"])


if __name__ == "__main__":
    unittest.main()
