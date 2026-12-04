"use strict";

/*
 * The DASHBOARD page (the "/" page). This is the browser-side code that draws the student table,
 * the per-criterion columns, the detail drawer, the report viewers, and the live job console.
 *
 * The shared helpers it leans on — $, getJSON, postJSON, escapeHtml/escapeAttr, theme — live in
 * common.js (loaded first). See ../../docs/ARCHITECTURE.md for how this talks to the server.
 *
 * Rough shape of this file:
 *   - constants (labels/icons that mirror the server's status words),
 *   - init() wires up the page and loadStatus() fetches + draws the table,
 *   - render* functions turn data into HTML,
 *   - showStudent()/showReport() open the drawer and the report viewers,
 *   - a small markdown/CSV renderer for the report viewers,
 *   - the "job console" code that runs an action and streams its output live.
 */

// Friendly text for each student status word the server sends (see scan_student in app.py).
const STATE_LABEL = {
  "no-submission": "No submission",
  "no-compile": "No compile",
  "not-pushed": "Not pushed",
  "failing": "Tests failing",
  "pass": "Tests pass",
  "tested": "No tests run",
  "built": "Built — review",
  "submitted": "Submitted",
};

// Per-criterion cell icons + hover labels (kept in sync with criterion_status in app.py).
const CRIT_GLYPH = {
  "auto-pass": "✓",
  "auto-partial": "◐",
  "auto-fail": "✗",
  "needs-judgment": "●",
  "needs-grading": "✎",
  "no-evidence": "·",
};
const CRIT_LABEL = {
  "auto-pass": "All mapped tests pass (auto full marks)",
  "auto-partial": "Some mapped tests pass",
  "auto-fail": "No mapped tests pass",
  "needs-judgment": "Tests pass — choose the efficiency tier",
  "needs-grading": "Needs grading (written / manual)",
  "no-evidence": "No evidence yet",
  "graded": "Graded",
};

// Page-wide state (a few values many functions need to share).
let CONFIG = null;              // the config.json from the server (sections + weeks)
let STATUS = null;             // the last /api/status reply (holds the open week's rubric)
// onFinish: an optional extra callback finishJob() runs on SUCCESS only (e.g. auto-opening the
// grading agent's review panel) — null for every ordinary action, so their behavior is unchanged.
const JOB = { id: null, since: 0, timer: null, student: null, onFinish: null };
let selectedStudent = null;    // which student row is open (so we can keep it highlighted)

/** The currently chosen week + section (read from the two dropdowns). */
function currentSelection() {
  const week = $("week").value === "final" ? $("final-project-week").value : $("week").value;
  return { week, roster: $("roster").value };
}

/** Set up the page once when it loads: fill the dropdowns, wire up clicks, draw the first table. */
async function init() {
  CONFIG = await getJSON("/api/config");
  // Fill the section dropdown from config.
  $("roster").innerHTML = CONFIG.rosters
    .map((r) => `<option value="${r.slug}">${r.label}</option>`)
    .join("");
  const weekSel = $("week");
  // Final-project weeks share one top-level entry; choose their scope in the page body.
  const ordinaryWeeks = CONFIG.weeks.filter((w) => !["11", "12", "13", "14"].includes(w.week));
  weekSel.innerHTML = ordinaryWeeks.map((w) => `<option value="${w.week}">${w.label}</option>`).join("");
  const finalWeeks = CONFIG.weeks.filter((w) => ["11", "12", "13", "14"].includes(w.week));
  if (finalWeeks.length) {
    weekSel.add(new Option("Final project", "final"));
    for (const option of Array.from($("final-project-week").options)) {
      option.disabled = !finalWeeks.some((w) => w.week === option.value);
    }
    $("final-project-week").value = finalWeeks.some((w) => w.week === "14") ? "14" : finalWeeks[0].week;
  }
  // Default to the first week (Prove 01) on load.
  if (ordinaryWeeks.length) weekSel.value = ordinaryWeeks[0].week;
  else if (finalWeeks.length) weekSel.value = "final";
  $("final-project-controls").classList.toggle("hidden", weekSel.value !== "final");

  // --- Wire up every button/control to its handler. ---
  $("roster").addEventListener("change", loadStatus);
  weekSel.addEventListener("change", () => {
    $("final-project-controls").classList.toggle("hidden", weekSel.value !== "final");
    loadStatus();
  });
  $("final-project-week").addEventListener("change", () => {
    loadStatus();
  });
  $("refresh").addEventListener("click", loadStatus);
  $("view-csv").addEventListener("click", () => showReport("csv"));
  $("view-md").addEventListener("click", () => showReport("md"));
  $("report-close").addEventListener("click", () => $("report").classList.add("hidden"));
  $("detail-close").addEventListener("click", closeDetail);
  // Clicking a student row opens that student's drawer.
  $("roster-body").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-name]");
    if (tr) showStudent(tr.getAttribute("data-name"));
  });
  $("act-sync").addEventListener("click", () => runAction("sync"));
  $("act-build").addEventListener("click", () => runAction("build"));
  $("act-grade").addEventListener("click", runGrading);
  $("agent-review-close").addEventListener("click", () => $("agent-review").classList.add("hidden"));
  $("agent-approve").addEventListener("click", approveAgentReview);
  $("agent-discard").addEventListener("click", discardAgentReview);
  // The Sync/Reset/Build buttons inside the drawer (event delegation: one listener for all of them).
  $("detail-body").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-act]");
    if (b && !b.disabled) runStudentAction(b.getAttribute("data-act"), b.getAttribute("data-name"));
  });
  $("console-stop").addEventListener("click", stopJob);
  $("console-close").addEventListener("click", () => $("console").classList.add("hidden"));
  // Esc closes the drawer.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("detail").classList.contains("hidden")) closeDetail();
  });
  // Click anywhere outside the open drawer closes it. Row clicks are ignored so clicking another
  // student switches to them instead of closing.
  document.addEventListener("click", (e) => {
    if ($("detail").classList.contains("hidden")) return;
    if (e.target.closest("#detail") || e.target.closest("tr[data-name]")) return;
    closeDetail();
  });

  await loadStatus();
  await reattachJob();   // if a job was already running (e.g. page reload), reconnect to it
}

