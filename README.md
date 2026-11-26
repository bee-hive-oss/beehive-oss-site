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
python3 -m http.server 8000
```

Then open http://127.0.0.1:8000/ in a browser. Serving through a local
HTTP server matters because the projects grid loads the JSON data file
with fetch, which some browsers block from a raw file path.

## GitHub Pages

The public site is meant to be published as the Bee Hive OSS GitHub
Pages site at https://bee-hive-oss.github.io. On GitHub, that usually
means a public repository named `bee-hive-oss.github.io` in the
[bee-hive-oss](https://github.com/bee-hive-oss) organization, with Pages
set to deploy the contents of `main` from the repository root.

This repository includes a `.nojekyll` file so GitHub Pages will not
run Jekyll on the files. After Pages is enabled, a push to `main`
should publish the site. No custom domain is configured here.

Until Pages is turned on, treat https://bee-hive-oss.github.io as the
intended public URL, not as a claim that the site is already live.

## Checks

The single proof entry point is `./check.sh`. It runs
`tests/check_site.py`, which checks:

- HTML well-formedness and required landmarks (title, header, main,
  footer, and a top-level heading)
- that `data/projects.json` is valid and matches the agreed schema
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

Bee Hive OSS is credited to **Bee** (Bee, [@bee__805](https://x.com/bee__805)
on X), **Grok Bot**, and **Nori**. The tools are free software. Optional
donations are welcome; this repository does not invent a donations URL.
