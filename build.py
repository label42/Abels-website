#!/usr/bin/env python3
"""Générateur du site personnel d'Abel Aussant.

Lit les contenus de content/*.toml et les fichiers de static/, puis écrit le
site complet (anglais à la racine, français sous /fr/) dans _site/.

    python build.py

Python 3.11 ou plus récent, aucune dépendance à installer.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("Erreur : Python 3.11 ou plus récent est requis pour exécuter build.py.")

import tomllib

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
STATIC = ROOT / "static"
OUT = ROOT / "_site"

LANGS = ("en", "fr")

# Adresse de chaque page dans chaque langue, relative à la racine du site.
PAGES = {
    "home": {"en": "", "fr": "fr/"},
    "research": {"en": "research/", "fr": "fr/recherche/"},
    "teaching": {"en": "teaching/", "fr": "fr/enseignement/"},
    "cv": {"en": "cv/", "fr": "fr/cv/"},
}

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"],
}

NBSP, THIN_NBSP = " ", " "


# ── Texte ────────────────────────────────────────────────────────────

def french_spacing(text: str) -> str:
    """Espaces insécables de la typographie française."""
    text = re.sub(r" ([;!?])", THIN_NBSP + r"\1", text)
    text = re.sub(r" :(?=\s|$)", NBSP + ":", text)
    return text.replace("« ", "«" + NBSP).replace(" »", NBSP + "»")


def join_names(names: list[str], lang: str) -> str:
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + (" et " if lang == "fr" else " and ") + names[-1]


def format_date(date: dt.date, lang: str) -> str:
    month = MONTHS[lang][date.month - 1]
    if lang == "fr":
        return f"{'1er' if date.day == 1 else date.day} {month} {date.year}"
    return f"{month} {date.day}, {date.year}"


# ── Contexte d'une page ──────────────────────────────────────────────

class Page:
    """Une page dans une langue : sait traduire, mettre en forme et lier."""

    def __init__(self, site: dict, key: str, lang: str, path: str | None = None):
        self.site, self.key, self.lang = site, key, lang
        self.path = PAGES[key][lang] if path is None else path
        self.texts = site["texts"][lang]
        self.ui = self.texts["ui"]
        self.absolute_links = False  # vrai pour la page 404, servie à n'importe quelle adresse

    def t(self, value):
        """Choisit la bonne langue dans une valeur {en = …, fr = …}."""
        if isinstance(value, dict) and ("en" in value or "fr" in value):
            return value.get(self.lang) or value.get("en") or value.get("fr")
        return value

    def url(self, target: str = "") -> str:
        """Adresse absolue d'un fichier ou d'une page (désignée par sa clé)."""
        if target in PAGES:
            target = PAGES[target][self.lang]
        return f"{self.site['config']['base_url']}/{target}"

    def href(self, target: str = "") -> str:
        """Lien relatif vers un fichier ou une page (désignée par sa clé)."""
        if self.absolute_links:
            return self.url(target)
        if target in PAGES:
            target = PAGES[target][self.lang]
        return ("../" * self.path.count("/") + target) or "./"

    def md(self, text: str, lang: str | None = None) -> str:
        """Texte court → HTML : *italique*, **gras**, [lien](adresse)."""
        if (lang or self.lang) == "fr":
            text = french_spacing(text)
        out = html.escape(text, quote=False)

        def link(match: re.Match) -> str:
            raw_target = html.unescape(match.group(2))
            if raw_target in PAGES:
                target = self.href(raw_target)
            elif raw_target.startswith(("http://", "https://", "mailto:")):
                target = raw_target
            else:
                raise ValueError(f"Lien non autorisé dans le contenu : {raw_target!r}")
            return f'<a href="{attr(target)}">{match.group(1)}</a>'

        out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, out)
        out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
        out = re.sub(r"\*(.+?)\*", r"<em>\1</em>", out)
        return re.sub(r"\{(fr|en):([^}]+)\}", r'<span lang="\1">\2</span>', out)

    def paragraphs(self, text: str) -> str:
        """Texte long → paragraphes (séparés par une ligne vide)."""
        blocks = [" ".join(b.split()) for b in re.split(r"\n\s*\n", text.strip())]
        return "\n".join(f"<p>{self.md(b)}</p>" for b in blocks if b)


def esc(text: object) -> str:
    return html.escape(str(text), quote=False)


def attr(text: object) -> str:
    return html.escape(str(text), quote=True)


# ── Gabarit commun ───────────────────────────────────────────────────

def layout(p: Page, *, title: str, description: str, main: str,
           schema: list | None = None, canonical: bool = True) -> str:
    site, cfg, person = p.site, p.site["config"], p.site["config"]["person"]
    other = "fr" if p.lang == "en" else "en"
    is_home = p.key == "home"

    head = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="color-scheme" content="light">',
        '<meta name="theme-color" content="#ffffff">',
        f"<title>{html.escape(title)}</title>",
        f'<meta name="description" content="{attr(description)}">',
        f'<meta name="author" content="{attr(person["name"])}">',
    ]
    if cfg.get("draft") or not canonical:
        head.append('<meta name="robots" content="noindex">')
    if cfg.get("google_site_verification"):
        head.append('<meta name="google-site-verification" '
                    f'content="{attr(cfg["google_site_verification"])}">')
    if canonical:
        head.append(f'<link rel="canonical" href="{attr(p.url(p.path))}">')
        for lang in LANGS:
            head.append(f'<link rel="alternate" hreflang="{lang}" '
                        f'href="{attr(cfg["base_url"] + "/" + PAGES[p.key][lang])}">')
        head.append('<link rel="alternate" hreflang="x-default" '
                    f'href="{attr(cfg["base_url"] + "/" + PAGES[p.key]["en"])}">')
        head += [
            f'<meta property="og:type" content="{"profile" if is_home else "website"}">',
            f'<meta property="og:title" content="{attr(title)}">',
            f'<meta property="og:description" content="{attr(description)}">',
            f'<meta property="og:url" content="{attr(p.url(p.path))}">',
            f'<meta property="og:site_name" content="{attr(person["name"])}">',
            f'<meta property="og:image" content="{attr(p.url(person["portrait"]))}">',
            f'<meta property="og:locale" content="{"fr_FR" if p.lang == "fr" else "en_US"}">',
            f'<meta property="og:locale:alternate" content="{"en_US" if p.lang == "fr" else "fr_FR"}">',
            '<meta name="twitter:card" content="summary">',
        ]
    head += [
        f'<link rel="icon" href="{attr(p.href("favicon.svg"))}" type="image/svg+xml">',
        f'<link rel="icon" href="{attr(p.href("favicon.ico"))}" sizes="32x32">',
        f'<link rel="apple-touch-icon" href="{attr(p.href("apple-touch-icon.png"))}">',
        f'<link rel="preload" href="{attr(p.href("fonts/eb-garamond-latin.woff2"))}" as="font" type="font/woff2" crossorigin>',
        f'<link rel="stylesheet" href="{attr(p.href("css/style.css"))}?v={site["css_version"]}">',
    ]
    for block in schema or []:
        data = json.dumps(block, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        head.append(f'<script type="application/ld+json">{data}</script>')

    nav_items = []
    for key in PAGES:
        current = ' aria-current="page"' if key == p.key else ""
        nav_items.append(f'<li><a href="{attr(p.href(key))}"{current}>{esc(p.texts["nav"][key])}</a></li>')
    other_page = Page(site, p.key if p.key in PAGES else "home", other)
    switch_href = other_page.url(other_page.path) if p.absolute_links else \
        ("../" * p.path.count("/") + other_page.path) or "./"

    name_link = "" if is_home else f'<a href="{attr(p.href("home"))}">{esc(person["name"])}</a>'
    updated = f"{MONTHS[p.lang][site['today'].month - 1]} {site['today'].year}"

    return f"""<!doctype html>