/** Close the student detail drawer and clear the row highlight. */
function closeDetail() {
  $("detail").classList.add("hidden");
  document.body.classList.remove("drawer-open");
  selectedStudent = null;
  highlightRow();
}

/** Fetch the status for the chosen week+section from the server and draw the whole table. */
async function loadStatus() {
  const { week, roster } = currentSelection();
  const body = $("roster-body");
  body.innerHTML = `<tr><td class="empty">Loading…</td></tr>`;
  // Reset the page to a clean state before we draw the new data.
  $("roster-head").innerHTML = "";
  $("report").classList.add("hidden");
  $("agent-review").classList.add("hidden");
  $("detail").classList.add("hidden");
  $("legend").classList.add("hidden");
  document.body.classList.remove("drawer-open");
  selectedStudent = null;

  let data;
  try {
    data = await getJSON(`/api/status?week=${encodeURIComponent(week)}&roster=${encodeURIComponent(roster)}`);
  } catch (err) {
    body.innerHTML = `<tr><td class="empty">Error: ${err.message}</td></tr>`;
    return;
  }
  STATUS = data;

  setRubricTag(data.rubric);
  setActions(data);
  const banner = $("banner");
  if (!data.exists) {
    // The section hasn't been cloned/scaffolded yet — show a hint instead of an empty table.
    banner.textContent = `No grading folder found for this selection (${data.folder}). Clone submissions first.`;
    banner.classList.remove("hidden");
    setCards({});
    body.innerHTML = `<tr><td class="empty">Nothing to show.</td></tr>`;
    $("view-csv").disabled = true;
    $("view-md").disabled = true;
    return;
  }
  banner.classList.add("hidden");

  setCards(data.summary, data.rubric ? data.rubric.verification : undefined);
  renderHead(data.rubric);
  renderRows(data.students, data.rubric);
  $("legend").classList.toggle("hidden", !data.rubric);
  $("view-csv").disabled = !data.hasReport;
  $("view-md").disabled = !data.hasEvaluation;
}

/**
 * Turn the action buttons on/off and label them for the current selection.
 * The Build button reads "Build & run" or "Build & test" depending on the week; written weeks have
 * nothing to compile, so Build is disabled. Everything is disabled while a job is running.
 */
function setActions(data) {
  const running = JOB.timer != null;
  const exists = !!data.exists;
  const verification = data.rubric ? data.rubric.verification : "nunit";
  const buildBtn = $("act-build");
  if (verification === "console") buildBtn.textContent = "Build & run";
  else buildBtn.textContent = "Build & test";
  const buildable = exists && verification !== "written";
  buildBtn.disabled = running || !buildable;
  buildBtn.title = verification === "written"
    ? "Nothing to compile for a written-response week"
    : "Build & test every submission";
  // Sync works even before the folder exists (the first sync is the initial clone).
  $("act-sync").disabled = running;
  $("act-force").disabled = running || !buildable;
  // Unlike Build, grading is meaningful for EVERY verification style (written weeks still have
  // written/manual criteria to grade) — so this only checks the folder exists, not "buildable".
  $("act-grade").disabled = running || !exists;
  $("final-project-week").disabled = running;
  $("week").disabled = running;
  $("roster").disabled = running;
}

