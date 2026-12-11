// LaTeX → MathML pour le collage dans Word Mac (ADR
// 2026-12-11-Feat-macos-input-method-host). KaTeX en mode display (bornes de
// lim/∑/∏ dessous, ∫ à droite, comme LatexToOmml), puis retouches sur l'arbre :
// réglages validés sur les 753 formules de fixtures.json (spike
// spikes/mac-equation-paste/README.md).
(function () {
  var MML = "http://www.w3.org/1998/Math/MathML";

  window.mcToMathML = function (latex) {
    var html = katex.renderToString(latex, { output: "mathml", displayMode: true, throwOnError: false });
    // Analyse XML, pas HTML : le parseur HTML place le contenu des <mi>/<mo>
    // dans l'espace de noms XHTML (points d'intégration texte de MathML).
    var doc = new DOMParser().parseFromString(html, "application/xml");
    if (doc.getElementsByTagName("parsererror").length) { return null; }
    var math = doc.getElementsByTagNameNS(MML, "math")[0];
    if (!math) { return null; }
    // display="block" ferait une équation centrée sur sa ligne : on reste inline.
    math.removeAttribute("display");
    // <semantics><mrow/><annotation/></semantics> → contenu seul.
    var sem = math.querySelector(":scope > semantics");
    if (sem) {
      var ann = sem.querySelector(":scope > annotation");
      if (ann) { ann.remove(); }
      while (sem.firstChild) { math.insertBefore(sem.firstChild, sem); }
      sem.remove();
    }
    // Word prend un `;` séparateur pour un délimiteur : intervalles cassés.
    math.querySelectorAll("mo[separator]").forEach(function (e) { e.removeAttribute("separator"); });
    math.querySelectorAll('mo[stretchy="false"]').forEach(function (e) {
      var t = e.textContent;
      if (t === "[" || t === "]") { e.setAttribute("fence", "false"); }
    });
    // \mathbin{/\!/} : KaTeX met des <mi> dans un <mo>, Word perd un « / ».
    math.querySelectorAll("mo").forEach(function (e) {
      if (e.children.length === 0) { return; }
      var kids = Array.prototype.slice.call(e.children);
      if (!kids.every(function (c) { return c.localName === "mi" || c.localName === "mtext"; })) { return; }
      var mo = doc.createElementNS(MML, "mo");
      mo.textContent = kids.filter(function (c) { return c.localName === "mi"; })
        .map(function (c) { return c.textContent; }).join("");
      e.replaceWith(mo);
    });
    return new XMLSerializer().serializeToString(math);
  };
})();
