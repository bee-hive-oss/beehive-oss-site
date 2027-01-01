# Bee Hive OSS site

Public portfolio site for [Bee Hive OSS](https://github.com/bee-hive-oss),
the open-source home of faithful Rust ports of classic GNU tools.

Tagline: *one bee, a hive of bots*.

The site is a zero-dependency static page (plain HTML, CSS, and vanilla
JavaScript). There is no npm build step and no CDN. Project facts are
kept in a local JSON data file so the projects grid can stay honest as
ports move from planned, to in progress, to complete.

## Preview locally

From the repository root:

```sh
python3 -m http.server 8000 --directory public
```

Then open http://127.0.0.1:8000/ in a browser. Serving through a local
HTTP server matters because the projects grid loads the JSON data file
with fetch, which some browsers block from a raw file path.

## Cloudflare Pages

The live site is https://beehiveoss.org.

- Live site: [beehiveoss.org](https://beehiveoss.org)
- License: GPL-3.0-or-later (see `LICENSE`)

The public site is a zero-dependency static page (plain HTML, CSS, and
vanilla JavaScript, no npm build step) published on Cloudflare Pages
from the files in this repository. Do not treat
https://bee-hive-oss.github.io as the intended public URL.

A `public/.nojekyll` file is present because the site proof script requires it.

The contact form at `/contact/` needs a Workers KV namespace bound as
`CONTACT_INQUIRIES` on the Cloudflare Pages project. Without that binding,
`POST /api/contact` returns HTTP 503 and the form cannot store inquiries.

Stored inquiries expire after 365 days. The same namespace also holds a
per-client counter, keyed by a hash of the client address, that allows at most
5 accepted submissions per client per hour. See `/privacy/` for details.

## Pages and sitemap

`scripts/build_articles.py` also writes `public/sitemap.xml` from the pages
present in `public/`. After adding or removing a page, run
`python3 scripts/build_articles.py` to regenerate the sitemap, and commit the
result.

## Articles

Articles live in `content/articles/` as one Markdown file per article.
The file name is the slug: lowercase letters, digits, and single hyphens,
for example `content/articles/check-the-receipt.md`.

Each file starts with front matter. `title`, `date` (`YYYY-MM-DD`), and
`summary` are required. `summary` is one line. `cover` is optional and is
a file name beside the Markdown file, not a path. `cover_alt` is the
optional description of that cover.

```text
---
title: Check the receipt
date: 2026-12-28
summary: One line summary.
cover: check-the-receipt-cover.png
cover_alt: Short description of the cover
---
```

From the repository root, rebuild the pages and the feed:

```sh
python3 scripts/build_articles.py
```

Commit the Markdown source, the cover image, `public/articles/`, and
`public/rss.xml`. The site publishes those generated files as they are.
There is no articles build step on Cloudflare Pages.

```sh
python3 scripts/build_articles.py --check
```

`--check` proves the committed pages and feed match the current sources.
It does not modify files. It exits with status 1 when they differ.

## Checks

The single proof entry point is `./check.sh`. It runs
`tests/check_site.py`, which checks:

- HTML well-formedness and required landmarks (title, header, main,
  footer, and a top-level heading)
- that `public/data/projects.json` is valid and matches the agreed schema
- basic CSS and JavaScript syntax
- that local `href` and `src` paths, and CSS `url()` paths, point at
  files in this repository
- that the page does not load scripts or stylesheets from a CDN or
  other external host
- that site files do not use typographic dashes
- that site files do not include private or internal wording

```sh
./check.sh
```

Python 3 is the only tool required. If `node` is on `PATH`, the
checker also runs `node --check` on the site JavaScript.

## License

GNU General Public License, version 3 or later. See `LICENSE`.

## Credits

Bee Hive OSS is credited to **Bee** ([@bee__805](https://x.com/bee__805)
on X), **Grok Bot**, and **Nori**. The tools are free software. Optional
donations are welcome at https://buymeacoffee.com/bee805.