/** Show the little "nunit · 3 criteria · 40 pts" tag next to the title for the chosen week. */
function setRubricTag(rubric) {
  const tag = $("rubric-tag");
  if (!rubric) {
    tag.textContent = "";
    return;
  }
  tag.innerHTML =
    `<span class="v-pill v-${rubric.verification}">${rubric.verification}</span>` +
    `<span class="rubric-total">${rubric.criteria.length} criteria · ${rubric.total} pts</span>`;
}

/** Fill the four summary cards at the top (students / submitted / compiled / graded). */
function setCards(summary, verification) {
  $("c-students").textContent = summary.students ?? "—";
  $("c-submitted").textContent = summary.submitted ?? "—";
  // Written-only weeks have nothing to compile — "0" would read like a failure, so show N/A.
  $("c-compiled").textContent = verification === "written" ? "—" : (summary.compiled ?? "—");
  $("c-graded").textContent = summary.graded ?? "—";
}

/** Draw the table's header row. With a rubric there's one column per criterion; without, a simple 5-column layout. */
function renderHead(rubric) {
  const head = $("roster-head");
  if (!rubric) {
    head.innerHTML = `<tr><th>Student</th><th>Status</th><th>Tests</th><th>Commits</th><th>Score</th></tr>`;
    return;
  }
  const critCols = rubric.criteria
    .map((c) => `<th class="cc-head" title="${critHeadTitle(c)}">${escapeHtml(shortLabel(c.label))}</th>`)
    .join("");
  head.innerHTML =
    `<tr><th class="col-name">Student</th>${critCols}` +
    `<th class="col-score">Total</th><th class="col-status">Status</th></tr>`;
}

/** Shorten a long criterion label for a narrow column (the full text stays in the tooltip). */
function shortLabel(label) {
  // Trim the verbose part after " - " so columns stay narrow; full text lives in the tooltip.
  const dash = label.indexOf(" - ");
  return dash > 0 ? label.slice(0, dash) : label;
}

/** Build the tooltip text for a criterion column header (label, type, max, target, tests). */
function critHeadTitle(c) {
  const bits = [c.label, `type: ${c.type}`, `max: ${c.max}`];
  if (c.target) bits.push(`→ ${c.target}`);
  if (c.tests) bits.push(`tests: ${c.tests.join(", ")}`);
  return escapeAttr(bits.join(" · "));
}

/** Draw one table row per student (the rubric layout, or the legacy 5-column layout if no rubric). */
function renderRows(students, rubric) {
  const body = $("roster-body");
  const span = rubric ? rubric.criteria.length + 3 : 5;   // how many columns wide an "empty" message spans
  if (!students.length) {
    body.innerHTML = `<tr><td colspan="${span}" class="empty">No student folders found.</td></tr>`;
    return;
  }
  if (!rubric) {
    body.innerHTML = students.map(legacyRow).join("");
    return;
  }
  body.innerHTML = students
    .map((s) => {
      const label = STATE_LABEL[s.state] || s.state;
      const cells = s.criteria.map(critCell).join("");
      const total = s.graded && s.total ? s.total : "—";
      const totalMax = rubric.total ? `<span class="muted">/${rubric.total}</span>` : "";
      // A ⚠ next to the status if the recorded grade disagrees with the evidence.
      const flagMark = s.reviewFlags && s.reviewFlags.length
        ? ` <span class="row-flag" title="${escapeAttr(s.reviewFlags.join(" · "))}">⚠</span>`
        : "";
      return `<tr class="clickable" data-name="${escapeAttr(s.name)}">
        <td class="col-name">${escapeHtml(s.name)}</td>
        ${cells}
        <td class="col-score">${escapeHtml(String(total))}${total === "—" ? "" : totalMax}</td>
        <td class="col-status"><span class="badge ${s.state}">${label}</span>${flagMark}</td>
      </tr>`;
    })
    .join("");
}

