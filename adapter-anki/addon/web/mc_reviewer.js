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


// Révision : popup dans le champ de réponse tapée (#typeans).
//
// Tout le contenu du champ est la formule. Pendant la frappe, la popup s'ouvre
// juste sous le champ avec les lectures du moteur (la première est sélectionnée).
// Entrée, Tab ou un clic VALIDE la lecture choisie : la popup se ferme et la
// formule apparaît en aperçu sous le champ. Entrée ensuite montre le verso : la
// valeur du champ devient alors `\(latex\)` de la lecture validée.
// Reprendre la frappe efface l'aperçu et rouvre la popup. Échap referme la popup :
// la réponse part alors telle qu'elle est tapée.
//
// Python appelle MathCursorReviewer.attach(active) à chaque question ; `active`
// est faux quand la réponse attendue n'a pas de formule (cartes de vocabulaire).
(function (root) {
  "use strict";

  var script = document.currentScript;
  var engine = root.MathCursorEngine;
  var popup = root.MathCursorPopup;
  var input = null;
  var preview = null;
  var chosen = null;     // lecture validée, envoyée à la place du texte tapé
  var dismissed = false; // Échap : pas de conversion pour cette réponse
  var waiting = 0;       // attente du champ de réponse
  var seq = 0;           // numéro de la dernière lecture demandée

  // Réglages : passés par Python dans l'URL du script (la page de l'éditeur
  // interdit les scripts en ligne).
  var params = new URL(script.src).searchParams;
  var settings = {
    culture: params.get("culture") === "us" ? "us" : "fr",
    physchem: params.get("physchem") === "1",
    units: params.get("units") !== "0",
    autoPopup: params.get("auto") === "1",
    tabValidate: params.get("tab") !== "0",
    showLatex: params.get("latex") === "1",
    playSounds: params.get("sounds") === "1",
  };
  function config() { return settings; }
  // Culture du protocole moteur : langue + modes (cf. `culture_of`, mc_engine::service).
  function cultureToken() {
    return settings.culture + (settings.physchem ? "+physchem" : "") + (settings.units ? "" : "+nounits");
  }

  engine.load().catch(function (e) {
    console.error("MathCursor : moteur indisponible", e);
  });

  function showPreview(cand) {
    if (!preview) { return; }
    preview.textContent = "";
    if (cand) { popup.renderLatex(cand.latex, preview, false); }
  }

  // Lit le champ et ouvre la popup sous lui.
  function suggest() {
    if (!input) { return; }
    var value = input.value.replace(/ /g, " ");
    var mine = ++seq;
    if (dismissed || !value.trim()) { popup.hide(); return; }
    // Le moteur tourne dans un worker : une réponse dépassée par une frappe est ignorée.
    engine.request(cultureToken() + "\t" + value).then(function (r) {
      if (mine !== seq || !input) { return; }
      if (!r || !r.ranked || r.ranked.length === 0) { popup.hide(); return; }
      popup.show(r.ranked, input.getBoundingClientRect(), {
        selected: 0,
        showLatex: config().showLatex,
        lang: config().culture === "us" ? "en" : "fr",
      });
    }, function () {});
  }

  // Frappe : la lecture validée ne correspond plus au texte.
  function onInput() {
    chosen = null;
    showPreview(null);
    suggest();
  }

  // Valide une lecture : aperçu sous le champ, popup fermée.
  function validate(cand) {
    if (!cand) { return; }
    seq++;
    chosen = cand;
    popup.hide();
    showPreview(cand);
    if (config().playSounds) { popup.playSound("validate"); }
  }

  function onKeyDown(ev) {
    if (!popup.isOpen()) {
      if (ev.key === "Escape" && dismissed) {
        dismissed = false;
        suggest();
        ev.preventDefault();
      } else if (ev.key === "Enter" && chosen) {
        // Pas de preventDefault : Anki affiche le verso avec la lecture validée.
        input.value = "\\(" + chosen.latex + "\\)";
      }
      return;
    }
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      popup.nav(ev.key === "ArrowDown" ? 1 : -1);
    } else if (ev.key === "Escape") {
      dismissed = true;
      seq++;
      popup.hide();
    } else if (ev.key === "Enter" || (ev.key === "Tab" && config().tabValidate)) {
      validate(popup.candidates()[Math.max(0, popup.selected())]);
    } else {
      return;
    }
    // La touche a servi à la popup : ni saut de champ, ni affichage du verso.
    ev.preventDefault();
    ev.stopPropagation();
  }

  function attach(active) {
    seq++;
    popup.hide();
    input = null;
    preview = null;
    chosen = null;
    dismissed = false;
    clearTimeout(waiting);
    if (!active) { return; }
    // Anki affiche la question de façon asynchrone : le champ n'existe pas encore
    // quand Python nous appelle. On l'attend (au verso, #typeans est un <code>).
    var tries = 0;
    (function waitForInput() {
      var el = document.getElementById("typeans");
      if (el && el.tagName === "INPUT" && !el.dataset.mc) { bind(el); return; }
      if (++tries < 60) { waiting = setTimeout(waitForInput, 50); }
    })();
  }

  function bind(el) {
    el.dataset.mc = "1";
    input = el;
    input.setAttribute("autocomplete", "off");
    input.setAttribute("spellcheck", "false");
    preview = document.createElement("div");
    preview.className = "mc-preview";
    (input.closest("center") || input).insertAdjacentElement("afterend", preview);
    input.addEventListener("input", onInput);
    input.addEventListener("keydown", onKeyDown, true);
    input.addEventListener("blur", function () { seq++; popup.hide(); });
    input.addEventListener("focus", function () { if (!chosen) { suggest(); } });
  }

  // Clic sur une ligne de la popup : valide cette lecture.
  popup.onCommit = function (i, cand) { validate(cand); };
  root.addEventListener("resize", function () { popup.hide(); });

  // Réglages modifiés depuis la fenêtre MathCursor : pris en compte tout de suite.
  function apply(next) {
    for (var k in next) { if (k in settings) { settings[k] = next[k]; } }
    if (!chosen) { suggest(); }
  }

  root.MathCursorReviewer = { attach: attach, apply: apply };
})(window);
