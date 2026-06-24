"use strict";

/*
 * The ADMIN page (the "/admin" page). Browser-side code for the settings screen:
 *   - rotate the active semester prefix (e.g. s26 -> f26),
 *   - view / edit / add / remove section rosters,
 *   - scaffold the empty grading folders for a semester,
 *   - "storage cleanup": see how big grading/ is and delete old semesters.
 *
 * Shared helpers ($/getJSON/postJSON/escapeHtml/escapeAttr/theme) come from common.js. Every change
 * goes through the server, which validates it and writes a timestamped .bak before overwriting.
 */

// Maps a check level ("ok"/"warning"/"error") to the CSS class for its colored pill.
const PILL = { ok: "rc-ok", warning: "rc-warn", error: "rc-err" };
let editingSlug = null;   // which roster the editor box is currently editing (or null)

/** Set up the admin page once on load: wire up clicks/typing, then fetch and draw everything. */
async function initAdmin() {
  // One click listener for the whole admin area; it reads data-act to know which button was clicked.
  $("admin-body").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (b) adminAction(b.getAttribute("data-act"), b);
  });
  // Live feedback as you type the semester prefix.
  $("admin-body").addEventListener("input", (e) => {
    if (e.target.id === "adm-prefix") updatePrefixPill();
  });
  $("roster-report-close").addEventListener("click", () => $("roster-report").classList.add("hidden"));
  $("storage-scan").addEventListener("click", scanStorage);
  $("storage-body").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (b && !b.disabled) storageAction(b.getAttribute("data-act"), b);
  });
  await refreshAdmin();
}

/** Re-fetch the admin data from the server and redraw the page. */
async function refreshAdmin() {
  $("admin-body").innerHTML = `<p class="empty">Loading…</p>`;
  try {
    renderAdmin(await getJSON("/api/admin"));
  } catch (err) {
    $("admin-body").innerHTML = `<p class="empty">Error: ${escapeHtml(err.message)}</p>`;
  }
}

/**
 * Grade a semester prefix on the browser side, for instant feedback as you type.
 * This mirrors validate_prefix() in app.py — the server checks it again for real on save.
 * @returns {{level: string, msg: string}} the level ("ok"/"warning"/"error") and a message.
 */
function prefixLevel(v) {
  v = (v || "").trim();
  if (!v) return { level: "error", msg: "Semester prefix is empty." };
  if (!/^[A-Za-z0-9._-]+$/.test(v)) return { level: "error", msg: "Unsafe characters for a folder/repo name." };
  if (/^[wsf][0-9]{2}$/.test(v)) return { level: "ok", msg: "Canonical (season + 2-digit year)." };
  return { level: "warning", msg: "Non-canonical — convention is w/s/f + 2-digit year (e.g. s26)." };
}