/** Draw one student row in the simple 5-column layout (used for weeks that have no rubric). */
function legacyRow(s) {
  const label = STATE_LABEL[s.state] || s.state;
  const tests = s.hasEvidence ? `${s.passed}/${s.passed + s.failed}` : "—";
  const commits = s.commits == null ? "—" : s.commits;
  const score = s.graded && s.total ? s.total : "—";
  return `<tr class="clickable" data-name="${escapeAttr(s.name)}">
    <td>${escapeHtml(s.name)}</td>
    <td><span class="badge ${s.state}">${label}</span></td>
    <td>${tests}</td>
    <td>${commits}</td>
    <td>${escapeHtml(String(score))}</td>
  </tr>`;
}

/** Build the HTML for one per-criterion cell: the recorded grade if graded, else a status icon. */
function critCell(c) {
  if (c.status === "graded") {
    const tier = gradeTier(c.grade, c.max);
    let titleText = `${c.label}: scored ${c.grade}${c.max ? " / " + c.max : ""}`;
    let mark = "";
    if (c.flag) {
      // The grade disagrees with the tests — show a ⚠ and explain it in the tooltip.
      titleText += ` — ⚠ ${c.flag.message}`;
      mark = `<span class="cc-flag">⚠</span>`;
    }
    return `<td class="cc graded ${tier}${c.flag ? " flagged" : ""}" title="${escapeAttr(titleText)}">${escapeHtml(c.grade)}${mark}</td>`;
  }
  let glyph = CRIT_GLYPH[c.status] || "·";
  // For partial/judgment criteria, show the "2/3" pass count instead of a plain icon.
  if ((c.status === "auto-partial" || c.status === "needs-judgment") && c.auto && c.auto.tested) {
    glyph = `${c.auto.passed}/${c.auto.total}`;
  }
  const title = escapeAttr(`${c.label}: ${CRIT_LABEL[c.status] || c.status}`);
  return `<td class="cc ${c.status}" title="${title}">${escapeHtml(glyph)}</td>`;
}

/** Pick a color tier for a grade: zero, full marks, or somewhere in the middle. */
function gradeTier(grade, max) {
  const n = Number(grade);
  if (!max || Number.isNaN(n)) return "tier-mid";
  if (n <= 0) return "tier-zero";
  if (n >= max) return "tier-full";
  return "tier-mid";
}

/** Re-apply the "selected" highlight to whichever row is currently open. */
function highlightRow() {
  document.querySelectorAll("#roster-body tr[data-name]").forEach((tr) => {
    tr.classList.toggle("selected", tr.getAttribute("data-name") === selectedStudent);
  });
}

/** Open the detail drawer for one student: fetch their full info and build the drawer's HTML. */
async function showStudent(name) {
  selectedStudent = name;
  highlightRow();
  const { week, roster } = currentSelection();
  const data = await getJSON(
    `/api/student?week=${encodeURIComponent(week)}&roster=${encodeURIComponent(roster)}&name=${encodeURIComponent(name)}`
  );
  $("detail-title").textContent = name;
  const out = $("detail-body");
  if (!data.exists) {
    out.innerHTML = `<p class="empty">Student folder not found.</p>`;
  } else {
    // Build the drawer's HTML piece by piece: status line, action buttons, flags, criteria,
    // teacher comment, evaluation notes, and the raw results file at the bottom.
    const s = data.scan;
    const label = STATE_LABEL[s.state] || s.state;
    const meta = [`<span class="badge ${s.state}">${label}</span>`];
    if (s.verification !== "written") {
      const tests = s.hasEvidence ? `${s.passed}/${s.passed + s.failed} passing` : `no ${data.evidenceName || "evidence"}`;
      meta.push(`<span>${tests}</span>`);
      meta.push(`<span>·</span><span>${s.commits == null ? "—" : s.commits} commits</span>`);
    }
    let html = `<div class="detail-meta">${meta.join(" ")}</div>`;
    html += studentActions(name, s);

    if (data.reviewFlags && data.reviewFlags.length) {
      html += `<div class="flag-box">⚠ Recorded grade vs. evidence:<ul>${data.reviewFlags
        .map((f) => `<li>${escapeHtml(f)}</li>`)
        .join("")}</ul></div>`;
    }

    if (data.criteria && data.criteria.length) {
      html += `<div class="rubric-grid">` + data.criteria.map((c) => critRow(c, data.rubric)).join("") + `</div>`;
    }

    if (data.report && data.report.comment) {
      html += `<div class="comment-box">${escapeHtml(data.report.comment)}</div>`;
    } else if (!data.report) {
      html += `<p class="hint">Not graded yet — no class-report.csv entry.</p>`;
    }

    if (data.evaluation) {
      html += `<div class="subhead">Evaluation notes</div><div class="md">${renderMarkdown(data.evaluation)}</div>`;
    }
    if (data.evidence) {
      html += `<details><summary>Raw ${escapeHtml(data.evidenceName || "evidence")}</summary><pre>${escapeHtml(data.evidence)}</pre></details>`;
    }
    out.innerHTML = html;
  }
  hidePanels();
  const panel = $("detail");
  panel.classList.remove("hidden");
  document.body.classList.add("drawer-open"); // reserve matrix space on wide screens
  panel.scrollTop = 0; // drawer manages its own scroll; no page scroll needed
}