<html lang="{p.lang}">
<head>
{chr(10).join(head)}
</head>
<body class="page-{p.key}">
<a class="skip" href="#main">{esc(p.ui["skip"])}</a>
<div class="frame" aria-hidden="true"></div>
<div class="sheet">
<header class="masthead">
<div class="masthead__name">{name_link}</div>
<nav class="masthead__nav" aria-label="{'Navigation principale' if p.lang == 'fr' else 'Main navigation'}">
<ul>
{chr(10).join(nav_items)}
<li class="masthead__lang"><a href="{attr(switch_href)}" lang="{other}" hreflang="{other}">{esc(p.ui["other_language"])}</a></li>
</ul>
</nav>
</header>
<main id="main" tabindex="-1">
{main}
</main>
<footer class="colophon">
<p>© {site["today"].year} {esc(person["name"])}</p>
<p>{p.md(p.ui["updated"] + " : " if p.lang == "fr" else p.ui["updated"] + ": ")}{esc(updated)}</p>
</footer>
</div>
</body>
</html>
"""


# ── Éléments partagés ────────────────────────────────────────────────

def publication_entry(p: Page, pub: dict, *, compact: bool = False) -> str:
    title_lang = pub.get("lang", "en")
    lang_attr = f' lang="{attr(title_lang)}"' if title_lang != p.lang else ""
    plain_title = re.sub(r"\*", "", pub["title"])
    title = p.md(pub["title"], title_lang)
    if pub.get("url"):
        title = f'<a href="{attr(pub["url"])}">{title}</a>'

    meta = []
    if pub.get("venue"):
        meta.append(f"<cite>{p.md(pub['venue'])}</cite>")
    elif compact and pub.get("kind") == "working" and p.ui.get("working_paper"):
        meta.append(esc(p.ui["working_paper"]))
    elif compact and pub.get("kind") == "report" and p.ui.get("report"):
        meta.append(esc(p.ui["report"]))
    if pub.get("coauthors"):
        with_word = p.ui["with"].capitalize() if not meta else p.ui["with"]
        meta.append(f"{esc(with_word)} {esc(join_names(pub['coauthors'], p.lang))}")
    if compact:
        meta.append(esc(pub["year"]))
    meta_line = ", ".join(meta) + "." if meta else ""
    if pub.get("note"):
        meta_line = (meta_line + " " + p.md(p.t(pub["note"]))).strip()

    links = "".join(
        f'<a href="{attr(link["url"])}" aria-label="{attr(p.t(link["label"]) + " – " + plain_title)}">'
        f'{p.md(p.t(link["label"]))}</a>'
        for link in pub.get("links", [])
    )
    rows = [f'<p class="entry__title"{lang_attr}>{title}</p>']
    if meta_line:
        rows.append(f'<p class="entry__meta">{meta_line}</p>')
    if compact:
        return f'<li class="entry entry--compact">{"".join(rows)}</li>'
    abstract = ""
    if pub.get("abstract"):
        # Un résumé donné une seule fois est dans la langue de la publication.
        abstract_lang = p.lang if isinstance(pub["abstract"], dict) else title_lang
        marker = f' lang="{attr(abstract_lang)}"' if abstract_lang != p.lang else ""
        summary_label = f'{p.ui["abstract"]} – {plain_title}'
        abstract = (f'<details class="entry__abstract"><summary aria-label="{attr(summary_label)}">{esc(p.ui["abstract"])}</summary>'
                    f"<p{marker}>{p.md(p.t(pub['abstract']), abstract_lang)}</p></details>")
    if links or abstract:
        rows.append(f'<div class="entry__more">{links}{abstract}</div>')
    return (f'<li class="entry"><div class="entry__date">{esc(pub["year"])}</div>'
            f'<div class="entry__body">{"".join(rows)}</div></li>')


def dated_entry(p: Page, date: str, title: str, details: str = "", meta: str = "") -> str:
    rows = [f'<p class="entry__title">{title}</p>']
    if meta:
        rows.append(f'<p class="entry__meta">{meta}</p>')
    if details:
        rows.append(f'<p class="entry__details">{details}</p>')
    return (f'<li class="entry"><div class="entry__date">{date}</div>'
            f'<div class="entry__body">{"".join(rows)}</div></li>')


def section(heading: str, body: str, note: str = "") -> str:
    note = f'<p class="section__note">{note}</p>' if note else ""
    return f'<section class="section"><h2>{heading}</h2>{note}{body}</section>'


def person_schema(p: Page) -> dict:
    cfg, person = p.site["config"], p.site["config"]["person"]
    home_texts = p.texts["home"]
    return {
        "@type": "Person",
        "@id": f"{cfg['base_url']}/#person",
        "name": person["name"],
        "givenName": person["given_name"],
        "familyName": person["family_name"],
        "jobTitle": home_texts["role"],
        "description": home_texts["description"],
        "url": f"{cfg['base_url']}/",
        "image": p.url(person["portrait"]),
        "email": f"mailto:{person['email']}",
        "affiliation": [
            {"@type": "Organization", "name": p.t(a["name"]), "url": a["url"]}
            for a in cfg.get("affiliations", [])
        ],
        "knowsAbout": home_texts["interests"],
        "sameAs": sorted({
            address
            for prof in cfg.get("profiles", []) if prof.get("url")
            for address in (prof["url"].values() if isinstance(prof["url"], dict) else [prof["url"]])
        }),
    }


# ── Pages ────────────────────────────────────────────────────────────

def render_home(site: dict, lang: str) -> str:
    p = Page(site, "home", lang)
    cfg, person, tx = site["config"], site["config"]["person"], p.texts["home"]

    contact = [f'<li><a href="mailto:{attr(person["email"])}">{esc(person["email"])}</a></li>']
    for prof in cfg.get("profiles", []):
        if prof.get("url"):
            contact.append(f'<li><a href="{attr(p.t(prof["url"]))}" rel="me">{p.md(p.t(prof["label"]))}</a></li>')
    affiliations = "".join(
        f'<li><a href="{attr(a["url"])}">{p.md(a.get("short") or p.t(a["name"]))}</a></li>'
        for a in cfg.get("affiliations", [])
    )
    featured = [pub for pub in site["research"]["publications"] if pub.get("featured")]
    recent = "".join(publication_entry(p, pub, compact=True) for pub in featured)
    interests = "\n".join(f"<li>{p.md(i)}</li>" for i in tx["interests"])

    main = f"""<div class="home">
