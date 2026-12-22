#!/usr/bin/env python3
"""Write bib/pubs.bib, the publications of the team, from DiVA and arXiv.

Runs at each site build (see the Makefile); the result is not committed.
The team is _data/people.yml, whose fields used here are, per person:
  - diva_id: KTH id in DiVA (u1...), selects their records in DiVA
  - arxiv_name: author name to search on arXiv, only for names that no other
    arXiv author has. The papers of the others are found through co-authors.
  - from, until: years in the team, needed for alumni (`from` may be left out).
    A paper counts if it first appeared in that period.

A paper in both sources is listed once: venue, year and DOI from DiVA, arXiv
link from arXiv. The code link comes from the CITATION.cff files of the public
repositories of ASSERT-KTH, else from _data/code.yml, else from the arXiv
abstract. Reading CITATION.cff needs a GitHub token in GITHUB_TOKEN or GH_TOKEN;
without one it is skipped, with a warning. Any failure exits non-zero, so that the build stops
and the online site stays as it is.

Usage: python3 bib/fetch-pubs.py [OUTPUT]      (needs pyyaml)
"""
from __future__ import annotations

import csv
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DIVA = "https://kth.diva-portal.org/smash/export.jsf"
ARXIV = "https://export.arxiv.org/api/query"
GITHUB = "https://api.github.com/graphql"
GITHUB_ORG = "ASSERT-KTH"
MIN_YEAR = 2018
MAX_RESULTS = 2000
# DiVA publication types that are research papers -> BibTeX type
DIVA_TYPES = {
    "Artikel i tidskrift": "article",
    "Artikel, forskningsöversikt": "article",
    "Konferensbidrag": "inproceedings",
    "Kapitel i bok, del av antologi": "incollection",
    "Manuskript (preprint)": "techreport",
    "Rapport": "techreport",
}
ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
        "o": "http://a9.com/-/spec/opensearch/1.1/"}


@dataclass
class Paper:
    type: str
    title: str
    authors: list[str]
    year: int                     # year shown on the page
    first_year: int               # year it first appeared, for the period check
    members: set[str] = field(default_factory=set)
    fields: dict[str, str] = field(default_factory=dict)


def get(url: str, params: dict[str, object]) -> str:
    return fetch(urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                        headers={"User-Agent": "Mozilla/5.0"}))


def fetch(req: urllib.request.Request) -> str:
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8-sig")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 2:
                raise SystemExit(f"fetch-pubs: {req.full_url.split('?')[0]}: {e}")
            time.sleep(5 * (attempt + 1))
    raise AssertionError


def clean(s: str) -> str:
    """Plain text on one line; DiVA writes "Title : Subtitle" and HTML tags."""
    s = html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", s))
    return re.sub(r"\s+:", ":", re.sub(r"\s+", " ", s)).strip().rstrip(":").strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\W", "", s.lower())


def last_name(author: str) -> str:
    return norm(author.split()[-1])


def from_diva(people: dict) -> list[Paper]:
    ids = {p["diva_id"]: pid for pid, p in people.items() if p.get("diva_id")}
    text = get(DIVA, {
        "format": "csvall2", "addFilename": "true",
        "aq": json.dumps([[{"personId": i}] for i in ids], separators=(",", ":")),
        "aqe": "[]", "aq2": "[[]]", "onlyFullText": "false", "noOfRows": 5000,
        "sortOrder": "dateIssued_sort_desc", "sortOrder2": "dateIssued_sort_desc"})
    csv.field_size_limit(10**9)
    papers = []
    for r in csv.DictReader(text.splitlines(keepends=True)):
        kind = DIVA_TYPES.get(r["PublicationType"])
        if not kind:
            continue
        authors, members = [], set()
        # "Last, First [kth id] [orcid] (affiliations);Last, First ..."
        for a in re.split(r";(?![^(]*\))", r["Name"]):
            m = re.match(r"\s*([^\[(]+)", a)
            if not m:
                continue
            last, _, first = m[1].strip().partition(", ")
            name = f"{first} {last}".strip()
            for i in re.findall(r"\[(u1\w+)\]", a):
                if i in ids:
                    members.add(ids[i])
                    name = people[ids[i]].get("arxiv_name", name)
            authors.append(name)
        # manuscripts have no year: take the day of registration
        year = int(r["Year"] or r["CreatedDate"][:4])
        f = {}
        if r["DOI"]:
            f["doi"] = r["DOI"]
        venue = clean(r["Journal"] if kind == "article" else r["HostPublication"] or r["Conference"])
        if kind == "techreport":
            f["institution"] = clean(r["Publisher"]) or "KTH Royal Institute of Technology"
        elif venue:
            f["journal" if kind == "article" else "booktitle"] = venue
        f["url"] = r["FullTextLink"] or f"https://kth.diva-portal.org/smash/record.jsf?pid=diva2:{r['PID']}"
        papers.append(Paper(kind, clean(r["Title"]), authors, year, year, members, f))
    return papers