/** Build one row of the per-criterion breakdown shown inside the drawer. */
function critRow(c, rubric) {
  const meta = rubric ? rubric.criteria.find((x) => x.id === c.id) : null;
  const glyph = CRIT_GLYPH[c.status] || (c.status === "graded" ? "" : "·");
  const right =
    c.status === "graded"
      ? `<span class="cc graded ${gradeTier(c.grade, c.max)}">${escapeHtml(c.grade)}</span>${c.max ? `<span class="muted">/${c.max}</span>` : ""}`
      : `<span class="cc ${c.status}">${escapeHtml(glyph)}</span>`;
  const note = autoNote(c);
  const rating = ratingText(meta, c.grade);
  // Collect any notes to show under the row: a warning flag, the auto test note, the rating text.
  const notes = [];
  if (c.flag) notes.push(`<span class="rr-note rr-flag">⚠ ${escapeHtml(c.flag.message)}</span>`);
  if (note) notes.push(`<span class="rr-note">${escapeHtml(note)}</span>`);
  if (rating) notes.push(`<span class="rr-note">${escapeHtml(rating)}</span>`);
  return `<div class="rubric-row">
    <div class="rr-main">
      <span class="rr-label">${escapeHtml(c.label)}</span>
      <span class="rr-type type-${c.type}">${c.type}</span>
    </div>
    <div class="rr-status">${right}</div>
    ${notes.length ? `<div class="rr-notes">${notes.join("")}</div>` : ""}
  </div>`;
}

/** The little "2/3 tests" / status note shown under a criterion in the drawer. */
function autoNote(c) {
  if (c.status === "graded") return "";
  if (c.auto && c.auto.tested) return `${c.auto.passed}/${c.auto.total} tests`;
  return CRIT_LABEL[c.status] || "";
}

/** The rubric's wording for the grade that was given (e.g. what "10" means for this criterion). */
function ratingText(meta, grade) {
  if (!meta || !meta.ratings || grade == null || grade === "") return "";
  return meta.ratings[String(grade)] || "";
}

/** Open the report viewer for the chosen kind: "csv" (the gradebook) or "md" (the notes). */
async function showReport(kind) {
  const { week, roster } = currentSelection();
  const data = await getJSON(
    `/api/report?week=${encodeURIComponent(week)}&roster=${encodeURIComponent(roster)}&kind=${kind}`
  );
  $("report-title").textContent = data.name || (kind === "csv" ? "class-report.csv" : "test_evaluation.md");
  const out = $("report-body");
  out.classList.toggle("md", kind !== "csv");
  if (!data.exists) {
    out.innerHTML = `<p class="empty">Not generated yet.</p>`;
  } else if (kind === "csv") {
    out.innerHTML = csvToTable(data.content);
  } else {
    out.innerHTML = renderMarkdown(data.content);
  }
  hidePanels();
  const panel = $("report");
  panel.classList.remove("hidden");
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

/** Hide every overlay (report viewer, detail drawer, agent review panel) — only one shows at a time. */
function hidePanels() {
  $("report").classList.add("hidden");
  $("detail").classList.add("hidden");
  $("agent-review").classList.add("hidden");
  document.body.classList.remove("drawer-open");
}

/** Turn CSV text into an HTML table for the report viewer. */
function csvToTable(text) {
  const rows = parseCSV(text);
  if (!rows.length) return `<p class="empty">Empty file.</p>`;
  const head = rows[0].map((c) => `<th>${escapeHtml(c)}</th>`).join("");
  const bodyRows = rows
    .slice(1)
    .map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`)
    .join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${bodyRows}</tbody></table>`;
}

/**
 * A small CSV reader that handles quoted fields (so a comma or quote inside a value works).
 * It walks the text one character at a time, building up fields and rows.
 * @returns an array of rows, each row an array of cell strings.
 */
function parseCSV(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;       // are we currently inside a "quoted" value?
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        // Two quotes in a row means a literal quote; otherwise the quoted value ends.
        if (text[i + 1] === '"') { field += '"'; i++; }
        else inQuotes = false;
      } else field += ch;
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field); field = "";          // comma ends a field
    } else if (ch === "\n") {
      row.push(field); rows.push(row); row = []; field = "";   // newline ends a row
    } else if (ch === "\r") {
      // ignore carriage returns
    } else field += ch;
  }
  if (field.length || row.length) { row.push(field); rows.push(row); }   // last field/row
  return rows.filter((r) => r.some((c) => c.trim() !== ""));             // drop blank rows
}

