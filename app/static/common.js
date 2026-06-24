"use strict";

// Shared helpers used by both pages: the dashboard (app.js) and the admin page (admin.js).
// Loaded first on every page, so these globals exist before the page script runs.

const $ = (id) => document.getElementById(id);

async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.message || `${res.status} ${res.statusText}`);
  return data;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}
function escapeAttr(s) {
  return escapeHtml(s).replace(/"/g, "&quot;");
}

// --- Theme toggle. The inline <head> script in base.html sets data-theme on first paint to avoid
// a flash; here we flip + persist it and keep the toggle button label in sync. ---
function currentTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem("cse212-theme", theme);
  } catch (e) {}
  updateThemeButton(theme);
}

function toggleTheme() {
  applyTheme(currentTheme() === "dark" ? "light" : "dark");
}

function updateThemeButton(theme) {
  const btn = $("theme-toggle");
  if (!btn) return;
  btn.textContent = theme === "dark" ? "☀️" : "🌙";
  btn.title = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
}

function initTheme() {
  const btn = $("theme-toggle");
  if (btn) btn.addEventListener("click", toggleTheme);
  updateThemeButton(currentTheme());
}

// The topbar (with #theme-toggle) is parsed before this script at the end of <body>.
initTheme();