def from_arxiv(people: dict) -> list[Paper]:
    names = {norm(p["arxiv_name"]): pid for pid, p in people.items() if p.get("arxiv_name")}
    query = " OR ".join(f'au:"{p["arxiv_name"]}"' for p in people.values() if p.get("arxiv_name"))
    root = ET.fromstring(get(ARXIV, {"search_query": query, "max_results": MAX_RESULTS,
                                     "sortBy": "submittedDate", "sortOrder": "descending"}))
    total = int(root.findtext("o:totalResults", "0", ATOM))
    entries = root.findall("a:entry", ATOM)
    if len(entries) != total:
        raise SystemExit(f"fetch-pubs: arXiv returned {len(entries)} of {total} papers")
    papers = []
    for e in entries:
        authors = [clean(a.findtext("a:name", "", ATOM)) for a in e.findall("a:author", ATOM)]
        members = {names[norm(a)] for a in authors if norm(a) in names}
        aid = re.sub(r"v\d+$", "", e.findtext("a:id", "", ATOM).split("/abs/")[-1])
        year = int(e.findtext("a:published", "", ATOM)[:4])
        f = {"institution": "arXiv", "number": aid, "arxiv_id": aid, "url": f"https://arxiv.org/abs/{aid}"}
        doi = e.findtext("x:doi", "", ATOM)
        if doi:
            f["doi"] = doi.split()[0]
        text = e.findtext("a:summary", "", ATOM) + " " + e.findtext("x:comment", "", ATOM)
        code = re.search(r"https?://(?:www\.)?github\.com/[\w.-]+(?:/\s?[\w.-]*\w)?", text)
        if code:
            f["code_url"] = re.sub(r"\s", "", code[0])
        papers.append(Paper("techreport", clean(e.findtext("a:title", "", ATOM)), authors, year, year, members, f))
    return papers


def same(a: Paper, b: Paper) -> bool:
    da, db = a.fields.get("doi", "").lower(), b.fields.get("doi", "").lower()
    if da and da == db or norm(a.title) == norm(b.title):
        return True
    la, lb = {last_name(x) for x in a.authors}, {last_name(x) for x in b.authors}
    if len(la & lb) < 0.6 * max(len(la), len(lb)) or abs(a.year - b.year) > 4:
        return False
    ta, tb = a.title.partition(":"), b.title.partition(":")
    if ta[1] and tb[1] and norm(ta[0]) == norm(tb[0]):  # same tool name, new subtitle
        return True
    return SequenceMatcher(None, norm(a.title), norm(b.title)).ratio() >= 0.85


def merge(papers: list[Paper]) -> list[Paper]:
    """One paper per work. `papers` come best source first: its values win."""
    out: list[Paper] = []
    for p in papers:
        q = next((q for q in out if same(p, q)), None)
        if q is None:
            out.append(p)
            continue
        if q.type == "techreport" and p.type == "techreport" and "arxiv_id" in p.fields:
            q.fields.update(p.fields)  # a manuscript in DiVA is the arXiv preprint
            q.year = p.year
        for k, v in p.fields.items():
            if k not in ("institution", "number", "journal", "booktitle"):
                q.fields.setdefault(k, v)
        if "arxiv_id" in p.fields:
            q.authors = p.authors  # DiVA has registry names, arXiv the names on the paper
        q.members |= p.members
        q.first_year = min(q.first_year, p.first_year)
    return out


def paper_keys(work: object) -> set[str]:
    """DOI, arXiv identifier and title of a work described in a CITATION.cff."""
    if not isinstance(work, dict):
        return set()
    ids = [i.get("value") for i in work.get("identifiers") or [] if isinstance(i, dict)]
    values = [str(v) for v in [work.get("doi"), work.get("url"), *ids] if v]
    keys = {re.sub(r"^https?://(dx\.)?doi\.org/", "", v.lower()) for v in values}
    for v in values:
        keys |= {m.lower() for m in re.findall(r"(?i)arxiv(?:\.org/(?:abs|pdf)/|[:.])(\d{4}\.\d{4,5})", v)}
    return keys | {norm(str(work.get("title") or ""))} - {""}