/**
 * A small Markdown-to-HTML renderer — just enough for our report files (headings, tables, lists,
 * horizontal rules, paragraphs, plus **bold** and `code`). Not a full Markdown engine.
 * @param {string} md  the markdown text.
 * @returns an HTML string.
 */
function renderMarkdown(md) {
  const lines = md.replace(/\r/g, "").split("\n");
  let html = "";
  let listOpen = false;
  const closeList = () => { if (listOpen) { html += "</ul>"; listOpen = false; } };
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const next = lines[i + 1] || "";
    // A table is a "| ... |" line followed by a separator line like "|---|---|".
    const isTableSep = /^\s*\|?[\s:|-]+\|?\s*$/.test(next) && next.includes("-");
    if (/^\s*\|/.test(line) && isTableSep) {
      closeList();
      const header = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(splitRow(lines[i])); i++; }
      html += "<table><thead><tr>" + header.map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
      html += rows.map((r) => "<tr>" + r.map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>").join("");
      html += "</tbody></table>";
      continue;
    }
    let m;
    // A heading: one to six "#" then text.
    if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      closeList();
      const lvl = m[1].length;
      html += `<h${lvl}>${inline(m[2])}</h${lvl}>`;
      i++; continue;
    }
    // A list item: "- " or "* ".
    if (/^\s*[-*]\s+/.test(line)) {
      if (!listOpen) { html += "<ul>"; listOpen = true; }
      html += `<li>${inline(line.replace(/^\s*[-*]\s+/, ""))}</li>`;
      i++; continue;
    }
    if (/^\s*---+\s*$/.test(line)) { closeList(); html += "<hr>"; i++; continue; }  // horizontal rule
    if (line.trim() === "") { closeList(); i++; continue; }                          // blank line
    // Otherwise it's a paragraph: gather following non-special lines into one <p>.
    closeList();
    const para = [line]; i++;
    while (
      i < lines.length && lines[i].trim() !== "" &&
      !/^\s*\|/.test(lines[i]) && !/^#{1,6}\s/.test(lines[i]) &&
      !/^\s*[-*]\s+/.test(lines[i]) && !/^\s*---+\s*$/.test(lines[i])
    ) { para.push(lines[i]); i++; }
    html += `<p>${inline(para.join(" "))}</p>`;
  }
  closeList();
  return html;
}

/** Split one markdown table row ("| a | b |") into its cell strings. */
function splitRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  return s.split("|").map((c) => c.trim());
}