<aside class="home__aside">
<img class="portrait" src="{attr(p.href(person["portrait"]))}" width="{person["portrait_width"]}" height="{person["portrait_height"]}" alt="{attr(p.ui["portrait_alt"])}">
<ul class="contact">{"".join(contact)}</ul>
<ul class="contact contact--affiliations">{affiliations}</ul>
</aside>
<div class="home__text">
<h1>{esc(person["name"])}</h1>
<p class="role">{p.md(tx["role"])}<span class="role__where">{"<br>".join(p.md(line) for line in tx["role_where"])}</span></p>
<div class="prose">
<p class="lead">{p.md(tx["lead"])}</p>
{p.paragraphs(tx["bio"])}
</div>
<section class="home__block">
<h2>{esc(tx["interests_heading"])}</h2>
<ul class="interests">{interests}</ul>
</section>
<section class="home__block">
<h2>{esc(tx["recent_heading"])}</h2>
<ul class="entries entries--compact">{recent}</ul>
<p class="more"><a href="{attr(p.href("research"))}">{esc(tx["recent_more"])}</a></p>
</section>
</div>
</div>"""

    schema = [{
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": f"{cfg['base_url']}/#website",
             "url": f"{cfg['base_url']}/", "name": person["name"],
             "inLanguage": list(LANGS), "publisher": {"@id": f"{cfg['base_url']}/#person"}},
            {"@type": "ProfilePage", "@id": p.url(p.path) + "#page", "url": p.url(p.path),
             "name": tx["title"], "inLanguage": lang,
             "isPartOf": {"@id": f"{cfg['base_url']}/#website"},
             "mainEntity": {"@id": f"{cfg['base_url']}/#person"}},
            person_schema(p),
        ],
    }]
    return layout(p, title=tx["title"], description=tx["description"], main=main, schema=schema)


def render_research(site: dict, lang: str) -> str:
    p = Page(site, "research", lang)
    cfg, tx, data = site["config"], p.texts["research"], site["research"]

    def group(kind: str) -> str:
        items = [pub for pub in data["publications"] if pub["kind"] == kind]
        return '<ol class="entries entries--years">' + "".join(publication_entry(p, pub) for pub in items) + "</ol>"

    talks = []
    for talk in data["talks"]:
        events = sorted(talk["events"], key=lambda e: e["date"], reverse=True)
        title_lang = talk.get("lang", "en")
        lang_attr = f' lang="{attr(title_lang)}"' if title_lang != lang else ""
        meta = ""
        if talk.get("coauthors"):
            meta = f'<p class="entry__meta">{esc(p.ui["with"].capitalize())} {esc(join_names(talk["coauthors"], lang))}.</p>'
        lines = "".join(
            f"<li>{p.md(p.t(e['venue']))}, {p.md(p.t(e['city']))}"
            f'<span class="entry__when">{esc(format_date(e["date"], lang))}</span></li>'
            for e in events
        )
        talks.append(
            f'<li class="entry"><div class="entry__date">{esc(events[0]["date"].year)}</div>'
            f'<div class="entry__body"><p class="entry__title"{lang_attr}>{p.md(talk["title"], title_lang)}</p>'
            f'{meta}<ul class="entry__events">{lines}</ul></div></li>'
        )

    intro = p.paragraphs(tx.get("intro", ""))
    intro_block = f"\n{intro}" if intro else ""
    main = f"""<h1>{esc(tx["heading"])}</h1>