/** Draw the whole admin page from the server's data: the Semester box and the Rosters table. */
function renderAdmin(d) {
  const p = d.prefix || { value: "", level: "error", issues: [] };
  // Chips for the semesters already found on disk (click one to fill the prefix box).
  const sem = [...(d.detectedSemesters || [])]
    .map((s) => `<button class="chip adm-chip" data-act="use-semester" data-val="${escapeAttr(s)}">${escapeHtml(s)}</button>`)
    .join("");
  // Warn if config's org doesn't match the org hardcoded in getRepos.sh (they'd clone from different orgs).
  const orgLine = d.orgMatchesScript
    ? `<div class="hint">org: <code>${escapeHtml(d.org || "")}</code> (matches getRepos.sh)</div>`
    : `<div class="adm-warn">⚠ config org <code>${escapeHtml(d.org || "")}</code> differs from getRepos.sh org <code>${escapeHtml(d.scriptOrg || "?")}</code> — the scripts will clone from a different org.</div>`;
  const semesterHtml =
    `<div class="adm-section">
      <div class="adm-h">Semester</div>
      <div class="adm-row">
        <label class="adm-field">Active prefix
          <input id="adm-prefix" value="${escapeAttr(p.value)}" autocomplete="off" spellcheck="false" />
        </label>
        <span id="adm-prefix-pill" class="rc-pill ${PILL[p.level]}">${p.level}</span>
        <button class="btn btn-sm btn-primary" data-act="save-semester">Save semester</button>
      </div>
      <div id="adm-prefix-note" class="hint">${escapeHtml((p.issues || []).join(" ")) || "Sets which grading/&lt;prefix&gt;-prove-… folders the dashboard reads."}</div>
      ${sem ? `<div class="adm-detected"><span class="muted">Detected on disk:</span> ${sem}</div>` : ""}
      ${orgLine}
    </div>`;

  // One table row per section, with a status pill and its action buttons.
  const rows = (d.rosters || [])
    .map((r) => {
      const sm = r.summary || { total: 0, errors: 0, warnings: 0 };
      const status = !r.exists
        ? `<span class="rc-pill rc-err">missing file</span>`
        : sm.errors
        ? `<span class="rc-pill rc-err">${sm.errors} error${sm.errors === 1 ? "" : "s"}</span>`
        : sm.warnings
        ? `<span class="rc-pill rc-warn">${sm.warnings} warning${sm.warnings === 1 ? "" : "s"}</span>`
        : `<span class="rc-pill rc-ok">ok</span>`;
      const slug = escapeAttr(r.slug);
      return `<tr>
        <td>${escapeHtml(r.label)}</td>
        <td><code>${escapeHtml(r.csv)}</code></td>
        <td>${r.exists ? sm.total : "—"}</td>
        <td>${status}</td>
        <td class="adm-actions">
          <button class="btn btn-sm" data-act="details-roster" data-slug="${slug}">Details</button>
          <button class="btn btn-sm" data-act="scaffold-roster" data-slug="${slug}">Scaffold</button>
          <button class="btn btn-sm" data-act="edit-roster" data-slug="${slug}">Edit</button>
          <button class="btn btn-sm" data-act="remove-roster" data-slug="${slug}">Remove</button>
        </td>
      </tr>`;
    })
    .join("");
  const rostersHtml =
    `<div class="adm-section">
      <div class="adm-h">Rosters</div>
      <table class="adm-rosters"><thead><tr><th>Label</th><th>File</th><th>Rows</th><th>Status</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table>
      <button class="btn btn-sm" data-act="toggle-add">+ Add roster</button>
      <div id="adm-add" class="adm-add hidden">
        <input id="adm-add-label" placeholder="Label (e.g. Kay)" autocomplete="off" />
        <input id="adm-add-slug" placeholder="slug (e.g. kay_roster)" autocomplete="off" spellcheck="false" />
        <input id="adm-add-csv" placeholder="file — defaults to <slug>.csv" autocomplete="off" spellcheck="false" />
        <button class="btn btn-sm btn-primary" data-act="add-roster">Create</button>
        <span id="adm-add-msg" class="hint"></span>
      </div>
      <div id="adm-editor" class="adm-editor hidden">
        <div class="adm-editor-head">Editing <strong id="adm-editor-name"></strong></div>
        <textarea id="adm-editor-text" spellcheck="false" rows="14"></textarea>
        <div class="adm-editor-actions">
          <button class="btn btn-sm btn-primary" data-act="save-roster">Save roster</button>
          <button class="btn btn-sm" data-act="cancel-edit">Cancel</button>
          <span id="adm-editor-msg" class="hint"></span>
        </div>
      </div>
    </div>`;
  $("admin-body").innerHTML = semesterHtml + rostersHtml;
}