def code_of(work: object, repo: str) -> str:
    """The `repository-code` of the work, e.g. a folder of `repo`, else `repo`."""
    url = work.get("repository-code") if isinstance(work, dict) else None
    return url if isinstance(url, str) and url.startswith("https://") else repo


def from_citation_files() -> dict[str, str]:
    """Paper key -> repository, from the CITATION.cff of each repository.

    The paper of a repository is its `preferred-citation`; more papers go in
    `references`, which only count when no repository prefers that paper.
    """
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("fetch-pubs: no GITHUB_TOKEN, CITATION.cff files not read", file=sys.stderr)
        return {}
    query = """query($org: String!, $after: String) { organization(login: $org) {
        repositories(first: 50, after: $after, privacy: PUBLIC, isFork: false, orderBy: {field: NAME, direction: ASC}) {
          pageInfo { hasNextPage endCursor }
          nodes { url cff: object(expression: "HEAD:CITATION.cff") { ... on Blob { text } } } } } }"""
    preferred: dict[str, str] = {}
    others: dict[str, str] = {}
    after = None
    while True:
        body = json.dumps({"query": query, "variables": {"org": GITHUB_ORG, "after": after}}).encode()
        answer = json.loads(fetch(urllib.request.Request(GITHUB, body, {"Authorization": f"Bearer {token}"})))
        if answer.get("errors"):
            raise SystemExit(f"fetch-pubs: GitHub: {answer['errors']}")
        repos = answer["data"]["organization"]["repositories"]
        for r in repos["nodes"]:
            if not r["cff"]:
                continue
            try:
                cff = yaml.safe_load(r["cff"]["text"])
            except yaml.YAMLError:
                cff = None
            if not isinstance(cff, dict):
                print(f"fetch-pubs: invalid CITATION.cff in {r['url']}", file=sys.stderr)
                continue
            paper = cff.get("preferred-citation")
            for k in paper_keys(paper) or paper_keys(cff):
                preferred.setdefault(k, code_of(paper, r["url"]))
            for ref in cff.get("references") or []:
                for k in paper_keys(ref):
                    others.setdefault(k, code_of(ref, r["url"]))
        if not repos["pageInfo"]["hasNextPage"]:
            return {**others, **preferred}
        after = repos["pageInfo"]["endCursor"]


def add_code(papers: list[Paper], *sources: dict[str, str]) -> None:
    """Set the code link from the first of `sources` that knows the paper."""
    for p in papers:
        keys = [p.fields.get("doi", "").lower(), p.fields.get("arxiv_id", ""), norm(p.title)]
        url = next((s[k] for s in sources for k in keys if k and k in s), None)
        if url:
            p.fields["code_url"] = url


def in_team(p: Paper, people: dict) -> bool:
    return any(people[m].get("from", 0) <= p.first_year <= people[m].get("until", 9999) for m in p.members)


def order(p: Paper) -> tuple:
    preprint = p.type == "techreport"
    # published papers by title, then preprints, newest arXiv identifier first
    return (-p.year, preprint, tuple(-ord(c) for c in p.fields.get("arxiv_id", "")) if preprint else (), p.title.lower())


def bibtex(papers: list[Paper]) -> str:
    out = [f"% Publications of the ASSERT team since {MIN_YEAR}, generated by bib/fetch-pubs.py. Do not edit.", ""]
    for n, p in enumerate(papers):
        out.append(f"@{p.type}{{p{n},")
        fields = {"author": " and ".join(p.authors), "title": p.title, "year": str(p.year), **p.fields}
        out += [f"  {k} = {{{re.sub(r'[{}]', '', v)}}}," for k, v in fields.items()]
        out += ["}", ""]
    return "\n".join(out)


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "bib" / "pubs.bib"
    people = yaml.safe_load((ROOT / "_data" / "people.yml").read_text(encoding="utf-8"))
    diva, arxiv = from_diva(people), from_arxiv(people)
    if not diva or not arxiv:
        raise SystemExit(f"fetch-pubs: suspicious answer: {len(diva)} papers in DiVA, {len(arxiv)} on arXiv")
    diva.sort(key=lambda p: (p.type == "techreport", -p.year))  # published versions first
    papers = [p for p in merge(diva + arxiv) if p.year >= MIN_YEAR and in_team(p, people)]
    code = yaml.safe_load((ROOT / "_data" / "code.yml").read_text(encoding="utf-8"))
    add_code(papers, from_citation_files(), {k.lower(): v for k, v in code.items()})
    out.write_text(bibtex(sorted(papers, key=order)), encoding="utf-8")


if __name__ == "__main__":
    main()