<div class="prose prose--intro">
<p>{p.md(tx["thesis_facts"])}</p>{intro_block}
</div>
{section(esc(tx["articles_heading"]), group("article"))}
{section(esc(tx["working_heading"]), group("working"))}
{section(esc(tx["reports_heading"]), group("report"))}
{section(esc(tx["talks_heading"]), '<ol class="entries entries--years">' + "".join(talks) + "</ol>")}"""

    author = {"@id": f"{cfg['base_url']}/#person"}
    works = []
    for pub in data["publications"]:
        if pub["kind"] == "report":
            kind = "Report"
        else:
            kind = "ScholarlyArticle"
        work = {
            "@type": kind,
            "headline": re.sub(r"\*", "", pub["title"]),
            "name": re.sub(r"\*", "", pub["title"]),
            "datePublished": str(pub["year"]),
            "inLanguage": pub.get("lang", "en"),
            "author": [author] + [{"@type": "Person", "name": n} for n in pub.get("coauthors", [])],
        }
        if pub.get("url"):
            work["url"] = pub["url"]
            if "doi.org/" in pub["url"]:
                work["sameAs"] = pub["url"]
        if pub.get("venue"):
            work["isPartOf"] = {"@type": "Periodical", "name": pub["venue"]}
        works.append(work)
    schema = [{
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "CollectionPage", "@id": p.url(p.path) + "#page", "url": p.url(p.path),
             "name": tx["title"], "inLanguage": lang, "about": author,
             "isPartOf": {"@id": f"{cfg['base_url']}/#website"}},
            {"@type": "Person", "@id": f"{cfg['base_url']}/#person",
             "name": cfg["person"]["name"], "url": f"{cfg['base_url']}/"},
            *works,
        ],
    }]
    return layout(p, title=tx["title"], description=tx["description"], main=main, schema=schema)


def render_teaching(site: dict, lang: str) -> str:
    p = Page(site, "teaching", lang)
    tx = p.texts["teaching"]

    sections = []
    for grp in site["teaching"]["groups"]:
        courses = []
        for course in grp["courses"]:
            meta = f"{esc(tx['formats'][course['format']])}, {esc(course['hours'])}"
            courses.append(dated_entry(
                p, esc(tx["levels"][course["level"]]),
                f"{p.md(p.t(course['title']))} <span class=\"entry__aside\">{meta}</span>",
                p.md(p.t(course.get("description", ""))),
            ))
        note = [esc(grp["period"])]
        if grp.get("role"):
            note.append(p.md(p.t(grp["role"])))
        if grp.get("hours"):
            note.append(f"{esc(grp['hours'])} {esc(tx['hours_total'])}")
        sections.append(section(
            p.md(p.t(grp["institution"])),
            '<ul class="entries">' + "".join(courses) + "</ul>",
            note=" · ".join(note),
        ))

    intro = p.paragraphs(tx.get("intro", ""))
    intro_block = f"\n{intro}" if intro else ""
    main = f"""<h1>{esc(tx["heading"])}</h1>