/** Decide what to do when an admin button is clicked, based on its data-act value. */
async function adminAction(act, el) {
  if (act === "save-semester") return saveSemester();
  if (act === "use-semester") {
    $("adm-prefix").value = el.getAttribute("data-val");
    updatePrefixPill();
    return;
  }
  if (act === "toggle-add") return $("adm-add").classList.toggle("hidden");
  if (act === "add-roster") return addRoster();
  if (act === "edit-roster") return editRoster(el.getAttribute("data-slug"));
  if (act === "details-roster") return showRosterDetails(el.getAttribute("data-slug"));
  if (act === "scaffold-roster") return scaffoldRoster(el.getAttribute("data-slug"));
  if (act === "cancel-edit") {
    editingSlug = null;
    $("adm-editor").classList.add("hidden");
    return;
  }
  if (act === "save-roster") return saveRoster();
  if (act === "remove-roster") return removeRoster(el.getAttribute("data-slug"));
}

/** Update the semester prefix's colored pill and note as you type (live feedback). */
function updatePrefixPill() {
  const inp = $("adm-prefix");
  if (!inp) return;
  const g = prefixLevel(inp.value);
  const pill = $("adm-prefix-pill");
  pill.className = `rc-pill ${PILL[g.level]}`;
  pill.textContent = g.level;
  $("adm-prefix-note").textContent = g.msg;
}

/** Save the active semester prefix to the server (asking first if it's non-canonical). */
async function saveSemester() {
  const value = $("adm-prefix").value.trim();
  if (prefixLevel(value).level === "warning" &&
      !confirm(`"${value}" isn't the canonical w/s/f+YY format. Save anyway?`)) return;
  try {
    await postJSON("/api/admin/semester", { value });
  } catch (err) {
    $("adm-prefix-note").textContent = err.message;
    return;
  }
  // The dashboard reflects the new semester on its next load (/api/status reads config fresh).
  await refreshAdmin();
}