/** Apply inline markdown to a piece of text: escape HTML, then handle **bold** and `code`. */
function inline(s) {
  return escapeHtml(s)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

// --- Action buttons: run a script in the background and stream its output to the console panel ---

// Maps the server's job status to the word shown on the console "pill".
const RUN_PILL = { running: "running", done: "done", error: "failed", stopped: "stopped" };

/**
 * Build the Sync / Hard reset / Build buttons inside the student drawer.
 * Sync is always available (clone if missing, else update). Hard reset and Build need a submission.
 */
function studentActions(name, scan) {
  const hasSln = !!scan.hasSln;
  const n = escapeAttr(name);
  const sync = `<button class="btn btn-sm" data-act="sync" data-name="${n}" title="Clone this student's repo if missing, else update it to the latest push">⟳ Sync</button>`;
  const reset = `<button class="btn btn-sm" data-act="reset" data-name="${n}"${hasSln ? "" : " disabled"} title="${hasSln ? "Delete this student's folder and re-clone from scratch" : "Nothing cloned yet — use Sync"}">⌦ Hard reset</button>`;
  let build = "";
  if (scan.verification !== "written") {
    const label = scan.verification === "console" ? "▶ Build & run" : "▶ Build & test";
    build = `<button class="btn btn-sm btn-primary" data-act="build" data-name="${n}"${hasSln ? "" : " disabled"} title="${hasSln ? "Rebuild just this student's submission" : "No submission to build"}">${label}</button>`;
  }
  return `<div class="stu-actions">${sync}${reset}${build}</div>`;
}

// The confirm-dialog wording for each per-student action (every script action is confirm-gated).
const STU_ACTION = {
  sync: { verb: "Sync", confirm: (n) => `Sync ${n}'s repository for this week?\n\nClones it if missing, otherwise fetches and fast-forwards to the latest push. Use Hard reset if it can't fast-forward.` },
  reset: { verb: "Hard reset", confirm: (n) => `Hard reset ${n}?\n\nThis DELETES ${n}'s folder and re-clones their repository from scratch. Any local changes are lost.` },
  build: { verb: "Build", confirm: (n) => `Rebuild ${n}'s submission?\n\nThis deletes their current results and re-runs the build for just them.` },
};

/** Run a per-student action (sync/reset/build) after a confirm dialog, then watch the job. */
async function runStudentAction(action, name) {
  const meta = STU_ACTION[action] || { verb: action, confirm: () => `${action} ${name}?` };
  if (!confirm(meta.confirm(name))) return;
  const verb = meta.verb;
  const { week, roster } = currentSelection();
  // The build button is a fresh rebuild for this one student: force-delete old output first.
  const force = action === "build";
  let job;
  try {
    job = await postJSON("/api/student/action", { action, week, roster, name, force });
  } catch (err) {
    openConsole(`${verb} · ${name}`, "error");
    appendConsole([`Could not start: ${err.message}`]);
    return;
  }
  JOB.student = name; // so the detail panel re-opens with fresh status when done
  attachJob(job);
}

/** Run a whole-section action (sync/build) after a confirm dialog, then watch the job. */
async function runAction(action) {
  JOB.student = null; // folder-level action — don't re-open a student detail on finish
  const { week, roster } = currentSelection();
  const force = $("act-force").checked;
  // Every bash-script action is confirm-gated against accidental clicks.
  if (action === "sync") {
    if (!confirm("Sync every repo for this week? Clones missing ones and fast-forwards existing ones to the latest push. Use a student's Hard reset for any that can't fast-forward.")) return;
  } else if (action === "build") {
    const verb = $("act-build").textContent.toLowerCase();
    const warn = force ? "\n\nForce deletes existing run.out / test.out first." : "";
    if (!confirm(`${verb} every submission for this week?${warn}`)) return;
  }
  let job;
  try {
    job = await postJSON("/api/run", { action, week, roster, force });
  } catch (err) {
    openConsole(action === "sync" ? "Sync" : "Build", "error");
    appendConsole([`Could not start: ${err.message}`]);
    return;
  }
  attachJob(job);
}

/**
 * Run the AI grading agent for the chosen week+section after a confirm dialog, then watch the job.
 * Unlike Sync/Build, this never touches the real class-report.csv/test_evaluation.md directly — it
 * writes PROPOSED files, so on success we auto-open the review panel (via JOB.onFinish) instead of
 * just refreshing the table.
 */
async function runGrading() {
  JOB.student = null;
  const { week, roster } = currentSelection();
  if (!confirm(
    "Run the AI grading agent for every submission in this section?\n\n" +
    "This calls Claude and may take a few minutes. It writes PROPOSED grades for you to review — " +
    "it does not touch the real class-report.csv until you click Approve."
  )) return;
  let job;
  try {
    job = await postJSON("/api/agent/grade", { week, roster });
  } catch (err) {
    openConsole("Run grading", "error");
    appendConsole([`Could not start: ${err.message}`]);
    return;
  }
  JOB.onFinish = showAgentReview;
  attachJob(job);
}

/** Fetch the grading agent's proposed output and show it in the review panel. */
async function showAgentReview() {
  const { week, roster } = currentSelection();
  const data = await getJSON(
    `/api/agent/review?week=${encodeURIComponent(week)}&roster=${encodeURIComponent(roster)}`
  );
  if (!data.exists) return;   // the job errored before writing anything — nothing to review
  $("agent-review-csv").innerHTML = data.csv.exists ? csvToTable(data.csv.content) : `<p class="empty">Not generated.</p>`;
  $("agent-review-md").innerHTML = data.md.exists ? renderMarkdown(data.md.content) : `<p class="empty">Not generated.</p>`;
  hidePanels();
  $("agent-review").classList.remove("hidden");
}

/** Approve the proposed grading output: it becomes the real class-report.csv/test_evaluation.md. */
async function approveAgentReview() {
  const { week, roster } = currentSelection();
  await postJSON("/api/agent/approve", { week, roster });
  $("agent-review").classList.add("hidden");
  loadStatus();
}

/** Discard the proposed grading output — the real report files are left untouched. */
async function discardAgentReview() {
  const { week, roster } = currentSelection();
  await postJSON("/api/agent/discard", { week, roster });
  $("agent-review").classList.add("hidden");
  loadStatus();
}

/** After a page reload, reconnect to a job that's still running on the server (so its output keeps streaming). */
async function reattachJob() {
  let cur;
  try {
    cur = await getJSON("/api/run/current");
  } catch {
    return;
  }
  if (cur && cur.exists && cur.status === "running") attachJob(cur);
}

/** Start watching a job: open the console, show any output so far, and poll for more if it's running. */
function attachJob(job) {
  JOB.id = job.id;
  JOB.since = 0;
  openConsole(job.label || job.action, job.status);
  $("console-log").textContent = "";
  renderJob(job);
  applyJobLines(job);
  if (JOB.timer) clearInterval(JOB.timer);
  if (job.status === "running") {
    // Ask the server for new output every 0.7s until the job finishes.
    JOB.timer = setInterval(pollJob, 700);
  } else {
    finishJob(job);
  }
  setActions(STATUS || {});
}

/** One poll tick: fetch any new output lines for the running job and react when it finishes. */
async function pollJob() {
  if (!JOB.id) return;
  let job;
  try {
    job = await getJSON(`/api/job/${JOB.id}?since=${JOB.since}`);
  } catch {
    return; // a hiccup; just try again next tick
  }
  if (!job.exists) {
    // The server forgot this job (likely it restarted) — stop polling and say so.
    clearInterval(JOB.timer);
    JOB.timer = null;
    setPill("error");
    appendConsole(["[job no longer available — the server may have restarted]"]);
    $("console-stop").disabled = true;
    $("console-close").disabled = false;
    return;
  }
  applyJobLines(job);
  renderJob(job);
  if (job.status !== "running") {
    clearInterval(JOB.timer);
    JOB.timer = null;
    finishJob(job);
  }
}

/** Append a job's new output lines to the console and remember how many we've shown. */
function applyJobLines(job) {
  if (job.lines && job.lines.length) appendConsole(job.lines);
  if (typeof job.nextSince === "number") JOB.since = job.nextSince;
}

/** Ask the server to stop the running job (the Stop button). */
async function stopJob() {
  if (!JOB.id) return;
  $("console-stop").disabled = true;
  try {
    await postJSON("/api/run/stop", { jobId: JOB.id });
  } catch {
    $("console-stop").disabled = false;
  }
}

/** When a job ends: re-enable buttons and refresh the table so new results show up. */
function finishJob(job) {
  setActions(STATUS || {});
  // Refresh the table so new evidence (run.out / test.out / freshly cloned repo) shows up.
  const reopen = JOB.student;
  const onFinish = JOB.onFinish;
  JOB.student = null;
  JOB.onFinish = null;
  loadStatus().then(() => {
    if (reopen) showStudent(reopen);   // re-open the student drawer if this was a per-student action
    // Run any extra one-shot callback (e.g. auto-opening the grading agent's review panel), but
    // only on success — a failed/stopped job has nothing to review.
    if (onFinish && job.status === "done") onFinish();
  });
}

/** Open (show) the console panel with a title and starting status. */
function openConsole(title, status) {
  $("console").classList.remove("hidden");
  $("console-title").textContent = title;
  $("console-log").textContent = "";
  setPill(status || "running");
  $("console-stop").disabled = (status || "running") !== "running";
  $("console-close").disabled = (status || "running") === "running";
}

/** Update the console's status pill, elapsed time, and line count; enable/disable Stop & Close. */
function renderJob(job) {
  setPill(job.status);
  const elapsed = job.started ? ((job.ended || Date.now() / 1000) - job.started) : 0;
  const count = job.total != null ? `${job.total} lines` : "";
  $("console-elapsed").textContent = `${fmtElapsed(elapsed)}${count ? " · " + count : ""}`;
  const running = job.status === "running";
  $("console-stop").disabled = !running;
  $("console-close").disabled = running;
}

/** Set the colored status word ("pill") on the console. */
function setPill(status) {
  const pill = $("console-status");
  pill.className = `run-pill run-${status}`;
  pill.textContent = RUN_PILL[status] || status;
}

/** Add output lines to the console, auto-scrolling to the bottom if you were already there. */
function appendConsole(lines) {
  const log = $("console-log");
  const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
  log.textContent += lines.join("\n") + "\n";
  if (atBottom) log.scrollTop = log.scrollHeight;
}

/** Format a number of seconds as "1m 5s" or "5s". */
function fmtElapsed(sec) {
  sec = Math.max(0, Math.round(sec));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return m ? `${m}m ${s}s` : `${s}s`;
}

init();   // start the page