<div class="prose prose--intro">
<p>{p.md(tx["facts"])}</p>{intro_block}
</div>
{"".join(sections)}"""
    return layout(p, title=tx["title"], description=tx["description"], main=main)


def render_cv(site: dict, lang: str) -> str:
    p = Page(site, "cv", lang)
    tx, data = p.texts["cv"], site["cv"]

    order = [lang] + [other for other in LANGS if other != lang]
    downloads = []
    for code in order:
        target = data["pdf"][code]
        pdf_path = STATIC / target
        if pdf_path.exists():
            ver = file_version(pdf_path)
            downloads.append(f'<a href="{attr(p.href(target))}?v={ver}" hreflang="{code}" type="application/pdf">'
                             f'{esc(tx["download_" + code])}</a>')
        else:
            print(f"  attention : {target} est absent de static/, lien de téléchargement omis")
    download = ""
    if downloads:
        joiner = " · "
        download = f'<p class="downloads">{p.md(tx["download_intro"])} {joiner.join(downloads)}</p>'

    def timeline(key: str) -> str:
        items = [
            dated_entry(p, p.md(p.t(item["date"])), p.md(p.t(item["title"])),
                        p.md(p.t(item.get("details", ""))))
            for item in data[key]
        ]
        return '<ul class="entries">' + "".join(items) + "</ul>"

    skills = "".join(
        f'<li class="entry"><div class="entry__date">{p.md(p.t(s["label"]))}</div>'
        f'<div class="entry__body"><p>{p.md(p.t(s["text"]))}</p></div></li>'
        for s in data["skills"]
    )

    main = f"""<h1>{esc(tx["heading"])}</h1>
