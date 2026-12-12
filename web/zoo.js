"use strict";

/* Bug Zoo web UI — vanilla JS, no external resources.
 * Loads ../specimens/index.json. The canonical index is a JSON list of
 * specimen objects; an object of the form {"count": n, "specimens": [...]}
 * (what zoo.specimens.build_index returns) is accepted too.
 * All specimen text is escaped with escapeHtml before it reaches innerHTML. */

const INDEX_URL = "../specimens/index.json";

const STATUS_META = {
  "cured": { label: "Cured", icon: "\u2713", className: "badge-cured" },
  "uncured": { label: "Uncured", icon: "\u25CB", className: "badge-uncured" },
  "cured-by-hand": { label: "Cured by hand", icon: "\u270E", className: "badge-cured-by-hand" }
};

const state = {
  specimens: [],
  loaded: false,
  filter: "all",
  query: ""
};

const els = {
  main: document.getElementById("specimens"),
  resultsLine: document.getElementById("results-line"),
  search: document.getElementById("search"),
  filterButtons: Array.from(document.querySelectorAll(".filter-btn")),
  counts: {
    total: document.getElementById("count-total"),
    cured: document.getElementById("count-cured"),
    uncured: document.getElementById("count-uncured"),
    "cured-by-hand": document.getElementById("count-cured-by-hand"),
    reproduces: document.getElementById("count-reproduces")
  },
  filterCounts: Array.from(document.querySelectorAll("[data-count-for]"))
};

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function textOr(value, fallback) {
  const text = typeof value === "string" ? value.trim() : "";
  return text || fallback;
}

function normalizeIndex(data) {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object" && Array.isArray(data.specimens)) {
    return data.specimens;
  }
  throw new Error("Index JSON is neither a list nor an object with a specimens list.");
}

function statusMeta(status) {
  return STATUS_META[status] || {
    label: textOr(status, "Unknown status"),
    icon: "?",
    className: "badge-unknown"
  };
}

function reproducesHtml(specimen) {
  if (specimen.reproduces === true) {
    return '<p class="repro"><span class="repro-yes" aria-hidden="true">\u2713</span> ' +
      "Reproduces &mdash; its tests fail against the shipped module, as preserved.</p>";
  }
  if (specimen.reproduces === false) {
    return '<p class="repro"><span class="repro-no" aria-hidden="true">\u2715</span> ' +
      "Does not reproduce &mdash; its tests pass against the shipped module.</p>";
  }
  return '<p class="repro">Reproduction not recorded in the index.</p>';
}

function provenanceHtml(specimen) {
  const prov = (specimen.provenance && typeof specimen.provenance === "object")
    ? specimen.provenance : {};
  const project = textOr(prov.project, "Project not recorded");
  const reference = textOr(prov.reference, "");
  const note = textOr(prov.note, "");
  let html = '<p class="prov-project">' + escapeHtml(project) + "</p>";
  if (reference) html += "<p>" + escapeHtml(reference) + "</p>";
  if (note) html += '<p class="prov-note">' + escapeHtml(note) + "</p>";
  return html;
}

function cureHistoryHtml(specimen) {
  const history = Array.isArray(specimen.cure_history) ? specimen.cure_history : [];
  if (history.length === 0) {
    return '<p class="muted">No cure attempts recorded yet.</p>';
  }
  const entries = history.map(function (entry) {
    const e = (entry && typeof entry === "object") ? entry : {};
    const result = textOr(e.result, "result not recorded");
    const resultClass = result === "cured" ? "cure-result-cured"
      : result === "failed" ? "cure-result-failed" : "";
    const resultIcon = result === "cured" ? "\u2713 " : result === "failed" ? "\u2715 " : "";
    let html = '<li class="cure-entry"><div class="cure-meta">' +
      '<span class="cure-agent">' + escapeHtml(textOr(e.agent, "unknown agent")) + "</span>" +
      '<span class="cure-date">' + escapeHtml(textOr(e.date, "date not recorded")) + "</span>" +
      '<span class="cure-result ' + resultClass + '">' +
        escapeHtml(resultIcon + result) + "</span></div>";
    const summary = textOr(e.summary, "");
    if (summary) html += '<p class="cure-summary">' + escapeHtml(summary) + "</p>";
    const run = textOr(e.run, "");
    if (run) html += '<p class="cure-run">Run record: ' + escapeHtml(run) + "</p>";
    return html + "</li>";
  });
  return '<ul class="cure-history">' + entries.join("") + "</ul>";
}

