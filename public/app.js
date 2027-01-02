(function () {
  "use strict";

  var THEME_KEY = "beehive-oss-theme";

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  function addText(parent, tag, value) {
    var node = document.createElement(tag);
    node.textContent = value;
    parent.appendChild(node);
    return node;
  }

  function systemTheme() {
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  }

  function readSavedTheme() {
    try {
      var saved = localStorage.getItem(THEME_KEY);
      if (saved === "dark" || saved === "light") {
        return saved;
      }
    } catch (err) {
      return null;
    }
    return null;
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
  }

  function themeLabel(theme) {
    if (theme === "dark") {
      return "Switch to light theme";
    }
    return "Switch to dark theme";
  }

  function initTheme() {
    var saved = readSavedTheme();
    applyTheme(saved || systemTheme());

    var toggle = document.getElementById("theme-toggle");
    if (!toggle) {
      toggle = document.createElement("button");
      toggle.id = "theme-toggle";
      toggle.type = "button";
      var header = document.querySelector("header");
      if (header) {
        header.appendChild(toggle);
      } else {
        document.body.insertBefore(toggle, document.body.firstChild);
      }
    }

    function refreshToggle() {
      var current = document.documentElement.getAttribute("data-theme") || "light";
      toggle.textContent = themeLabel(current);
      toggle.setAttribute("aria-pressed", current === "dark" ? "true" : "false");
    }

    refreshToggle();
    toggle.addEventListener("click", function () {
      var current = document.documentElement.getAttribute("data-theme") || "light";
      var next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (err) {
        /* The choice still applies for this visit. */
      }
      refreshToggle();
    });

    if (window.matchMedia) {
      var media = window.matchMedia("(prefers-color-scheme: dark)");
      var onChange = function () {
        if (!readSavedTheme()) {
          applyTheme(systemTheme());
          refreshToggle();
        }
      };
      if (media.addEventListener) {
        media.addEventListener("change", onChange);
      } else if (media.addListener) {
        media.addListener(onChange);
      }
    }
  }

  function statusText(status) {
    if (status === "complete") {
      return "Complete";
    }
    if (status === "in-progress") {
      return "In Progress";
    }
    if (status === "planned") {
      return "Planned";
    }
    return status || "";
  }

  function statusClass(status) {
    if (status === "complete") {
      return "status-pill status-complete";
    }
    if (status === "in-progress") {
      return "status-pill status-in-progress";
    }
    if (status === "planned") {
      return "status-pill status-planned";
    }
    return "status-pill";
  }

  function renderCard(project) {
    var card = document.createElement("article");
    card.className = "project-card";
    if (project.id) {
      card.setAttribute("data-project-id", project.id);
    }
    var title = addText(card, "h3", project.name || "");
    title.className = "repo-title";
    var pill = addText(card, "p", statusText(project.status));
    pill.className = statusClass(project.status);
    var chips = document.createElement("div");
    chips.className = "meta-chips";
    if (project.upstream) {
      var upstream = addText(chips, "span", project.upstream);
      upstream.className = "meta-chip";
    }
    if (project.notes && project.notes !== "Upcoming.") {
      var note = addText(chips, "span", project.notes);
      note.className = "meta-chip";
    }
    if (chips.childNodes.length) {
      card.appendChild(chips);
    }
    var summary = addText(card, "p", project.description || "");
    summary.className = "card-summary";
    var hasLicense = typeof project.license === "string" && project.license;
    if (hasLicense || project.url) {
      var license = addText(
        card,
        "p",
        hasLicense
          ? "License: " + project.license
          : "License: See project repository"
      );
      license.className = "card-license";
    }
    if (!project.url && project.notes !== "Public release planned.") {
      addText(card, "p", "Not public yet").className = "card-unpublished";
    }
    if (project.url) {
      var link = document.createElement("a");
      link.href = project.url;
      link.className = "btn btn-secondary card-link";
      link.textContent = "View on GitHub";
      card.appendChild(link);
    }
    return card;
  }

  function ensureControls(grid) {
    var form = document.getElementById("project-filters");
    if (!form) {
      form = document.createElement("form");
      form.id = "project-filters";
      form.setAttribute("action", "#projects");
      form.addEventListener("submit", function (event) {
        event.preventDefault();
      });

      var statusLabel = document.createElement("label");
      statusLabel.setAttribute("for", "status-filter");
      statusLabel.textContent = "Status";
      var status = document.createElement("select");
      status.id = "status-filter";
      var options = [
        ["all", "All statuses"],
        ["complete", "Complete"],
        ["in-progress", "In progress"],
        ["planned", "Planned"]
      ];
      var i;
      for (i = 0; i < options.length; i += 1) {
        var option = document.createElement("option");
        option.value = options[i][0];
        option.textContent = options[i][1];
        status.appendChild(option);
      }
      statusLabel.appendChild(status);

      var searchLabel = document.createElement("label");
      searchLabel.setAttribute("for", "project-search");
      searchLabel.textContent = "Search";
      var search = document.createElement("input");
      search.id = "project-search";
      search.type = "search";
      search.setAttribute("autocomplete", "off");
      searchLabel.appendChild(search);

      form.appendChild(statusLabel);
      form.appendChild(searchLabel);
      grid.parentNode.insertBefore(form, grid);
    }

    var empty = document.getElementById("projects-empty");
    if (!empty) {
      empty = document.createElement("p");
      empty.id = "projects-empty";
      empty.hidden = true;
      empty.textContent = "No projects match that filter.";
      grid.parentNode.insertBefore(empty, grid.nextSibling);
    }
    return form;
  }

  function matches(project, status, query) {
    if (status && status !== "all" && project.status !== status) {
      return false;
    }
    if (!query) {
      return true;
    }
    var name = (project.name || "").toLowerCase();
    var description = (project.description || "").toLowerCase();
    var upstream = (project.upstream || "").toLowerCase();
    var notes = (project.notes || "").toLowerCase();
    return name.indexOf(query) !== -1 || description.indexOf(query) !== -1 || upstream.indexOf(query) !== -1 || notes.indexOf(query) !== -1;
  }

  function ensureOtherEmpty(otherGrid) {
    var empty = document.getElementById("other-projects-empty");
    if (!empty) {
      empty = document.createElement("p");
      empty.id = "other-projects-empty";
      empty.hidden = true;
      empty.textContent = "No other projects match that filter.";
      otherGrid.parentNode.insertBefore(empty, otherGrid.nextSibling);
    }
    return empty;
  }

  var FEATURED_ORDER = ["darkcomb", "proof-ci", "library-of-truth", "the-hive"];

  function isFeaturedId(id) {
    var i;
    for (i = 0; i < FEATURED_ORDER.length; i += 1) {
      if (FEATURED_ORDER[i] === id) {
        return true;
      }
    }
    return false;
  }

  function ensureFeaturedEmpty(featuredGrid) {
    var empty = document.getElementById("featured-empty");
    if (!empty) {
      empty = document.createElement("p");
      empty.id = "featured-empty";
      empty.hidden = true;
      empty.textContent = "No featured projects match that filter.";
      featuredGrid.parentNode.insertBefore(empty, featuredGrid.nextSibling);
    }
    return empty;
  }

  function splitByCategory(projects, hasOtherGrid, hasFeaturedGrid) {
    var ports = [];
    var others = [];
    var featuredById = {};
    var i;
    for (i = 0; i < projects.length; i += 1) {
      var project = projects[i];
      var id = project.id || "";
      if (hasFeaturedGrid && isFeaturedId(id)) {
        featuredById[id] = project;
      } else if (hasOtherGrid && project.category === "other") {
        others.push(project);
      } else {
        ports.push(project);
      }
    }
    var featured = [];
    if (hasFeaturedGrid) {
      for (i = 0; i < FEATURED_ORDER.length; i += 1) {
        if (featuredById[FEATURED_ORDER[i]]) {
          featured.push(featuredById[FEATURED_ORDER[i]]);
        }
      }
    }
    return { ports: ports, others: others, featured: featured };
  }

  function paint(grid, empty, projects, status, query, limit) {
    grid.textContent = "";
    var shown = 0;
    var i;
    for (i = 0; i < projects.length; i += 1) {
      if (matches(projects[i], status, query)) {
        if (!limit || shown < limit) {
          grid.appendChild(renderCard(projects[i]));
          shown += 1;
        }
      }
    }
    empty.hidden = shown !== 0;
    // paint() clears the grid, so the panel is attached again after each draw.
    if (grid && grid.id === "featured-grid") {
      attachForgejoPanel(grid);
    }
    return shown;
  }

  function applyDarkcombCard(projects, card) {
    if (!card || card.id !== "darkcomb") {
      return;
    }
    var i;
    for (i = 0; i < projects.length; i += 1) {
      var project = projects[i];
      if (!project || project.id !== "darkcomb") {
        continue;
      }
      if (typeof card.description === "string") {
        project.description = card.description;
      }
      if (typeof card.url === "string") {
        project.url = card.url;
      }
      if (typeof card.notes === "string") {
        project.notes = card.notes;
      }
      return;
    }
  }

  function isPublishedCount(value) {
    return typeof value === "number" && isFinite(value) && Math.floor(value) === value;
  }

  function statCardOf(node) {
    var card = node;
    while (card && !(card.classList && card.classList.contains("stat-card"))) {
      card = card.parentNode;
    }
    return card;
  }

  var COUNT_MS = 1100;
  var countObserver = null;
  var fuzzCounts = null;
  var spotlightCounted = false;
  var repaintProjects = null;

  function prefersReducedMotion() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function countTarget(node) {
    var target = parseInt(node.getAttribute("data-count"), 10);
    return isPublishedCount(target) ? target : null;
  }

  function formatCount(node, value) {
    if (node.getAttribute("data-count-format") === "n/n") {
      return value + "/" + value;
    }
    return formatNumber(value);
  }

  function finishCount(node) {
    var target = countTarget(node);
    if (target !== null) {
      node.textContent = formatCount(node, target);
    }
    node.setAttribute("data-counted", "true");
  }

  function animateCount(node) {
    var target = countTarget(node);
    if (target === null) {
      return;
    }
    var start = null;
    function step(now) {
      if (start === null) {
        start = now;
      }
      var t = Math.min(1, (now - start) / COUNT_MS);
      var eased = 1 - Math.pow(1 - t, 3);
      if (node.id === "hero-gnu-tools") {
        var currentTarget = countTarget(node);
        if (currentTarget !== null) {
          target = currentTarget;
        }
      }
      node.textContent = formatCount(node, Math.round(target * eased));
      if (t < 1) {
        window.requestAnimationFrame(step);
      } else {
        finishCount(node);
      }
    }
    window.requestAnimationFrame(step);
  }

  function watchCount(node) {
    if (!node || countTarget(node) === null) {
      return;
    }
    if (node.getAttribute("data-counted") === "true") {
      finishCount(node);
      return;
    }
    if (prefersReducedMotion() || !("IntersectionObserver" in window) || !window.requestAnimationFrame) {
      finishCount(node);
      return;
    }
    if (!countObserver) {
      countObserver = new IntersectionObserver(function (entries) {
        var i;
        for (i = 0; i < entries.length; i += 1) {
          if (entries[i].isIntersecting) {
            countObserver.unobserve(entries[i].target);
            entries[i].target.setAttribute("data-counted", "true");
            if (entries[i].target.getAttribute("data-spotlight") === "true") {
              spotlightCounted = true;
            }
            animateCount(entries[i].target);
          }
        }
      }, { threshold: 0.4 });
    }
    countObserver.observe(node);
  }

  function initCounts() {
    var nodes = document.querySelectorAll("[data-count]");
    var i;
    for (i = 0; i < nodes.length; i += 1) {
      var card = statCardOf(nodes[i]);
      if (!card || !card.hidden) {
        watchCount(nodes[i]);
      }
    }
  }

  var feedUpdatedAt = {};

  function recordFeedUpdate(feed, data) {
    var value = null;
    if (
      data &&
      typeof data === "object" &&
      !Array.isArray(data) &&
      typeof data.updated_at === "string" &&
      data.updated_at.replace(/^\s+|\s+$/g, "") !== "" &&
      isFinite(Date.parse(data.updated_at))
    ) {
      value = data.updated_at;
    }
    feedUpdatedAt[feed] = value;
  }

  function showUpdated() {
    var node = document.getElementById("hero-updated");
    if (!node) {
      return;
    }
    var updated = feedUpdatedAt.fuzz;
    if (updated) {
      node.textContent = "Fuzz data updated " + formatUtcTimestamp(updated);
      node.hidden = false;
      return;
    }
    node.textContent = "";
    node.hidden = true;
  }

  function showGnuToolsCount(projects) {
    var node = document.getElementById("hero-gnu-tools");
    if (!node || !Array.isArray(projects)) {
      return;
    }
    var count = 0;
    var i;
    for (i = 0; i < projects.length; i += 1) {
      var project = projects[i];
      if (project && isPublishedText(project.upstream)) {
        count += 1;
      }
    }
    if (count > 0) {
      node.setAttribute("data-count", String(count));
      node.textContent = formatCount(node, count);
    }
  }

  function showGnuCompleteCount(projects) {
    var node = document.getElementById("hero-gnu-complete");
    if (!node || !Array.isArray(projects)) {
      return;
    }
    var total = 0;
    var complete = 0;
    for (var i = 0; i < projects.length; i += 1) {
      var project = projects[i];
      if (project && project.category !== "other") {
        total += 1;
        if (project.status === "complete") {
          complete += 1;
        }
      }
    }
    var card = statCardOf(node);
    if (card) {
      card.hidden = total === 0;
    }
    node.textContent = formatNumber(complete) + " of " + formatNumber(total);
  }

  function setPublishedCount(id, value) {
    var node = document.getElementById(id);
    if (!node) {
      return false;
    }
    var card = statCardOf(node);
    if (!isPublishedCount(value)) {
      if (card) {
        card.hidden = true;
      }
      return false;
    }
    node.textContent = formatNumber(value);
    node.setAttribute("data-count", String(value));
    if (card) {
      card.hidden = false;
    }
    watchCount(node);
    return true;
  }

  function showFuzzWaiting(show) {
    var waiting = document.getElementById("fuzz-waiting");
    if (waiting) {
      waiting.hidden = !show;
    }
  }

  function setFeedStatus(id, text) {
    var status = document.getElementById(id);
    if (status) {
      status.textContent = text;
      status.hidden = !text;
    }
  }

  function makeWaitingCard(title, copy) {
    var card = document.createElement("div");
    card.className = "waiting-card";
    var icon = document.createElement("span");
    icon.className = "hex-icon";
    icon.setAttribute("aria-hidden", "true");
    card.appendChild(icon);
    var heading = addText(card, "p", title);
    heading.className = "waiting-title";
    var line = addText(card, "p", copy);
    line.className = "waiting-copy";
    return card;
  }

  function renderCaught(entries) {
    var list = document.getElementById("caught-list");
    if (!list) {
      return;
    }
    var valid = [];
    var i;
    if (entries && typeof entries.length === "number") {
      for (i = 0; i < entries.length; i += 1) {
        var entry = entries[i];
        if (!entry || typeof entry.text !== "string" || entry.text === "") {
          continue;
        }
        if (typeof entry.url !== "string" || entry.url.indexOf("https://") !== 0) {
          continue;
        }
        valid.push(entry);
      }
    }
    list.textContent = "";
    if (!valid.length) {
      list.appendChild(makeWaitingCard(
        "First catch lands soon",
        "When a published bug has a link you can open and check, it will show up here."
      ));
      return;
    }
    for (i = 0; i < valid.length; i += 1) {
      var line = document.createElement("p");
      var link = document.createElement("a");
      link.href = valid[i].url;
      link.textContent = valid[i].text;
      line.appendChild(link);
      if (/\/commits\/[^/?#]+\?/.test(valid[i].url)) {
        addText(line, "span", " (search repository history)").className = "caught-history-label";
      }
      list.appendChild(line);
    }
  }

  function dataUrl(name) {
    // Pages under a top-level directory such as /projects/ sit one level down.
    var path = window.location.pathname.replace(/index\.html$/, "");
    var parts = path.split("/").filter(function (part) {
      return part !== "";
    });
    var depth = parts.length;
    if (path.charAt(path.length - 1) !== "/" && parts.length && /\.[a-z0-9]+$/i.test(parts[parts.length - 1])) {
      depth -= 1;
    }
    var prefix = "";
    for (var i = 0; i < depth; i += 1) {
      prefix += "../";
    }
    return prefix + "data/" + name;
  }

  function isProjectsPage() {
    return !!document.body && document.body.classList.contains("projects-page");
  }

  function loadCaught() {
    if (!document.getElementById("caught-list")) {
      return;
    }
    fetch(dataUrl("caught.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("caught missing");
        }
        return response.json();
      })
      .then(function (data) {
        renderCaught(data && data.entries);
        proofCaught = data && Array.isArray(data.entries) ? data.entries : null;
        renderProofSummary();
      })
      .catch(function () {
        renderCaught(null);
        proofCaught = null;
        renderProofSummary();
      });
  }

  function loadFuzzCounts() {
    setFeedStatus("fuzz-status", "Loading...");
    var fuzzIds = [
      "hero-fuzz-corpus",
      "hero-updated",
      "fuzz-waiting",
      "fuzz-corpus",
      "fuzz-crash-hang",
      "fuzz-disagreements",
      "featured-spotlight",
      "proof-summary",
      "telemetry-nightly",
      "telemetry-coverage",
      "telemetry-parity"
    ];
    var used = false;
    for (var f = 0; f < fuzzIds.length; f += 1) {
      if (document.getElementById(fuzzIds[f])) {
        used = true;
        break;
      }
    }
    if (!used) {
      return;
    }
    fetch(dataUrl("darkcomb-counts.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("counts missing");
        }
        return response.json();
      })
      .then(function (counts) {
        setFeedStatus("fuzz-status", "");
        recordFeedUpdate("fuzz", counts);
        showUpdated();
        if (!counts) {
          showFuzzWaiting(true);
          renderTelemetry(null);
          return;
        }
        var shown = isPublishedCount(counts.corpus) || isPublishedCount(counts.crash_and_hang_files) || isPublishedCount(counts.disagreements);
        setPublishedCount("hero-fuzz-corpus", counts.corpus);
        showFuzzWaiting(!shown);
        fuzzCounts = counts;
        renderTelemetry(counts);
        if (repaintProjects) {
          repaintProjects();
        }
      })
      .catch(function () {
        // A missing counts file keeps the stat cards hidden.
        recordFeedUpdate("fuzz", null);
        showUpdated();
        showFuzzWaiting(false);
        setFeedStatus("fuzz-status", "Fuzz data is unavailable right now. Try again later.");
        renderTelemetry(null);
      });
  }

  function loadDarkcombCard(projects) {
    return fetch(dataUrl("darkcomb-card.json"))
      .then(function (response) {
        if (!response.ok) {
          return null;
        }
        return response.json();
      })
      .then(function (card) {
        applyDarkcombCard(projects, card);
        return projects;
      })
      .catch(function () {
        return projects;
      });
  }

  var CRASH_CAPTION =
    "These are the files saved by fuzzing because they caused a crash or a hang. Several files can come from the same bug, so the number is not a count of separate bugs, and the count itself does not say how many are fixed.";

  function crashCaption(className) {
    var note = document.createElement("p");
    note.className = className;
    note.textContent = CRASH_CAPTION;
    return note;
  }

  var SPOTLIGHT_FIELDS = [
    ["corpus", "Fuzz corpus files"],
    ["crash_and_hang_files", "Crash and hang files"],
    ["disagreements", "C vs Rust disagreements"]
  ];

  function buildSpotlightStats(counts) {
    if (!counts) {
      return null;
    }
    var group = document.createElement("div");
    group.className = "spotlight-stats";
    var i;
    for (i = 0; i < SPOTLIGHT_FIELDS.length; i += 1) {
      var value = counts[SPOTLIGHT_FIELDS[i][0]];
      if (!isPublishedCount(value)) {
        continue;
      }
      var tile = document.createElement("div");
      tile.className = "spotlight-stat";
      var number = addText(tile, "strong", formatNumber(value));
      number.className = "spotlight-value";
      number.setAttribute("data-count", String(value));
      number.setAttribute("data-spotlight", "true");
      if (spotlightCounted) {
        number.setAttribute("data-counted", "true");
      }
      var label = addText(tile, "span", SPOTLIGHT_FIELDS[i][1]);
      label.className = "spotlight-label";
      group.appendChild(tile);
    }
    if (isPublishedCount(counts.crash_and_hang_files)) {
      var note = crashCaption("crash-caption crash-caption-spotlight");
      group.appendChild(note);
    }
    return group.childNodes.length ? group : null;
  }

  function paintSpotlight(container, project, status, query) {
    container.textContent = "";
    if (!project || !matches(project, status, query)) {
      return false;
    }
    var card = renderCard(project);
    card.className = "project-card spotlight-card";
    var copy = document.createElement("div");
    copy.className = "spotlight-copy";
    while (card.firstChild) {
      copy.appendChild(card.firstChild);
    }
    card.appendChild(copy);
    if (fuzzCounts && typeof fuzzCounts.target === "string" && fuzzCounts.target.replace(/^\s+|\s+$/g, "") !== "") {
      var target = document.createElement("p");
      target.className = "spotlight-target";
      target.textContent = "Fuzz target: GNU " + fuzzCounts.target;
      var link = copy.querySelector(".card-link");
      copy.insertBefore(target, link);
    }
    var stats = buildSpotlightStats(fuzzCounts);
    if (stats) {
      card.appendChild(stats);
    }
    container.appendChild(card);
    if (stats) {
      var values = stats.querySelectorAll("[data-count]");
      var i;
      for (i = 0; i < values.length; i += 1) {
        watchCount(values[i]);
      }
    }
    return true;
  }

  function bindFilters(grid, projects, otherGrid) {
    var form = ensureControls(grid);
    var empty = document.getElementById("projects-empty");
    var featuredGrid = document.getElementById("featured-grid");
    var groups = splitByCategory(projects, !!otherGrid, !!featuredGrid);
    var otherEmpty = otherGrid ? ensureOtherEmpty(otherGrid) : null;
    var featuredEmpty = featuredGrid ? ensureFeaturedEmpty(featuredGrid) : null;
    var search = document.getElementById("project-search");
    var spotlight = document.getElementById("featured-spotlight");
    var spotlightProject = null;
    var featuredRest = groups.featured;
    if (spotlight) {
      featuredRest = [];
      var k;
      for (k = 0; k < groups.featured.length; k += 1) {
        if (groups.featured[k].id === "darkcomb") {
          spotlightProject = groups.featured[k];
        } else {
          featuredRest.push(groups.featured[k]);
        }
      }
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
    });

    function currentStatus() {
      var chosen = form.querySelector('input[name="status"]:checked');
      if (chosen) {
        return chosen.value;
      }
      var legacy = document.getElementById("status-filter");
      return legacy ? legacy.value : "all";
    }

    function currentQuery() {
      if (!search) {
        return "";
      }
      return search.value.replace(/^\s+|\s+$/g, "").toLowerCase();
    }

    function update() {
      var status = currentStatus();
      var query = currentQuery();
      var spotlightShown = spotlight ? paintSpotlight(spotlight, spotlightProject, status, query) : false;
      var featuredShown = 0;
      if (featuredGrid && featuredEmpty) {
        featuredShown = paint(featuredGrid, featuredEmpty, featuredRest, status, query);
      }
      var preview = !isProjectsPage() && (!status || status === "all") && !query;
      var ports = groups.ports;
      if (preview) {
        ports = groups.ports.filter(function (project) {
          return project.status === "complete";
        }).concat(groups.ports.filter(function (project) {
          return project.status !== "complete";
        }));
      }
      var portsShown = paint(grid, empty, ports, status, query, preview ? 6 : 0);
      var otherShown = 0;
      if (otherGrid && otherEmpty) {
        otherShown = paint(otherGrid, otherEmpty, groups.others, status, query, preview ? 3 : 0);
      }
      var anyMatch = spotlightShown || featuredShown || portsShown || otherShown;
      if (featuredEmpty) {
        featuredEmpty.hidden = true;
      }
      if (otherEmpty) {
        otherEmpty.hidden = true;
      }
      empty.hidden = !!anyMatch;
    }

    form.addEventListener("change", update);
    if (search) {
      search.addEventListener("input", update);
    }
    repaintProjects = update;
    grid.removeAttribute("data-projects-loading");
    if (otherGrid) {
      otherGrid.removeAttribute("data-projects-loading");
    }
    update();
  }

  function isPublishedNumber(value) {
    return typeof value === "number" && isFinite(value) && value >= 0;
  }

  function isPublishedText(value) {
    return typeof value === "string" && value.replace(/^\s+|\s+$/g, "") !== "";
  }

  function formatNumber(value) {
    var rounded = Math.round(value * 100) / 100;
    return String(rounded).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function addStatTile(strip, value, label) {
    var card = document.createElement("article");
    card.className = "stat-card";
    var number = addText(card, "strong", value);
    number.className = "stat-value";
    var caption = addText(card, "span", label);
    caption.className = "stat-label";
    strip.appendChild(card);
  }

  function renderNightly(counts) {
    var block = document.getElementById("telemetry-nightly");
    var strip = document.getElementById("telemetry-nightly-stats");
    var historyBox = document.getElementById("telemetry-history");
    if (!block || !strip || !historyBox) {
      return;
    }
    strip.textContent = "";
    historyBox.textContent = "";
    var shown = false;
    if (counts && isPublishedNumber(counts.cumulative_fuzz_hours)) {
      addStatTile(strip, formatNumber(counts.cumulative_fuzz_hours), "Cumulative fuzz hours");
      shown = true;
    }
    var shards = counts && counts.nightly_shards;
    if (shards && typeof shards === "object") {
      var shardFields = [
        ["c_afl", "Nightly shards, C AFL"],
        ["compare", "Nightly shards, C vs Rust compare"],
        ["rust_cargo_fuzz", "Nightly shards, Rust cargo-fuzz"]
      ];
      var i;
      for (i = 0; i < shardFields.length; i += 1) {
        var shardValue = shards[shardFields[i][0]];
        if (isPublishedCount(shardValue)) {
          addStatTile(strip, formatNumber(shardValue), shardFields[i][1]);
          shown = true;
        }
      }
    }
    var history = counts && counts.history;
    var rows = [];
    if (history && typeof history.length === "number") {
      var h;
      for (h = 0; h < history.length; h += 1) {
        var row = history[h];
        if (!row || !isPublishedText(row.date)) {
          continue;
        }
        if (!isPublishedCount(row.corpus) && !isPublishedCount(row.crashes)) {
          continue;
        }
        rows.push(row);
      }
    }
    if (rows.length) {
      var table = document.createElement("table");
      table.className = "telemetry-table";
      var caption = addText(table, "caption", "Corpus growth over time");
      caption.className = "telemetry-caption";
      var head = document.createElement("thead");
      var headRow = document.createElement("tr");
      var headers = ["Date", "Corpus files", "Crash and hang files"];
      var c;
      for (c = 0; c < headers.length; c += 1) {
        var th = addText(headRow, "th", headers[c]);
        th.setAttribute("scope", "col");
      }
      head.appendChild(headRow);
      table.appendChild(head);
      var body = document.createElement("tbody");
      for (h = 0; h < rows.length; h += 1) {
        var tr = document.createElement("tr");
        var dateCell = addText(tr, "th", rows[h].date);
        dateCell.setAttribute("scope", "row");
        addText(tr, "td", isPublishedCount(rows[h].corpus) ? formatNumber(rows[h].corpus) : "");
        addText(tr, "td", isPublishedCount(rows[h].crashes) ? formatNumber(rows[h].crashes) : "");
        body.appendChild(tr);
      }
      table.appendChild(body);
      historyBox.appendChild(table);
      historyBox.appendChild(crashCaption("crash-caption crash-caption-history"));
      shown = true;
    }
    historyBox.hidden = !rows.length;
    strip.hidden = strip.childNodes.length === 0;
    block.hidden = !shown;
  }

  var proofCounts = null;
  var proofReceipts = null;

  var proofProjects = null;
  var proofCaught = null;

  function derivedProofTiles(totals) {
    var tiles = [];
    var i;
    if (Array.isArray(proofProjects)) {
      var total = 0;
      var complete = 0;
      for (i = 0; i < proofProjects.length; i += 1) {
        var project = proofProjects[i];
        if (project && isPublishedText(project.upstream)) {
          total += 1;
          if (project.status === "complete") {
            complete += 1;
          }
        }
      }
      if (total > 0) {
        tiles.push(["GNU ports complete", formatNumber(complete) + " of " + formatNumber(total)]);
      }
    }
    if (Array.isArray(proofCaught)) {
      var caught = 0;
      for (i = 0; i < proofCaught.length; i += 1) {
        var entry = proofCaught[i];
        if (entry && typeof entry.text === "string" && entry.text !== "" &&
            typeof entry.url === "string" && entry.url.indexOf("https://") === 0) {
          caught += 1;
        }
      }
      tiles.push(["Published bugs caught", formatNumber(caught)]);
    }
    if (isNonNegativeInteger(totals.passed) && isNonNegativeInteger(totals.judged) && totals.judged > 0) {
      var rate = Math.round(totals.passed / totals.judged * 1000) / 10;
      tiles.push(["Receipt pass rate", formatNumber(rate) + "%"]);
    }
    if (contributionsAreValid(forgejoContributions)) {
      var dayMs = 86400000;
      var end = Date.parse(forgejoContributions.range_end + "T00:00:00Z");
      var start = end - 29 * dayMs;
      var recent = 0;
      var longest = 0;
      var current = 0;
      var previous = null;
      var days = forgejoContributions.days;
      for (i = 0; i < days.length; i += 1) {
        var time = Date.parse(days[i].date + "T00:00:00Z");
        if (time >= start && time <= end) {
          recent += days[i].contributions;
        }
        current = previous !== null && time - previous === dayMs ? current + 1 : 1;
        if (current > longest) {
          longest = current;
        }
        previous = time;
      }
      tiles.push(["Forgejo contributions, last 30 days", formatNumber(recent)]);
      if (days.length) {
        tiles.push(["Longest active streak", formatNumber(longest) + (longest === 1 ? " day" : " days")]);
      }
    }
    return tiles;
  }

  function renderProofSummary() {
    var grid = document.getElementById("proof-summary");
    if (!grid) {
      return;
    }
    grid.textContent = "";
    var counts = proofCounts && typeof proofCounts === "object" ? proofCounts : {};
    var coverage = counts.coverage && typeof counts.coverage === "object" ? counts.coverage : {};
    var parity = counts.diff_parity && typeof counts.diff_parity === "object" ? counts.diff_parity : {};
    var totals = proofReceipts && proofReceipts.totals && typeof proofReceipts.totals === "object" ? proofReceipts.totals : {};
    var fields = [
      ["Fuzz corpus files", counts.corpus, false],
      ["Crash and hang files", counts.crash_and_hang_files, false],
      ["C vs Rust disagreements", counts.disagreements, false],
      ["Coverage from GNU's official test suite", coverage.gnu_suite_pct, true],
      ["Coverage from the darkcomb corpus", coverage.darkcomb_corpus_pct, true],
      ["Inputs cross-checked, C vs Rust", parity.checked, false],
      ["C vs Rust agreement", parity.agreement_pct, true],
      ["Port differences caught and fixed", parity.port_bugs_fixed, false],
      ["Pull requests judged", totals.judged, false],
      ["Pull requests passed", totals.passed, false],
      ["Pull requests rejected", totals.rejected, false]
    ];
    var i;
    for (i = 0; i < fields.length; i += 1) {
      var value = fields[i][1];
      var percent = fields[i][2];
      if (percent ? !isPublishedNumber(value) : !isPublishedCount(value)) {
        continue;
      }
      var tile = document.createElement("article");
      tile.className = "proof-summary-tile";
      addText(tile, "span", fields[i][0]).className = "proof-summary-label";
      addText(tile, "strong", formatNumber(value) + (percent ? "%" : "")).className = "proof-summary-value";
      grid.appendChild(tile);
    }
    var derived = derivedProofTiles(totals);
    for (i = 0; i < derived.length; i += 1) {
      var derivedTile = document.createElement("article");
      derivedTile.className = "proof-summary-tile";
      addText(derivedTile, "span", derived[i][0]).className = "proof-summary-label";
      addText(derivedTile, "strong", derived[i][1]).className = "proof-summary-value";
      grid.appendChild(derivedTile);
    }
    grid.hidden = grid.childNodes.length === 0;
    var proofNote = document.getElementById("proof-crash-note");
    if (proofNote) {
      var showNote = isPublishedCount(counts.crash_and_hang_files);
      proofNote.textContent = showNote ? CRASH_CAPTION : "";
      proofNote.hidden = !showNote;
    }
  }

  function renderProofMeta(counts) {
    var meta = document.getElementById("proof-summary-meta");
    if (!meta) {
      return;
    }
    meta.textContent = "";
    if (counts && isPublishedText(counts.updated_at)) {
      meta.appendChild(document.createTextNode("Fuzz data updated " + formatUtcTimestamp(counts.updated_at)));
      if (isPublishedText(counts.source_url) && counts.source_url.indexOf("https://") === 0) {
        meta.appendChild(document.createTextNode(" "));
        var link = addText(meta, "a", "View the run");
        link.href = counts.source_url;
      }
    }
    meta.hidden = meta.childNodes.length === 0;
  }

  function renderTelemetry(counts) {
    proofCounts = counts || null;
    renderProofSummary();
    renderProofMeta(counts);
    renderNightly(counts);
  }

  function formatUtcTimestamp(value) {
    if (!isPublishedText(value)) {
      return "";
    }
    var parsed = Date.parse(value);
    if (!isFinite(parsed)) {
      return value;
    }
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
      timeZoneName: "short"
    }).format(new Date(parsed));
  }

  function receiptResultParts(result) {
    if (!isPublishedText(result)) {
      return { badge: "", detail: "" };
    }
    if (result.indexOf("PASS") === 0) {
      return { badge: "PASS", detail: result.slice(4).replace(/^\s+/, "") };
    }
    if (result.indexOf("FAIL") === 0) {
      return { badge: "FAIL", detail: result.slice(4).replace(/^\s+/, "") };
    }
    return { badge: "", detail: result };
  }

  function receiptRow(entry) {
    var item = document.createElement("li");
    item.className = "receipt-row";
    if (isPublishedText(entry.commit)) {
      var commitCell = document.createElement("span");
      commitCell.className = "receipt-commit";
      if (isPublishedText(entry.commit_url) && entry.commit_url.indexOf("https://") === 0) {
        var commitLink = addText(commitCell, "a", entry.commit);
        commitLink.href = entry.commit_url;
        if (/\/commits\/[^/?#]+\/?(?:[?#]|$)/.test(entry.commit_url)) {
          var historyLabel = addText(commitLink, "span", "repository history");
          historyLabel.className = "receipt-history-label";
        }
      } else {
        commitCell.textContent = entry.commit;
      }
      item.appendChild(commitCell);
    }
    var parts = receiptResultParts(entry.result);
    if (parts.badge) {
      var badge = addText(item, "span", parts.badge);
      badge.className = "receipt-badge receipt-badge-" + parts.badge.toLowerCase();
    }
    if (isPublishedText(entry.suite)) {
      var check = addText(item, "span", entry.suite);
      check.className = "receipt-check";
    }
    if (isPublishedText(parts.detail)) {
      var detail = addText(item, "span", parts.detail);
      detail.className = "receipt-detail";
    }
    if (isPublishedText(entry.timestamp)) {
      var time = document.createElement("time");
      time.className = "receipt-time";
      time.setAttribute("datetime", entry.timestamp);
      time.textContent = formatUtcTimestamp(entry.timestamp);
      item.appendChild(time);
    }
    return item;
  }

  function renderReceipts(data) {
    var feed = document.getElementById("receipts-feed");
    var waiting = document.getElementById("receipt-waiting");
    if (!feed) {
      return;
    }
    feed.textContent = "";
    var totals = data && data.totals;
    var hasTotals = false;
    var i;
    if (totals && typeof totals === "object") {
      hasTotals = isPublishedCount(totals.judged) || isPublishedCount(totals.passed) || isPublishedCount(totals.rejected);
    }
    proofReceipts = data || null;
    renderProofSummary();
    var entries = data && data.entries;
    var valid = [];
    if (entries && typeof entries.length === "number") {
      for (i = 0; i < entries.length; i += 1) {
        var entry = entries[i];
        if (!entry || typeof entry !== "object") {
          continue;
        }
        if (!isPublishedText(entry.repo) && !isPublishedText(entry.commit)) {
          continue;
        }
        valid.push(entry);
      }
    }
    if (valid.length > 10) {
      valid = valid.slice(0, 10);
    }
    var shown = hasTotals || valid.length > 0;
    if (valid.length) {
      var disclosure = document.createElement("details");
      disclosure.className = "receipts-disclosure";
      var summary = document.createElement("summary");
      var closedLabel = valid.length === 1 ? "Show 1 recent receipt" : "Show " + valid.length + " recent receipts";
      var closed = addText(summary, "span", closedLabel);
      closed.className = "receipts-summary-closed";
      var opened = addText(summary, "span", "Hide recent receipts");
      opened.className = "receipts-summary-open";
      disclosure.appendChild(summary);
      var ledger = document.createElement("div");
      ledger.className = "receipts-ledger";
      var groups = [];
      var groupAt = {};
      var g;
      for (g = 0; g < valid.length; g += 1) {
        var repoName = isPublishedText(valid[g].repo) ? valid[g].repo : "";
        if (!Object.prototype.hasOwnProperty.call(groupAt, repoName)) {
          groupAt[repoName] = groups.length;
          groups.push({ name: repoName, entries: [] });
        }
        groups[groupAt[repoName]].entries.push(valid[g]);
      }
      for (g = 0; g < groups.length; g += 1) {
        var section = document.createElement("section");
        section.className = "receipts-group";
        var heading = document.createElement("h4");
        heading.className = "receipts-group-title";
        if (isPublishedText(groups[g].name)) {
          addText(heading, "span", groups[g].name);
        }
        var countNode = addText(heading, "span", String(groups[g].entries.length));
        countNode.className = "receipts-group-count";
        section.appendChild(heading);
        var list = document.createElement("ul");
        var e;
        for (e = 0; e < groups[g].entries.length; e += 1) {
          list.appendChild(receiptRow(groups[g].entries[e]));
        }
        section.appendChild(list);
        ledger.appendChild(section);
      }
      disclosure.appendChild(ledger);
      feed.appendChild(disclosure);
    }
    if (shown && data && isPublishedText(data.updated_at)) {
      addText(feed, "p", "Last updated " + formatUtcTimestamp(data.updated_at)).className = "telemetry-meta";
    }
    feed.hidden = !shown;
    if (waiting) {
      waiting.hidden = shown;
    }
  }

  function loadReceipts() {
    if (!document.getElementById("receipts-feed")) {
      return;
    }
    setFeedStatus("receipt-status", "Loading...");
    fetch(dataUrl("receipts.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("receipts missing");
        }
        return response.json();
      })
      .then(function (data) {
        setFeedStatus("receipt-status", "");
        recordFeedUpdate("receipts", data);
        showUpdated();
        renderReceipts(data);
      })
      .catch(function () {
        renderReceipts(null);
        var waiting = document.getElementById("receipt-waiting");
        if (waiting) {
          waiting.hidden = true;
        }
        setFeedStatus("receipt-status", "Receipts are unavailable right now. Try again later.");
      });
  }

  var FORGEJO_CONTRIB_LABEL = "Forgejo contributions in the last 12 months";
  var forgejoContributions = null;

  function isNonNegativeInteger(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 && Math.floor(value) === value;
  }

  function isIsoDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return false;
    }
    var parts = value.split("-");
    var year = Number(parts[0]);
    var month = Number(parts[1]);
    var day = Number(parts[2]);
    var date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  }

  function contributionsAreValid(data) {
    var i;
    var previous = "";
    var sum = 0;
    var day;
    if (!data || typeof data !== "object") {
      return false;
    }
    if (data.schema !== "beehive-oss-site.forgejo-contributions.v1") {
      return false;
    }
    if (!isNonNegativeInteger(data.total_contributions)) {
      return false;
    }
    if (!isIsoDate(data.range_start) || !isIsoDate(data.range_end) || data.range_start > data.range_end) {
      return false;
    }
    if (typeof data.updated_at !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(data.updated_at)) {
      return false;
    }
    if (!Array.isArray(data.days)) {
      return false;
    }
    for (i = 0; i < data.days.length; i += 1) {
      day = data.days[i];
      if (!day || typeof day !== "object") {
        return false;
      }
      if (!isIsoDate(day.date) || day.date <= previous) {
        return false;
      }
      if (day.date < data.range_start || day.date > data.range_end) {
        return false;
      }
      if (!isNonNegativeInteger(day.contributions) || day.contributions < 1) {
        return false;
      }
      previous = day.date;
      sum += day.contributions;
    }
    if (sum !== data.total_contributions) {
      return false;
    }
    if (data.active_days !== undefined && data.active_days !== data.days.length) {
      return false;
    }
    return true;
  }

  function utcIso(date) {
    var month = date.getUTCMonth() + 1;
    var day = date.getUTCDate();
    return date.getUTCFullYear() + "-" + (month < 10 ? "0" : "") + month + "-" + (day < 10 ? "0" : "") + day;
  }

  function heatColor(count, max) {
    var mix;
    if (!count || !max) {
      return "color-mix(in srgb, var(--gold) 10%, var(--border))";
    }
    mix = Math.round(28 + (count / max) * 72);
    if (mix > 100) {
      mix = 100;
    }
    return "color-mix(in srgb, var(--gold) " + String(mix) + "%, var(--border))";
  }

  function buildHeatmap(data, formatted) {
    var start = new Date(data.range_start + "T00:00:00Z");
    var end = new Date(data.range_end + "T00:00:00Z");
    var span = Math.round((end.getTime() - start.getTime()) / 86400000);
    var weeks = Math.ceil((start.getUTCDay() + span + 1) / 7);
    var counts = {};
    var max = 0;
    var i;
    var cursor;
    var w;
    var d;
    var iso;
    var count;
    var cell;
    var heatmap;
    if (weeks < 1 || weeks > 62) {
      return null;
    }
    for (i = 0; i < data.days.length; i += 1) {
      counts[data.days[i].date] = data.days[i].contributions;
      if (data.days[i].contributions > max) {
        max = data.days[i].contributions;
      }
    }
    heatmap = document.createElement("div");
    heatmap.className = "contrib-heatmap";
    heatmap.setAttribute("role", "img");
    heatmap.setAttribute("aria-label", FORGEJO_CONTRIB_LABEL + ": " + formatted);
    heatmap.style.aspectRatio = String(weeks) + " / 7";
    cursor = new Date(start.getTime());
    cursor.setUTCDate(cursor.getUTCDate() - cursor.getUTCDay());
    for (w = 0; w < weeks; w += 1) {
      for (d = 0; d < 7; d += 1) {
        iso = utcIso(cursor);
        count = Object.prototype.hasOwnProperty.call(counts, iso) ? counts[iso] : 0;
        cell = document.createElement("span");
        cell.className = "contrib-day";
        cell.style.background = heatColor(iso >= data.range_start && iso <= data.range_end ? count : 0, max);
        if (iso >= data.range_start && iso <= data.range_end) {
          cell.setAttribute("title", iso + ": " + String(count));
        }
        heatmap.appendChild(cell);
        cursor.setUTCDate(cursor.getUTCDate() + 1);
      }
    }
    return heatmap;
  }

  function topContributionDays(days) {
    return days.slice().sort(function (a, b) {
      if (b.contributions !== a.contributions) {
        return b.contributions - a.contributions;
      }
      if (a.date < b.date) {
        return 1;
      }
      if (a.date > b.date) {
        return -1;
      }
      return 0;
    }).slice(0, 3);
  }

  function formatUtcDay(iso) {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
      year: "numeric"
    }).format(new Date(iso + "T00:00:00Z"));
  }

  function buildBestDays(days) {
    var top = topContributionDays(days);
    var block;
    var list;
    var i;
    var item;
    var time;
    var count;
    if (!top.length) {
      return null;
    }
    block = document.createElement("div");
    block.className = "contrib-best";
    addText(block, "p", "Best days").className = "contrib-best-label";
    list = document.createElement("ol");
    list.className = "contrib-best-list";
    for (i = 0; i < top.length; i += 1) {
      item = document.createElement("li");
      time = addText(item, "time", formatUtcDay(top[i].date));
      time.setAttribute("datetime", top[i].date);
      count = addText(item, "span", formatNumber(top[i].contributions) + (top[i].contributions === 1 ? " contribution" : " contributions"));
      count.className = "contrib-best-count";
      list.appendChild(item);
    }
    block.appendChild(list);
    return block;
  }

  function buildForgejoPanel(data) {
    var formatted = formatNumber(data.total_contributions);
    var panel = document.createElement("div");
    var tile = document.createElement("div");
    var number = addText(tile, "strong", formatted);
    var label = addText(tile, "span", FORGEJO_CONTRIB_LABEL);
    var heatmap = buildHeatmap(data, formatted);
    var updated = document.createElement("p");
    panel.className = "contrib-panel";
    panel.setAttribute("data-forgejo-contributions", "true");
    tile.className = "spotlight-stat";
    number.className = "spotlight-value";
    label.className = "spotlight-label";
    panel.appendChild(tile);
    if (isNonNegativeInteger(data.active_days)) {
      addText(tile, "span", formatNumber(data.active_days) + " active days").className = "contrib-active";
    }
    if (!heatmap) {
      return null;
    }
    panel.appendChild(heatmap);
    var bestDays = buildBestDays(data.days);
    if (bestDays) {
      panel.appendChild(bestDays);
    }
    updated.className = "contrib-updated";
    updated.textContent = "Last updated " + formatUtcTimestamp(data.updated_at);
    panel.appendChild(updated);
    return panel;
  }

  function attachForgejoPanel(grid) {
    var card;
    var panel;
    if (!contributionsAreValid(forgejoContributions)) {
      return;
    }
    card = grid.querySelector('[data-project-id="proof-ci"]');
    if (!card || card.querySelector("[data-forgejo-contributions]")) {
      return;
    }
    panel = buildForgejoPanel(forgejoContributions);
    if (panel) {
      card.appendChild(panel);
    }
  }

  function loadForgejoContributions() {
    if (!document.getElementById("featured-grid") && !document.getElementById("proof-summary")) {
      return;
    }
    fetch(dataUrl("forgejo-contributions.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("contributions missing");
        }
        return response.json();
      })
      .then(function (data) {
        var grid;
        recordFeedUpdate("contributions", data);
        showUpdated();
        if (!contributionsAreValid(data)) {
          forgejoContributions = null;
          renderProofSummary();
          return;
        }
        forgejoContributions = data;
        renderProofSummary();
        grid = document.getElementById("featured-grid");
        if (grid) {
          attachForgejoPanel(grid);
        }
      })
      .catch(function () {
        // Missing or invalid data leaves the CI/CD card unchanged.
        forgejoContributions = null;
        renderProofSummary();
      });
  }

  ready(function () {
    document.documentElement.classList.add("js-ready");
    var initialLoading = document.querySelectorAll(".feed-loading");
    for (var loadingIndex = 0; loadingIndex < initialLoading.length; loadingIndex += 1) {
      initialLoading[loadingIndex].hidden = false;
    }
    initTheme();
    initCounts();
    if (!isProjectsPage()) {
      loadFuzzCounts();
      loadCaught();
      loadReceipts();
      loadForgejoContributions();
    }

    var grid = document.getElementById("projects-grid");
    if (!grid) {
      return;
    }
    var filters = document.getElementById("project-filters");
    if (filters) {
      filters.hidden = false;
    }
    fetch(dataUrl("projects.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("fetch failed");
        }
        return response.json();
      })
      .then(function (data) {
        var projects = data && data.projects;
        if (!projects) {
          throw new Error("missing projects");
        }
        proofProjects = projects;
        showGnuToolsCount(projects);
        showGnuCompleteCount(projects);
        renderProofSummary();
        if (isProjectsPage()) {
          return projects;
        }
        return loadDarkcombCard(projects);
      })
      .then(function (projects) {
        bindFilters(grid, projects, document.getElementById("other-projects-grid"));
      })
      .catch(function () {
        grid.removeAttribute("data-projects-loading");
        var otherLoading = document.getElementById("other-projects-grid");
        if (otherLoading) {
          otherLoading.removeAttribute("data-projects-loading");
        }
        var featuredLoading = document.querySelector("#featured-grid .feed-loading");
        if (featuredLoading) {
          featuredLoading.textContent = "Featured work is unavailable right now. Try again later.";
        }
        grid.textContent = "";
        addText(
          grid,
          "p",
          "The project list could not be loaded from the local data file."
        );
      });
  });
})();
