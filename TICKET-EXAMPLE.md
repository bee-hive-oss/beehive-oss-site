# How to write a ticket

Every ticket uses the 5 sections of `.forgejo/issue_template/ticket.yaml`: Goal, Allowed files, Coupled invariants, Acceptance, Needs. The Allowed files list is a bullet list of exact backticked paths, one per line. Before filing, copy in every companion file and rule from the matching `[[coupled]]` entries in `repo-index.toml`.

## Sample ticket

TITLE: Add a Proof link to the footer links

### Goal

Add one link, `<a href="#proof">Proof</a>`, to the `<div class="footer-links">` in `public/index.html` (around line 258), placed before the existing GitHub Org link. The header nav already links to `#proof` from `<nav class="site-nav">`, and `<section id="proof">` exists at line 113, so the new link jumps to that section. Do not change the header nav, the other footer links, or any copy. Do not add a new CSS class, because `.footer-links a` in `public/styles.css` already styles every footer link.

Edge cases:
- The `href` is exactly `#proof`, and `public/index.html` still has exactly one element with `id="proof"`.
- The existing GitHub Org, @bee__805 on X, and Buy Me a Coffee footer links keep their order and URLs.
- The link text uses no em or en dash, and no private term rejected by `tests/check_site.py`.

### Allowed files

- `public/index.html`

Any file not listed above must not be edited, including `AGENTS.md`, `LICENSE`, `check.sh`, `public/styles.css`, `public/app.js` and anything under `tests/`.

### Coupled invariants

- Every in-page `href="#..."` in `public/index.html`, including header nav, hero buttons, the skip link and footer links, points at an `id` that exists in `public/index.html`.
- `tests/check_site.py` checks that local `href` paths resolve and that `public/index.html` keeps its header, main, footer, `h1` and title, so the footer stays a `<footer>` landmark.

### Acceptance

- `./check.sh` exits 0, including the local link check in `tests/check_site.py`.
- `grep -c 'href="#proof"' public/index.html` prints 2: the header nav link and the new footer link.
- `grep -c 'id="proof"' public/index.html` prints 1.
- The footer links read, in order: Proof, GitHub Org, @bee__805 on X, Buy Me a Coffee.

### Needs

Needs: None

## Sample Needs section for a ticket that waits on others

### Needs

Needs: #12, #15

## Parallel waves (Wave 0, Wave 1, Wave 2)

- Wave 0 pre-declares stub files and placeholders, so later tickets do not share those files.
- Wave 1 tickets run in parallel with disjoint `Allowed files`. Each ticket lists only its own files.
- Wave 2 wires the shared entrypoints and extends the site checker, after the Wave 1 tickets merge.

## Sample PR body

Closes #12

Adds a Proof link to the footer links in `public/index.html`.

Files touched:

- `public/index.html`

## Do not

- Never write `Refs #N` in a PR body. It leaves the ticket open. Always write `Closes #N`.
- Never open a PR into another ticket's branch. PRs go into `main`.
- Never use em or en dashes. Use commas or periods.
- Never list or edit a path outside the Allowed files.