function cardHtml(specimen) {
  const s = (specimen && typeof specimen === "object") ? specimen : {};
  const meta = statusMeta(s.status);
  const species = textOr(s.species, "Unnamed specimen");
  return '<article class="card">' +
    '<div class="card-top">' +
      '<span class="card-id">' + escapeHtml(textOr(s.id, "no-id")) + "</span>" +
      '<span class="badge ' + meta.className + '">' +
        '<span aria-hidden="true">' + escapeHtml(meta.icon) + "</span> " +
        escapeHtml(meta.label) + "</span>" +
    "</div>" +
    "<h2>" + escapeHtml(species) + "</h2>" +
    '<p class="habitat">' + escapeHtml(textOr(s.habitat, "Habitat not recorded")) + "</p>" +
    reproducesHtml(s) +
    "<section><h3>Symptoms</h3><p>" +
      escapeHtml(textOr(s.symptoms, "Symptoms not recorded.")) + "</p></section>" +
    "<section><h3>Diagnosis</h3><p>" +
      escapeHtml(textOr(s.diagnosis, "No diagnosis recorded yet.")) + "</p></section>" +
    '<section><h3>Provenance</h3><div class="provenance">' +
      provenanceHtml(s) + "</div></section>" +
    "<section><h3>Cure history</h3>" + cureHistoryHtml(s) + "</section>" +
    "</article>";
}

function matchesQuery(specimen, query) {
  if (!query) return true;
  const haystack = [specimen.id, specimen.species, specimen.habitat, specimen.symptoms]
    .map(function (v) { return typeof v === "string" ? v : ""; })
    .join(" ")
    .toLowerCase();
  return query.toLowerCase().split(/\s+/).filter(Boolean)
    .every(function (term) { return haystack.indexOf(term) !== -1; });
}

function filteredSpecimens() {
  return state.specimens.filter(function (specimen) {
    const s = (specimen && typeof specimen === "object") ? specimen : {};
    if (state.filter !== "all" && s.status !== state.filter) return false;
    return matchesQuery(s, state.query);
  });
}

function updateCounts(shown) {
  const total = state.specimens.length;
  const byStatus = { cured: 0, uncured: 0, "cured-by-hand": 0 };
  let reproducing = 0;
  state.specimens.forEach(function (specimen) {
    const s = (specimen && typeof specimen === "object") ? specimen : {};
    if (Object.prototype.hasOwnProperty.call(byStatus, s.status)) byStatus[s.status] += 1;
    if (s.reproduces === true) reproducing += 1;
  });
  els.counts.total.textContent = String(total);
  els.counts.cured.textContent = String(byStatus.cured);
  els.counts.uncured.textContent = String(byStatus.uncured);
  els.counts["cured-by-hand"].textContent = String(byStatus["cured-by-hand"]);
  els.counts.reproduces.textContent = String(reproducing);

  const perFilter = {
    all: total,
    cured: byStatus.cured,
    uncured: byStatus.uncured,
    "cured-by-hand": byStatus["cured-by-hand"]
  };
  els.filterCounts.forEach(function (el) {
    const key = el.getAttribute("data-count-for");
    el.textContent = "(" + (perFilter[key] || 0) + ")";
  });

  if (!state.loaded) return;
  if (total === 0) {
    els.resultsLine.textContent = "The zoo has no specimens yet.";
  } else if (shown === total && state.filter === "all" && !state.query) {
    els.resultsLine.textContent = "Showing all " + total +
      (total === 1 ? " specimen." : " specimens.");
  } else {
    els.resultsLine.textContent = "Showing " + shown + " of " + total +
      (total === 1 ? " specimen" : " specimens") + " with the current filter.";
  }
}

