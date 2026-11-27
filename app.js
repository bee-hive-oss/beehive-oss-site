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

  function renderCard(project) {
    var card = document.createElement("article");
    card.className = "project-card";
    addText(card, "h3", project.name || "");
    addText(card, "p", project.description || "");
    addText(card, "p", "Upstream: " + (project.upstream || ""));
    addText(card, "p", "Status: " + (project.status || ""));
    if (project.notes) {
      addText(card, "p", project.notes);
    }
    if (project.url) {
      var link = document.createElement("a");
      link.href = project.url;
      link.textContent = project.name + " repository";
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
    return name.indexOf(query) !== -1 || description.indexOf(query) !== -1;
  }

  function paint(grid, empty, projects, status, query) {
    grid.textContent = "";
    var shown = 0;
    var i;
    for (i = 0; i < projects.length; i += 1) {
      if (matches(projects[i], status, query)) {
        grid.appendChild(renderCard(projects[i]));
        shown += 1;
      }
    }
    empty.hidden = shown !== 0;
  }

  function bindFilters(grid, projects) {
    var form = ensureControls(grid);
    var empty = document.getElementById("projects-empty");
    var status = document.getElementById("status-filter");
    var search = document.getElementById("project-search");

    function currentStatus() {
      return status ? status.value : "all";
    }

    function currentQuery() {
      if (!search) {
        return "";
      }
      return search.value.replace(/^\s+|\s+$/g, "").toLowerCase();
    }

    function update() {
      paint(grid, empty, projects, currentStatus(), currentQuery());
    }

    if (status) {
      status.addEventListener("change", update);
    }
    if (search) {
      search.addEventListener("input", update);
    }
    update();
  }

  ready(function () {
    document.documentElement.classList.add("js-ready");
    initTheme();

    var grid = document.getElementById("projects-grid");
    if (!grid) {
      return;
    }
    fetch("data/projects.json")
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
        bindFilters(grid, projects);
      })
      .catch(function () {
        grid.textContent = "";
        addText(
          grid,
          "p",
          "The project list could not be loaded from the local data file."
        );
      });
  });
})();
