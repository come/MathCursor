// MathCursor: capturing mathematical intent from linear keyboard input.
// Copyright (C) 2026  Côme de Percin
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

// Popup de choix dans la page (add-on Anki) : liste des candidats rendus par
// KaTeX, sous le caret ou sous un champ. Rendu repris de la popup partagée
// rust/mc-popup/web/index.html. La popup ne lit AUCUNE touche : c'est l'hôte
// (mc_editor.js / mc_reviewer.js) qui transmet l'intention par nav / activate.
//
//   MathCursorPopup.show(cands, rect, opts)   cands = [{latex}], rect = ancre (viewport)
//       opts : selected (index, -1 = aucune), showLatex, source (texte lu), lang
//   MathCursorPopup.hide() / isOpen() / selected() / candidates()
//   MathCursorPopup.nav(delta)                déplace la sélection
//   MathCursorPopup.activate(implicit)        valide la ligne surlignée ; sans
//       sélection, ne valide le premier candidat que si `implicit`. → true si validé
//   MathCursorPopup.onCommit = function (index, candidate) {}
//   MathCursorPopup.onSelect = function (index, candidate) {}
(function (root) {
  "use strict";

  var STR = {
    fr: { matrix: "matrice", column: "colonne", row: "matrice ligne" },
    en: { matrix: "matrix", column: "column", row: "row matrix" },
  };

  var scriptUrl = document.currentScript.src;
  var el = null;
  var cands = [];
  var sel = -1;
  var opts = {};
  var anchor = null;

  function str() { return STR[opts.lang === "en" ? "en" : "fr"]; }

  // Étiquette quand le rendu seul prête à confusion (port de CandidateHints.cs) :
  // une matrice ligne ressemble à un tuple. null si le rendu se suffit.
  function hintFor(latex) {
    if (!/\\begin\{[pbv]matrix\}/.test(latex)) { return null; }
    var rows = latex.indexOf("\\\\") >= 0, cols = latex.indexOf("&") >= 0;
    if (rows && cols) { return str().matrix; }
    return rows ? str().column : str().row;
  }

  function renderLatex(latex, target, display) {
    try {
      root.katex.render(latex, target, { throwOnError: false, displayMode: display !== false });
    } catch (e) {
      target.textContent = latex;
    }
  }

  function ensure() {
    if (el && el.isConnected) { return el; }
    el = document.createElement("div");
    el.className = "mc-popup";
    // mousedown sans perte de focus : le champ garde son caret pendant le clic.
    el.addEventListener("mousedown", function (ev) {
      ev.preventDefault();
      var row = ev.target.closest ? ev.target.closest(".mc-row") : null;
      if (row) { commit(parseInt(row.dataset.i, 10)); }
    });
    document.body.appendChild(el);
    return el;
  }

  function render() {
    var box = ensure();
    box.textContent = "";
    for (var i = 0; i < cands.length; i++) {
      var latex = cands[i].latex || "";
      var row = document.createElement("div");
      row.className = "mc-row" + (i === sel ? " mc-sel" : "");
      row.dataset.i = i;

      var f = document.createElement("div");
      f.className = "mc-formula";
      renderLatex(latex, f, true);
      var badge = hintFor(latex);
      if (badge) {
        var line = document.createElement("div");
        line.className = "mc-line";
        line.appendChild(f);
        var b = document.createElement("div");
        b.className = "mc-badge";
        b.textContent = badge;
        line.appendChild(b);
        row.appendChild(line);
      } else {
        row.appendChild(f);
      }
      if (opts.showLatex) {
        var c = document.createElement("div");
        c.className = "mc-code";
        c.textContent = latex;
        row.appendChild(c);
      }
      box.appendChild(row);
    }
    if (opts.source) {
      var foot = document.createElement("div");
      foot.className = "mc-foot";
      foot.textContent = "« " + opts.source + " »";
      box.appendChild(foot);
    }
    var current = box.querySelector(".mc-sel");
    if (current && current.scrollIntoView) { current.scrollIntoView({ block: "nearest" }); }
  }

  // Sous l'ancre ; au-dessus si la place manque en bas ; jamais hors de la fenêtre.
  function place() {
    if (!el || !anchor) { return; }
    var w = el.offsetWidth, h = el.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    var top = anchor.bottom + 6;
    if (top + h > vh - 4 && anchor.top - 6 - h >= 4) { top = anchor.top - 6 - h; }
    var left = Math.max(4, Math.min(anchor.left, vw - w - 4));
    el.style.left = left + "px";
    el.style.top = Math.max(4, top) + "px";
  }

  function show(candidates, rect, options) {
    cands = candidates || [];
    opts = options || {};
    sel = typeof opts.selected === "number" ? opts.selected : -1;
    anchor = rect;
    if (cands.length === 0) { hide(); return; }
    render();
    el.classList.add("mc-open");
    place();
  }

  function hide() {
    if (el) { el.classList.remove("mc-open"); }
    cands = [];
    sel = -1;
  }

  function isOpen() { return !!el && el.classList.contains("mc-open"); }

  function select(i) {
    sel = i;
    render();
    place();
    if (api.onSelect) { api.onSelect(sel, cands[sel]); }
  }

  function nav(delta) {
    if (!isOpen() || cands.length === 0) { return; }
    if (sel < 0) { select(delta > 0 ? 0 : cands.length - 1); return; }
    select(Math.max(0, Math.min(sel + delta, cands.length - 1)));
  }

  function commit(i) {
    var cand = cands[i];
    if (!cand) { return false; }
    if (api.onCommit) { api.onCommit(i, cand); }
    return true;
  }

  function activate(implicit) {
    if (!isOpen()) { return false; }
    if (sel >= 0) { return commit(sel); }
    return implicit ? commit(0) : false;
  }

  // Sons optionnels (réglage play_sounds, coupé par défaut) : même « bubble pop » de
  // validation que dans Word (ADR 2026-07-05-Feat-optional-popup-sounds). Un son ne
  // doit jamais casser la saisie : toute erreur est avalée.
  var soundBase = new URL("sounds/", scriptUrl).href;
  var sounds = {};
  function playSound(name) {
    try {
      var a = sounds[name] || (sounds[name] = new Audio(soundBase + name + ".wav"));
      a.currentTime = 0;
      var p = a.play();
      if (p && p.catch) { p.catch(function () {}); }
    } catch (e) { /* silencieux */ }
  }

  var api = {
    playSound: playSound,
    show: show,
    hide: hide,
    isOpen: isOpen,
    nav: nav,
    activate: activate,
    selected: function () { return sel; },
    candidates: function () { return cands; },
    renderLatex: renderLatex,
    onCommit: null,
    onSelect: null,
  };
  root.MathCursorPopup = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
