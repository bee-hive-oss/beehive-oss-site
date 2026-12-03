# Agent guide for the Bee Hive OSS site

This repository is the public portfolio site for Bee Hive OSS.
Tagline: **one bee, a hive of bots**. License: **GPL-3.0-or-later**.
Credited to **Bee** (`@bee__805` on X), **Grok Bot**,
and **Nori**.

The site is plain HTML, CSS, and vanilla JavaScript only. It must stay
that way.

## Seat files

One seat file owns one concern. Edit only the file(s) your ticket names.

| File | Owns |
|------|------|
| public/index.html | Page structure, copy, landmarks, metadata, and asset links |
| public/styles.css | Layout, color, typography, and theme rules |
| public/app.js | Client behavior: rendering, filters, search, and theme toggle |
| public/data/projects.json | Honest project records used by the projects grid |
| public/favicon.svg | Site icon, once a ticket adds it |

Later tickets may add a new seat file only when the ticket names that
file. Until then, keep new behavior in the file the ticket already names.

## Rules

- **Plain HTML, CSS, and vanilla JavaScript only.** Do not add npm,
  Node packages, bundlers, preprocessors, or frameworks.
- **No CDN and no remote assets.** Do not link scripts, stylesheets,
  fonts, or images from a third-party host. System fonts and files in
  this repository are fine.
- **No private or internal details.** This is a public-facing site.
  Use only public facts: the Bee Hive OSS GitHub organization, the
  fact that the public site is published on Cloudflare Pages, the
  tagline, credits, and honest project status. Do not invent a live
  site URL until this repository records one, and do not treat
  https://bee-hive-oss.github.io as the intended public URL. Do not
  mention private infrastructure, internal tools, or private business
  matters.
- **Stay honest.** Do not invent live repository URLs, download links,
  test scores, star counts, or other metrics. If a port has no public
  URL yet, omit the link. Keep statuses truthful: complete, in-progress,
  or planned.
- **No typographic dashes.** Use a plain hyphen or a comma. Do not use
  em dashes or en dashes in site files, tickets, or docs.
- **One change per file per PR.** Do not edit another seat's file
  unless the ticket explicitly spans those files.
- Before pushing, run `./check.sh` locally and only push a passing
  result. Python 3 is required. If `node` is on `PATH`, the checker
  also syntax-checks the JavaScript with `node --check`.
- **NEVER** weaken, delete, skip, or comment out checks in `tests/`.
- **NEVER** edit `check.sh`, `AGENTS.md`, `LICENSE`, or anything under
  `tests/` unless a ticket explicitly names that file.
- No `sudo`, no root, no force-push, no `--no-verify`, no history
  rewrites.
- Keep this project GPL-3.0-or-later, credited to Bee, Grok Bot, and
  Nori.

## Protected files

Workers must not edit these unless a ticket that is clearly marked for
protected files names them:

- `tests/` (the whole folder)
- `check.sh`
- `AGENTS.md`

## How to run checks

```sh
./check.sh
```

That is the only proof entry point you need. It must exit 0 before a
change is pushed.