<div class="prose prose--intro">
{download}
<p>{p.md(tx["elsewhere"])}</p>
</div>
{section(esc(tx["education_heading"]), timeline("education"))}
{section(esc(tx["service_heading"]), timeline("service"))}
{section(esc(tx["experience_heading"]), timeline("experience"))}
{section(esc(tx["skills_heading"]), '<ul class="entries entries--labels">' + skills + "</ul>")}"""
    return layout(p, title=tx["title"], description=tx["description"], main=main)


def render_404(site: dict) -> str:
    """Page d'erreur : GitHub Pages la sert pour toute adresse inconnue."""
    p = Page(site, "home", "en", path="404.html")
    p.key = "404"
    p.absolute_links = True
    fr = site["texts"]["fr"]["ui"]
    main = f"""<h1>{esc(p.ui["not_found_title"])}</h1>
<div class="prose prose--intro">
<p>{esc(p.ui["not_found_text"])} <a href="{attr(p.url(""))}">{esc(p.ui["not_found_link"])}</a>.</p>
<p lang="fr"><em>{esc(fr["not_found_title"])}.</em> {esc(fr["not_found_text"])} <a href="{attr(p.url("fr/"))}">{esc(fr["not_found_link"])}</a>.</p>
</div>"""
    return layout(p, title=f'{p.ui["not_found_title"]} – {site["config"]["person"]["name"]}',
                  description=p.ui["not_found_text"], main=main, canonical=False)


RENDERERS = {"home": render_home, "research": render_research,
             "teaching": render_teaching, "cv": render_cv}


# ── Fichiers pour les moteurs de recherche ───────────────────────────

