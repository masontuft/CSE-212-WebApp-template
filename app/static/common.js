"use strict";

/*
 * Shared browser helpers used by BOTH pages (the dashboard app.js and the admin admin.js).
 *
 * This file is loaded first on every page, so the little tools below (and the theme toggle) exist
 * before the page-specific script runs. Nothing here talks to the screen on its own except the
 * theme button — these are mostly "plumbing" helpers the other files reuse.
 *
 * New here? See ../../docs/ARCHITECTURE.md for how the browser and server talk to each other.
 */

/** Shorthand for document.getElementById. `$("foo")` finds the element with id="foo". */
const $ = (id) => document.getElementById(id);

/**
 * Ask the server for some JSON (an HTTP GET) and hand back the parsed data.
 * Throws an Error if the server answers with a failure status, so callers can catch it.
 * @param {string} url  the address to fetch, e.g. "/api/config".
 * @returns the parsed JSON.
 */
async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

/**
 * Send some JSON to the server (an HTTP POST) and hand back the parsed reply.
 * If the server answers with a failure, throws an Error using the server's message when it gave one.
 * @param {string} url   the address to post to, e.g. "/api/run".
 * @param {object} body  the data to send (turned into JSON).
 * @returns the parsed JSON reply.
 */
async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  // Try to read a JSON reply even on errors (so we can show the server's message); {} if there's none.
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.message || `${res.status} ${res.statusText}`);
  return data;
}

/**
 * Make text safe to drop into a web page, so a student name like "<b>" shows as text, not HTML.
 * Replaces the three characters that would otherwise be read as HTML (& < >).
 * @param {*} s  any value; it's turned into a string first.
 */
function escapeHtml(s) {
  return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

/** Like escapeHtml, but also escapes the double-quote — use this for text going inside an attribute. */
function escapeAttr(s) {
  return escapeHtml(s).replace(/"/g, "&quot;");
}

// --- Light / dark theme toggle ------------------------------------------------------------------
// The inline <head> script in base.html picks the theme on first paint (so there's no flash of the
// wrong colors). The functions here flip it when the button is clicked, remember the choice, and
// keep the button's icon up to date.

/** Read the theme currently in effect: "dark" or "light". */
function currentTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/**
 * Switch to a theme, remember it for next time, and update the button.
 * @param {string} theme  "dark" or "light".
 */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;        // changes the colors (CSS reacts to this)
  try {
    localStorage.setItem("cse212-theme", theme);         // remember the choice across visits
  } catch (e) {}                                          // some browsers block storage — ignore
  updateThemeButton(theme);
}

/** Flip between light and dark (what the toggle button does). */
function toggleTheme() {
  applyTheme(currentTheme() === "dark" ? "light" : "dark");
}

/**
 * Update the toggle button's icon and tooltip to match the current theme.
 * @param {string} theme  the theme now in effect.
 */
function updateThemeButton(theme) {
  const btn = $("theme-toggle");
  if (!btn) return;
  btn.textContent = theme === "dark" ? "☀️" : "🌙";
  btn.title = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
}

/** Wire up the theme button (called once when the page loads). */
function initTheme() {
  const btn = $("theme-toggle");
  if (btn) btn.addEventListener("click", toggleTheme);
  updateThemeButton(currentTheme());
}

// The topbar (which holds #theme-toggle) is in the HTML before this script, so the button exists now.
initTheme();
