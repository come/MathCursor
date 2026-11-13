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

// Éditeur de cartes : conversion de la zone math autour du caret.
//
//   Ctrl+Espace   lit la plus longue zone lisible autour du caret (verbe TRIGGER).
//                 Une seule lecture sûre : insertion directe. Sinon : popup, premier
//                 candidat sélectionné.
//   Automatique   (réglage auto_popup) même lecture pendant la frappe ; la popup ne
//                 s'ouvre que si la zone se termine au caret et ressemble à une
//                 formule. Rien n'est sélectionné : Entrée reste un saut de ligne,
//                 Tab valide le premier candidat, les flèches naviguent.
//   Échap         ferme la popup et met l'automatique en pause sur cette zone.
//
// Le texte analysé est le texte continu du champ autour du caret, borné par les
// formules déjà insérées, les images et les sauts de ligne. La zone validée est
// remplacée par un élément <anki-mathjax>, qu'Anki enregistre en \( … \).
(function (root) {
  "use strict";

  var script = document.currentScript;
  var engine = root.MathCursorEngine;
  var popup = root.MathCursorPopup;

  // Éléments qui coupent le texte continu (formules, images, sauts de ligne).
  var BREAK = { BR: 1, IMG: 1, "ANKI-MATHJAX": 1, "ANKI-FRAME": 1, HR: 1, TABLE: 1 };
  var BLOCK = { DIV: 1, P: 1, LI: 1, UL: 1, OL: 1, BLOCKQUOTE: 1, PRE: 1,
                H1: 1, H2: 1, H3: 1, H4: 1, H5: 1, H6: 1, TD: 1, TH: 1, TR: 1 };

  var pending = null;    // zone en attente de choix : {nodes, start, end}
  var pausedKey = null;  // zone mise en pause par Échap (mode automatique)
  var seq = 0;           // numéro de la dernière lecture demandée
  var lastInsert = null; // dernière conversion, annulable par Ctrl+Z : {element, source}
  var skipAuto = false;  // la prochaine modification ne rouvre pas la popup automatique
  var timer = 0;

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
  function culture() { return config().culture || "fr"; }
  // Culture du protocole moteur : langue + modes (cf. `culture_of`, mc_engine::service).
  function cultureToken() {
    return settings.culture + (settings.physchem ? "+physchem" : "") + (settings.units ? "" : "+nounits");
  }

  engine.load().catch(function (e) {
    console.error("MathCursor : moteur indisponible", e);
  });

  // Champ en cours d'édition : les champs d'Anki vivent dans des shadow roots ouverts.
  function activeEditable() {
    var a = document.activeElement;
    while (a && a.shadowRoot && a.shadowRoot.activeElement) { a = a.shadowRoot.activeElement; }
    return a && a.isContentEditable ? a : null;
  }

  function selectionOf(editable) {
    var rootNode = editable.getRootNode();
    return rootNode.getSelection ? rootNode.getSelection() : document.getSelection();
  }

  // Aplatit le champ en nœuds texte, `null` marquant une coupure.
  function flatten(node, out) {
    for (var child = node.firstChild; child; child = child.nextSibling) {
      if (child.nodeType === Node.TEXT_NODE) {
        out.push(child);
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        if (BREAK[child.nodeName]) { out.push(null); continue; }
        var block = BLOCK[child.nodeName];
        if (block) { out.push(null); }
        flatten(child, out);
        if (block) { out.push(null); }
      }
    }
    return out;
  }

  // Position texte du caret : un caret posé entre deux nœuds est ramené au nœud
  // texte voisin.
  function caretText(sel) {
    var node = sel.focusNode, offset = sel.focusOffset;
    if (!node) { return null; }
    if (node.nodeType === Node.TEXT_NODE) { return { node: node, offset: offset }; }
    var before = node.childNodes[offset - 1], after = node.childNodes[offset];
    if (before && before.nodeType === Node.TEXT_NODE) { return { node: before, offset: before.data.length }; }
    if (after && after.nodeType === Node.TEXT_NODE) { return { node: after, offset: 0 }; }
    return null;
  }

  // Texte continu autour du caret : {nodes, text, caret} (offsets UTF-16), ou null.
  function runAtCaret() {
    var editable = activeEditable();
    if (!editable) { return null; }
    var sel = selectionOf(editable);
    if (!sel || !sel.isCollapsed) { return null; }
    var pos = caretText(sel);
    if (!pos || !editable.contains(pos.node)) { return null; }
    var flat = flatten(editable, []);
    var at = flat.indexOf(pos.node);
    if (at < 0) { return null; }
    var first = at, last = at;
    while (first > 0 && flat[first - 1] !== null) { first--; }
    while (last < flat.length - 1 && flat[last + 1] !== null) { last++; }
    var nodes = flat.slice(first, last + 1);
    var text = "", caret = 0;
    for (var i = 0; i < nodes.length; i++) {
      if (nodes[i] === pos.node) { caret = text.length + pos.offset; }
      text += nodes[i].data;
    }
    // L'espace insécable que le navigateur pose en fin de ligne est un espace.
    return { nodes: nodes, text: text.replace(/ /g, " "), caret: caret };
  }

  // Position (nœud, offset) d'un offset du texte continu.
  function locate(nodes, offset, preferEnd) {
    var seen = 0;
    for (var i = 0; i < nodes.length; i++) {
      var len = nodes[i].data.length;
      if (offset < seen + len || (offset === seen + len && (preferEnd || i === nodes.length - 1))) {
        return { node: nodes[i], offset: offset - seen };
      }
      seen += len;
    }
    var lastNode = nodes[nodes.length - 1];
    return { node: lastNode, offset: lastNode.data.length };
  }

  function rangeOf(zone) {
    var a = locate(zone.nodes, zone.start, false), b = locate(zone.nodes, zone.end, true);
    var range = document.createRange();
    range.setStart(a.node, a.offset);
    range.setEnd(b.node, b.offset);
    return range;
  }

  // Lecture de la zone autour du caret. Le moteur tourne dans un worker : la
  // réponse arrive après coup, `then` n'est appelé que si elle est encore à jour
  // (aucune frappe ni autre lecture entre-temps) ; null s'il n'y a rien à lire.
  function read(run, then) {
    var mine = ++seq;
    engine.request("TRIGGER\t" + cultureToken() + "\t"
      + JSON.stringify({ text: run.text, caret: run.caret })).then(function (r) {
      if (mine !== seq) { return; }
      then(r && r.start >= 0 && r.ranked && r.ranked.length > 0 ? r : null);
    }, function () {});
  }

  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  // Remplace la zone par la formule. execCommand déclenche l'enregistrement du
  // champ par Anki.
  function insert(zone, latex) {
    var editable = activeEditable();
    if (!editable) { return; }
    var sel = selectionOf(editable);
    var zoneRange = rangeOf(zone);
    var source = zoneRange.toString();
    sel.removeAllRanges();
    sel.addRange(zoneRange);
    var known = Array.prototype.slice.call(editable.querySelectorAll("anki-mathjax"));
    document.execCommand("insertHTML", false,
      "<anki-mathjax>" + escapeHtml(latex) + "</anki-mathjax>");
    // Le navigateur laisse le caret AVANT la formule : on le pose juste après, pour
    // que la frappe continue à la suite. Anki enveloppe la formule dans un
    // <anki-frame> ; selon le moment, l'enveloppe existe déjà ou arrive juste après.
    var added = Array.prototype.slice.call(editable.querySelectorAll("anki-mathjax"))
      .filter(function (el) { return known.indexOf(el) < 0; })[0];
    if (!added) { return; }
    if (config().playSounds) { popup.playSound("validate"); }
    lastInsert = { element: added, source: source };
    var after = function () {
      if (!added.isConnected) { return; }
      var range = document.createRange();
      range.setStartAfter(added.closest("anki-frame") || added);
      range.collapse(true);
      sel.removeAllRanges();
      sel.addRange(range);
    };
    after();
    setTimeout(after, 0);
  }

  // Ctrl+Z juste après une conversion : on rend nous-mêmes le texte tapé. L'annulation
  // du navigateur n'est pas fiable ici, Anki ayant retouché la formule insérée
  // (enveloppe <anki-frame>, rendu en image) en dehors de la pile d'annulation.
  function revertLast() {
    var last = lastInsert;
    lastInsert = null;
    if (!last || !last.element.isConnected) { return false; }
    var editable = activeEditable();
    if (!editable || !editable.contains(last.element)) { return false; }
    var range = document.createRange();
    range.selectNode(last.element.closest("anki-frame") || last.element);
    var sel = selectionOf(editable);
    sel.removeAllRanges();
    sel.addRange(range);
    skipAuto = true; // le texte rendu ne doit pas rouvrir la popup aussitôt
    document.execCommand("insertText", false, last.source);
    return true;
  }

  function close() {
    seq++;
    popup.hide();
    pending = null;
  }

  function open(run, r, selected) {
    pending = { nodes: run.nodes, start: r.start, end: r.end };
    var rect = rangeOf(pending).getBoundingClientRect();
    popup.show(r.ranked, rect, {
      selected: selected,
      showLatex: config().showLatex,
      source: run.text.slice(r.start, r.end),
      lang: culture() === "us" ? "en" : "fr",
    });
  }

  function zoneKey(run, r) { return run.text.slice(0, r.start).length + ":" + run.nodes.length; }

  // Ctrl+Espace.
  function trigger() {
    close();
    pausedKey = null;
    var run = runAtCaret();
    if (!run) { return; }
    read(run, function (r) {
      if (!r) { return; }
      if (r.decision === "auto") {
        insert({ nodes: run.nodes, start: r.start, end: r.end }, r.ranked[0].latex);
      } else {
        open(run, r, 0);
      }
    });
  }

  // Mode automatique : ne s'ouvre que sur ce qui ressemble à une formule.
  function looksLikeMath(zoneText) {
    return zoneText.trim().length >= 2 && /[0-9+\-*\/^=<>_()]/.test(zoneText);
  }

  function auto() {
    var run = runAtCaret();
    if (!run) { close(); return; }
    // Double espace avant le caret : l'élève est sorti de la formule.
    if (/ {2}$/.test(run.text.slice(0, run.caret))) { close(); return; }
    read(run, function (r) {
      if (!r || r.end !== run.caret || !looksLikeMath(run.text.slice(r.start, r.end))) { return; }
      if (pausedKey !== null && pausedKey === zoneKey(run, r)) { return; }
      pausedKey = null;
      open(run, r, -1);
    });
  }

  popup.onCommit = function (i, cand) {
    var zone = pending;
    close();
    if (zone) { insert(zone, cand.latex); }
  };

  document.addEventListener("keydown", function (ev) {
    if (ev.ctrlKey && !ev.altKey && !ev.metaKey && (ev.code === "Space" || ev.key === " ")) {
      if (!activeEditable()) { return; }
      ev.preventDefault();
      ev.stopPropagation();
      trigger();
      return;
    }
    var undo = ev.ctrlKey && !ev.altKey && !ev.shiftKey && (ev.code === "KeyZ" || ev.key === "z" || ev.key === "Z");
    if (undo && lastInsert) {
      close();
      if (revertLast()) {
        ev.preventDefault();
        ev.stopPropagation();
        return;
      }
    } else if (lastInsert && ["Control", "Shift", "Alt", "Meta"].indexOf(ev.key) < 0
               && !(ev.ctrlKey && (ev.code === "Space" || ev.key === " "))) {
      // Toute autre frappe : la conversion n'est plus la dernière action.
      lastInsert = null;
    }
    if (!popup.isOpen()) { return; }
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      popup.nav(ev.key === "ArrowDown" ? 1 : -1);
    } else if (ev.key === "Enter" && !ev.shiftKey && popup.selected() >= 0) {
      popup.activate(false);
    } else if (ev.key === "Tab" && config().tabValidate !== false) {
      popup.activate(true);
    } else if (ev.key === "Escape") {
      var run = runAtCaret();
      if (run && pending) { pausedKey = zoneKey(run, pending); }
      close();
    } else {
      // Toute autre touche : Entrée sans sélection ferme la popup et passe au champ.
      if (ev.key === "Enter") { close(); }
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
  }, true);

  document.addEventListener("input", function (ev) {
    close();
    // Ctrl+Z après une insertion : le navigateur rend le texte d'origine
    // SÉLECTIONNÉ (la frappe suivante l'écraserait). On repose le caret à la fin.
    if (ev.inputType === "historyUndo") {
      var editable = activeEditable();
      var sel = editable && selectionOf(editable);
      if (sel && !sel.isCollapsed) { sel.collapseToEnd(); }
      return;
    }
    if (skipAuto) { skipAuto = false; clearTimeout(timer); return; }
    if (!config().autoPopup) { return; }
    clearTimeout(timer);
    timer = setTimeout(auto, 90);
  }, true);

  document.addEventListener("focusout", close, true);
  document.addEventListener("scroll", close, true);
  document.addEventListener("mousedown", function (ev) {
    if (!(ev.target.closest && ev.target.closest(".mc-popup"))) { close(); }
  }, true);

  // Réglages modifiés depuis la fenêtre MathCursor : pris en compte tout de suite.
  function apply(next) {
    close();
    for (var k in next) { if (k in settings) { settings[k] = next[k]; } }
  }

  root.MathCursorEditor = { trigger: trigger, runAtCaret: runAtCaret, settings: settings, apply: apply };
})(window);
