# Agent guide for beehive-oss-site

Public portfolio site for Bee Hive OSS, published on Cloudflare Pages at https://beehive-oss.pages.dev. Tagline: one bee, a hive of bots. License: GPL-3.0-or-later. Credited to Bee (`@bee__805` on X), Grok Bot, and Nori.

The site is plain HTML, CSS, and vanilla JavaScript only, with no npm, bundler, framework or CDN. It must stay that way.

## Rules

1. Edit only the files the ticket lists under Allowed files. Protected files (`AGENTS.md`, `LICENSE`, `Containerfile`, `check.sh`, `.forgejo/`, anything under `tests/`, any test count) change only when the ticket names them.
2. Never weaken, delete, skip or comment out a check, including the checks in `tests/check_site.py`.
3. The shared CI is the sole tester. Do not run tests or checks before pushing, and do not install packages. Never add another per-repo check runner, check script, `[tests]` command or test workflow. The shared CI runs the `[tests]` command in `repo-index.toml` (`./check.sh`, which runs `tests/check_site.py`: required files, HTML landmarks, local links, CSS and JavaScript syntax, the `public/data/projects.json` and `public/data/forgejo-contributions.json` schemas, and the wording and house style scans).
4. Read `repo-index.toml` before editing: `[modules]` maps each path to its job, and `[[coupled]]` lists companion files and invariants.
5. Tickets use the 5 sections of `.forgejo/issue_template/ticket.yaml`: Goal, Allowed files, Coupled invariants, Acceptance, Needs. A PR goes into `main`, its body says `Closes #N` (never `Refs #N`), and one ticket makes one PR. Never open a Draft PR or use a `WIP:` prefix, because the shared CI ignores draft and WIP pull requests.
6. The shared CI automerges every PR that passes. Never merge, close or delete a PR or ticket yourself.
7. Work only on Forgejo, never GitHub. Author commits as `Bee <bee@localhost>`, with no legal name. No force push, no `--no-verify`, no `sudo`, no history rewrites.
8. Never print, log or commit secrets or personal data. No machine names or private paths. No em or en dashes.
9. When the shared CI catches a cross-file miss, add one `[[coupled]]` rule to `repo-index.toml` so the next ticket names it up front.
10. If something blocks the ticket, say so in the PR or ticket right away. Do not swap in other work.

## This repo

- **Plain HTML, CSS, and vanilla JavaScript only.** Do not add npm, Node packages, bundlers, preprocessors, or frameworks.
- **No CDN and no remote assets.** Do not link scripts, stylesheets, fonts, or images from a third-party host. System fonts and files in this repository are fine.
- **No private or internal details.** This is a public-facing site. Use only public facts: the Bee Hive OSS GitHub organization, the fact that the public site is published on Cloudflare Pages, the tagline, credits, and honest project status. Do not treat https://bee-hive-oss.github.io as the intended public URL. Do not mention private infrastructure, internal tools, or private business matters. `tests/check_site.py` also rejects a few private terms in every text file.
- **Stay honest.** Do not invent live repository URLs, download links, test scores, star counts, or other metrics. If a project has no public URL yet, omit the link. Keep statuses truthful: complete, in-progress, or planned.
- **No typographic dashes.** Use a plain hyphen or a comma. `tests/check_site.py` rejects em dashes, en dashes and other typographic dashes in every text file.
- **One change per file per PR.** Do not edit another file unless the ticket lists it under Allowed files.
- Keep this project GPL-3.0-or-later, credited to Bee, Grok Bot, and Nori.