/** Open the roster editor box, loading the chosen section's CSV text into the textarea. */
async function editRoster(slug) {
  let data;
  try {
    data = await getJSON(`/api/admin/roster-content?roster=${encodeURIComponent(slug)}`);
  } catch (err) {
    return;
  }
  editingSlug = slug;
  $("adm-editor-name").textContent = `${data.label} (${data.csv})`;
  $("adm-editor-text").value = data.content;
  $("adm-editor-msg").textContent = "";
  $("adm-editor").classList.remove("hidden");
  $("adm-editor").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

/** Save the edited roster text back to the server (it refuses if the roster has errors). */
async function saveRoster() {
  if (!editingSlug) return;
  const slug = editingSlug;
  const content = $("adm-editor-text").value;
  let res;
  try {
    res = await postJSON("/api/admin/roster-content", { roster: slug, content });
  } catch (err) {
    $("adm-editor-msg").textContent = `✗ ${err.message}`;
    return;
  }
  const w = res.validation ? res.validation.summary.warnings : 0;
  const msg = `✓ Saved${res.backup ? ` (backup ${res.backup})` : ""}${w ? ` · ${w} warning(s)` : ""}`;
  await refreshAdmin();         // refresh the rosters table statuses
  await editRoster(slug);       // re-open the editor with the saved content
  $("adm-editor-msg").textContent = msg;
}

/** Create a brand-new section from the "Add roster" inputs. */
async function addRoster() {
  const body = {
    label: $("adm-add-label").value.trim(),
    slug: $("adm-add-slug").value.trim(),
    csv: $("adm-add-csv").value.trim(),
  };
  try {
    await postJSON("/api/admin/roster-add", body);
  } catch (err) {
    $("adm-add-msg").textContent = `✗ ${err.message}`;
    return;
  }
  await refreshAdmin();
}

/** Remove a section from config (after confirming). The CSV file itself is left on disk. */
async function removeRoster(slug) {
  if (!confirm(`Remove "${slug}" from the roster list?\n\nThis only de-registers it from config — the CSV file stays on disk.`)) return;
  try {
    await postJSON("/api/admin/roster-remove", { roster: slug });
  } catch (err) {
    return;
  }
  await refreshAdmin();
}

/**
 * Show the per-line validation results for one roster in the side panel (the "Check roster" view).
 * Lists every line with its errors/warnings so problems are easy to spot before grading.
 */
async function showRosterDetails(slug) {
  const panel = $("roster-report");
  const body = $("roster-report-body");
  $("roster-report-title").textContent = "Roster check";
  body.innerHTML = `<p class="empty">Checking…</p>`;
  panel.classList.remove("hidden");

  let data;
  try {
    data = await getJSON(`/api/roster?roster=${encodeURIComponent(slug)}`);
  } catch (err) {
    body.innerHTML = `<p class="empty">Error: ${escapeHtml(err.message)}</p>`;
    return;
  }
  $("roster-report-title").textContent = `Roster check · ${data.label}`;
  if (!data.exists) {
    body.innerHTML = `<p class="empty">Roster file <code>${escapeHtml(data.csv)}</code> not found.</p>`;
    return;
  }
  const s = data.summary;
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const convention = data.dominantLabel ? ` · convention: ${escapeHtml(data.dominantLabel)}` : "";
  const summary =
    `<div class="roster-summary">` +
    `<span class="rc-pill rc-err">${plural(s.errors, "error")}</span>` +
    `<span class="rc-pill rc-warn">${plural(s.warnings, "warning")}</span>` +
    `<span class="rc-pill rc-ok">${s.ok} ok</span>` +
    `<span class="muted">${plural(s.total, "student")} · ${escapeHtml(data.csv)}${convention}</span>` +
    `</div>`;
  const rows = data.rows
    .map((r) => {
      const issues = [
        ...r.errors.map((e) => `<li class="rc-i-err">${escapeHtml(e)}</li>`),
        ...r.warnings.map((w) => `<li class="rc-i-warn">${escapeHtml(w)}</li>`),
      ].join("");
      const badge = `<span class="rc-pill rc-${r.level === "error" ? "err" : r.level === "warning" ? "warn" : "ok"}">${r.level}</span>`;
      return `<tr class="rc-row rc-${r.level}">
        <td class="rc-line">${r.line}</td>
        <td>${escapeHtml(r.folder)}</td>
        <td>${escapeHtml(r.github)}</td>
        <td>${badge}</td>
        <td>${issues ? `<ul class="rc-issues">${issues}</ul>` : `<span class="muted">—</span>`}</td>
      </tr>`;
    })
    .join("");
  body.innerHTML =
    summary +
    `<table class="rc-table"><thead><tr><th>#</th><th>Folder</th><th>GitHub</th><th>Status</th><th>Issues</th></tr></thead><tbody>${rows}</tbody></table>`;
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

/** Create the empty grading folders for one section (one per week, for the active semester). */
async function scaffoldRoster(slug) {
  if (!confirm(`Create the empty grading folders for "${slug}" — one per week for the active semester?\n\nThis only makes directories (no cloning), and never deletes anything.`)) return;
  let res;
  try {
    res = await postJSON("/api/admin/scaffold", { roster: slug });
  } catch (err) {
    alert(`Scaffold failed: ${err.message}`);
    return;
  }
  const panel = $("roster-report");
  $("roster-report-title").textContent = `Scaffolded · ${res.prefix} / ${res.roster}`;
  const list = (arr, cls) =>
    arr.map((p) => `<li class="${cls}"><code>${escapeHtml(p)}</code></li>`).join("");
  const created = res.created || [];
  const existing = res.existing || [];
  $("roster-report-body").innerHTML =
    `<p class="hint">${created.length} created · ${existing.length} already existed.</p>` +
    `<ul class="scaffold-list">${list(created, "rc-i-ok")}${list(existing, "muted")}</ul>`;
  panel.classList.remove("hidden");
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// --- Storage cleanup: see how big grading/ is and delete old semesters / stray folders. ---
let STORAGE = null;   // the last inventory from the server (so Delete-semester knows the folder names)

/** Turn a byte count into a friendly size like "2.4 MB". */
function fmtBytes(n) {
  const u = ["B", "KB", "MB", "GB"];
  let v = n || 0, i = 0;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i ? 1 : 0)} ${u[i]}`;
}

/** Fetch the grading/ storage inventory from the server and draw it. */
async function scanStorage() {
  $("storage-msg").textContent = "";
  $("storage-body").innerHTML = `<p class="empty">Scanning…</p>`;
  try {
    STORAGE = await getJSON("/api/admin/grading");
  } catch (err) {
    $("storage-body").innerHTML = `<p class="empty">Error: ${escapeHtml(err.message)}</p>`;
    return;
  }
  renderStorage(STORAGE);
}

/** Draw the storage inventory: one group per semester, with sizes and Delete buttons. */
function renderStorage(d) {
  if (!d.groups || !d.groups.length) {
    $("storage-body").innerHTML = `<p class="empty">grading/ is empty.</p>`;
    return;
  }
  const html = d.groups
    .map((g) => {
      const isUnknown = g.prefix === "(unrecognized)";
      const gname = isUnknown ? "Unrecognized" : escapeHtml(g.prefix);
      // The active semester is protected from deletion.
      const badge = g.active ? `<span class="rc-pill rc-ok">active — protected</span>` : "";
      const delGroup = (!g.active && !isUnknown)
        ? `<button class="btn btn-sm" data-act="delete-semester" data-prefix="${escapeAttr(g.prefix)}">Delete semester</button>`
        : "";
      const head = `<div class="storage-grouphead">
        <span class="storage-gname">${gname}</span>${badge}
        <span class="muted">${g.folders.length} folder${g.folders.length === 1 ? "" : "s"} · ${fmtBytes(g.totalBytes)}</span>
        ${delGroup}
      </div>`;
      const rows = g.folders
        .map((f) => `<tr>
          <td><code>${escapeHtml(f.name)}</code></td>
          <td>${fmtBytes(f.sizeBytes)}</td>
          <td>${f.itemCount}</td>
          <td>${g.active
            ? `<span class="muted">protected</span>`
            : `<button class="btn btn-sm" data-act="delete-folder" data-name="${escapeAttr(f.name)}">Delete</button>`}</td>
        </tr>`)
        .join("");
      return `<div class="storage-group">${head}
        <table class="adm-rosters"><thead><tr><th>Folder</th><th>Size</th><th>Items</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table></div>`;
    })
    .join("");
  $("storage-body").innerHTML = `<p class="hint">Total in grading/: ${fmtBytes(d.totalBytes)}</p>` + html;
}

/** Handle a storage button click: delete one folder, or a whole semester's folders. */
function storageAction(act, el) {
  if (act === "delete-folder") {
    const name = el.getAttribute("data-name");
    deleteFolders([name], `"${name}"`);
  } else if (act === "delete-semester") {
    const prefix = el.getAttribute("data-prefix");
    const group = (STORAGE.groups || []).find((g) => g.prefix === prefix);
    const names = group ? group.folders.map((f) => f.name) : [];
    deleteFolders(names, `semester ${prefix} (${names.length} folders, ${fmtBytes(group ? group.totalBytes : 0)})`);
  }
}

/** Confirm, then ask the server to delete the named grading/ folders, and report the result. */
async function deleteFolders(names, label) {
  if (!names.length) return;
  if (!confirm(`Permanently delete ${label}?\n\nThis removes the folder(s) from grading/ and cannot be undone.`)) return;
  let res;
  try {
    res = await postJSON("/api/admin/cleanup", { folders: names });
  } catch (err) {
    $("storage-msg").textContent = `✗ Cleanup failed: ${err.message}`;
    return;
  }
  const parts = [`Deleted ${res.deleted.length} folder(s), freed ${fmtBytes(res.totalFreed)}.`];
  if (res.blocked && res.blocked.length) parts.push(`Blocked (active semester): ${res.blocked.join(", ")}.`);
  if (res.errors && res.errors.length) parts.push(`Errors: ${res.errors.join(", ")}.`);
  await scanStorage();
  $("storage-msg").textContent = parts.join(" ");
}

initAdmin();   // start the admin page