function render() {
  const shown = filteredSpecimens();
  updateCounts(shown.length);
  els.main.setAttribute("aria-busy", "false");

  if (state.specimens.length === 0) {
    els.main.innerHTML =
      '<div class="state state-empty" role="status">' +
      '<p class="state-title">The enclosures are empty</p>' +
      '<p class="state-body">No specimens are in the index yet. When real bugs ' +
      "from GeltraxGT projects are captured under <code>specimens/</code> and the " +
      "index is regenerated, they will appear here &mdash; uncured ones included, " +
      "labelled as such.</p></div>";
    return;
  }

  if (shown.length === 0) {
    els.main.innerHTML =
      '<div class="state state-empty-filter" role="status">' +
      '<p class="state-title">Nothing in this enclosure</p>' +
      '<p class="state-body">No specimens match the current status filter and ' +
      "search. The bugs are still here &mdash; just not under this combination.</p>" +
      '<button type="button" class="btn" id="clear-filters">Clear filter and search</button>' +
      "</div>";
    document.getElementById("clear-filters").addEventListener("click", clearFilters);
    return;
  }

  els.main.innerHTML = '<div class="grid">' + shown.map(cardHtml).join("") + "</div>";
}

function renderLoading() {
  els.main.setAttribute("aria-busy", "true");
  els.resultsLine.textContent = "Loading the collection\u2026";
  els.main.innerHTML =
    '<div class="state state-loading" role="status">' +
    '<p class="state-title">Opening the enclosures\u2026</p>' +
    '<p class="state-body">Fetching the specimen index.</p>' +
    '<div class="skeleton-grid" aria-hidden="true">' +
    '<div class="skeleton-card"><span class="sk sk-badge"></span><span class="sk sk-title"></span>' +
    '<span class="sk sk-line"></span><span class="sk sk-line sk-short"></span><span class="sk sk-line"></span></div>' +
    '<div class="skeleton-card"><span class="sk sk-badge"></span><span class="sk sk-title"></span>' +
    '<span class="sk sk-line"></span><span class="sk sk-line sk-short"></span><span class="sk sk-line"></span></div>' +
    '<div class="skeleton-card"><span class="sk sk-badge"></span><span class="sk sk-title"></span>' +
    '<span class="sk sk-line"></span><span class="sk sk-line sk-short"></span><span class="sk sk-line"></span></div>' +
    "</div></div>";
}

function renderError(error) {
  els.main.setAttribute("aria-busy", "false");
  els.resultsLine.textContent = "The specimen index could not be loaded.";
  const detail = error && error.message ? error.message : String(error);
  els.main.innerHTML =
    '<div class="state state-error" role="alert">' +
    '<p class="state-title">The zoo gate is stuck</p>' +
    '<p class="state-body">The specimen index at <code>../specimens/index.json</code> ' +
    "could not be loaded (" + escapeHtml(detail) + "). If you opened this page " +
    "straight from disk (<code>file://</code>), the browser blocks that fetch &mdash; " +
    "serve the repository root over HTTP instead, for example " +
    "<code>python3 -m http.server</code> from the repo root, then open " +
    "<code>web/</code> on that server.</p>" +
    '<button type="button" class="btn" id="retry-load">Retry</button>' +
    "</div>";
  document.getElementById("retry-load").addEventListener("click", loadIndex);
}

function clearFilters() {
  state.filter = "all";
  state.query = "";
  els.search.value = "";
  syncFilterButtons();
  render();
  els.search.focus();
}

function syncFilterButtons() {
  els.filterButtons.forEach(function (btn) {
    const active = btn.getAttribute("data-filter") === state.filter;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", active ? "true" : "false");
  });
}

function loadIndex() {
  renderLoading();
  fetch(INDEX_URL, { cache: "no-cache" })
    .then(function (response) {
      if (!response.ok) {
        throw new Error("request failed with status " + response.status);
      }
      return response.json();
    })
    .then(function (data) {
      state.specimens = normalizeIndex(data);
      state.loaded = true;
      render();
    })
    .catch(function (error) {
      state.loaded = false;
      renderError(error);
    });
}

els.filterButtons.forEach(function (btn) {
  btn.addEventListener("click", function () {
    state.filter = btn.getAttribute("data-filter") || "all";
    syncFilterButtons();
    if (state.loaded) render();
  });
});

els.search.addEventListener("input", function () {
  state.query = els.search.value.trim();
  if (state.loaded) render();
});

loadIndex();