def sitemap(site: dict) -> str:
    base, today = site["config"]["base_url"], site["today"].isoformat()
    urls = []
    for key, paths in PAGES.items():
        for lang in LANGS:
            alternates = "".join(
                f'<xhtml:link rel="alternate" hreflang="{alt}" href="{attr(base + "/" + paths[alt])}"/>'
                for alt in LANGS
            ) + f'<xhtml:link rel="alternate" hreflang="x-default" href="{attr(base + "/" + paths["en"])}"/>'
            urls.append(f"<url><loc>{attr(base + '/' + paths[lang])}</loc><lastmod>{today}</lastmod>{alternates}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(urls) + "\n</urlset>\n")


def robots(site: dict) -> str:
    # En mode brouillon on laisse les robots lire les pages : c'est la balise
    # « noindex » de chaque page qui leur demande de ne pas les enregistrer.
    return f"User-agent: *\nAllow: /\n\nSitemap: {site['config']['base_url']}/sitemap.xml\n"


# ── Construction ─────────────────────────────────────────────────────

def file_version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def last_updated_date() -> dt.date:
    """Date du dernier commit touchant content/ ou static/, sinon date du jour."""
    try:
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", "content", "static"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if dirty.returncode == 0 and dirty.stdout.strip():
            return dt.date.today()
        log = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", "content", "static"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if log.returncode == 0 and log.stdout.strip():
            return dt.date.fromisoformat(log.stdout.strip())
    except (OSError, ValueError):
        pass
    return dt.date.today()


def verify_output(out: Path) -> None:
    """Vérifie que les fichiers générés essentiels existent et sont valides."""
    expected = [
        *(out / paths[lang] / "index.html" for paths in PAGES.values() for lang in LANGS),
        out / "404.html",
        out / "sitemap.xml",
        out / "robots.txt",
        out / "css" / "style.css",
    ]
    for path in expected:
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"Vérification échouée : fichier absent ou vide ({path.relative_to(out)})")
    if not (out / ".nojekyll").is_file():
        raise RuntimeError("Vérification échouée : .nojekyll absent")

    sitemap_root = ET.fromstring((out / "sitemap.xml").read_text(encoding="utf-8"))
    urls = sitemap_root.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")
    expected_urls = len(PAGES) * len(LANGS)
    if len(urls) != expected_urls:
        raise RuntimeError(f"Vérification échouée : sitemap.xml contient {len(urls)} URLs (attendu : {expected_urls})")


def load(name: str) -> dict:
    with open(CONTENT / name, "rb") as handle:
        return tomllib.load(handle)


def sync_output(out: Path, static_dir: Path, generated: dict[Path, str]) -> None:
    """Écrit le site généré dans out/ sans supprimer le dossier racine (évite les verrous Windows)."""
    out.mkdir(parents=True, exist_ok=True)
    expected: set[Path] = set()

    for src in static_dir.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(static_dir)
        expected.add(rel)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

    for rel, content in generated.items():
        expected.add(rel)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")

    # Supprime les anciens fichiers devenus obsolètes et les dossiers vides.
    for existing in sorted(out.rglob("*"), reverse=True):
        rel = existing.relative_to(out)
        if existing.is_file() and rel not in expected:
            existing.unlink()
        elif existing.is_dir() and not any(existing.iterdir()):
            existing.rmdir()


def build() -> None:
    config = load("site.toml")
    config["base_url"] = config["base_url"].rstrip("/")
    site = {
        "config": config,
        "texts": {lang: load(f"texts.{lang}.toml") for lang in LANGS},
        "research": load("research.toml"),
        "teaching": load("teaching.toml"),
        "cv": load("cv.toml"),
        "today": last_updated_date(),
        "css_version": file_version(STATIC / "css" / "style.css"),
    }

    # Tout est rendu en mémoire avant de modifier _site/ : en cas d'erreur,
    # le site existant reste intact.
    generated: dict[Path, str] = {}
    for key, paths in PAGES.items():
        for lang in LANGS:
            rel = Path(paths[lang]) / "index.html"
            generated[rel] = RENDERERS[key](site, lang)
    generated[Path("404.html")] = render_404(site)
    generated[Path("sitemap.xml")] = sitemap(site)
    generated[Path("robots.txt")] = robots(site)
    generated[Path(".nojekyll")] = ""

    sync_output(OUT, STATIC, generated)
    verify_output(OUT)

    print(f"Site généré dans {OUT.name}/ ({len(PAGES) * len(LANGS)} pages, {config['base_url']})")
    if config.get("draft"):
        print("  mode brouillon : les pages portent « noindex » (draft = true dans content/site.toml)")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    build()
