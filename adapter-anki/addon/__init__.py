# MathCursor: capturing mathematical intent from linear keyboard input.
# Copyright (C) 2026  Côme de Percin
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Add-on Anki MathCursor : popup de choix dans l'éditeur de cartes et dans le
champ de réponse tapée en révision. Cf. ADR 2026-11-13-Feat-anki-addon-host.

Le moteur tourne dans la webview (WASM, web/mc_engine.wasm) : ce module ne fait
qu'injecter les scripts et remplacer le rendu de la comparaison au verso.
"""

import html
import json
import weakref
from urllib.parse import urlencode

from aqt import gui_hooks, mw
from aqt.qt import QAction
from aqt.reviewer import Reviewer

from . import compare, settings

try:
    from aqt.editor import Editor
except ImportError:  # pragma: no cover
    Editor = None

_PACKAGE = mw.addonManager.addonFromModule(__name__)
_BASE = "/_addons/%s/web" % _PACKAGE

mw.addonManager.setWebExports(__name__, r"web/.*")

_LABELS = {
    "fr": {"yours": "Ta réponse", "expected": "Réponse attendue",
           "same": "identique", "check": "à comparer"},
    "us": {"yours": "Your answer", "expected": "Expected answer",
           "same": "identical", "check": "compare"},
}


def _config():
    conf = mw.addonManager.getConfig(__name__) or {}
    return {
        "culture": "us" if conf.get("culture") == "us" else "fr",
        "physchem": bool(conf.get("physchem", False)),
        "units": bool(conf.get("units", True)),
        "autoPopup": bool(conf.get("auto_popup", True)),
        "tabValidate": bool(conf.get("tab_validate", True)),
        "showLatex": bool(conf.get("show_latex", False)),
        "playSounds": bool(conf.get("play_sounds", False)),
    }


def _host_script(name):
    """URL du script d'écran, réglages en paramètres : la page de l'éditeur
    interdit les scripts en ligne (politique `script-src` d'Anki)."""
    conf = _config()
    query = urlencode({
        "culture": conf["culture"],
        "physchem": int(conf["physchem"]),
        "units": int(conf["units"]),
        "auto": int(conf["autoPopup"]),
        "tab": int(conf["tabValidate"]),
        "latex": int(conf["showLatex"]),
        "sounds": int(conf["playSounds"]),
    })
    return "%s/%s?%s" % (_BASE, name, query)


def _is_legacy_editor(context):
    return Editor is not None and isinstance(context, Editor)


def _inject(web_content, context):
    """Éditeur (classique) et révision : scripts chargés avec la page."""
    if isinstance(context, Reviewer):
        host = "mc_reviewer.js"
    elif _is_legacy_editor(context):
        host = "mc_editor.js"
    else:
        return
    web_content.css.append(_BASE + "/katex/katex.min.css")
    web_content.css.append(_BASE + "/mc_popup.css")
    for name in ("katex/katex.min.js", "mc_engine.js", "mc_popup.js"):
        web_content.js.append(_BASE + "/" + name)
    web_content.js.append(_host_script(host))


# Nouvel éditeur (page SvelteKit, sans stdHtml) : chargement après coup.
_LATE_LOADER = """
(function () {
  if (window.MathCursorEditor || window.__mcLoading) { return; }
  window.__mcLoading = true;
  var base = %(base)s;
  ["katex/katex.min.css", "mc_popup.css"].forEach(function (href) {
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = base + "/" + href;
    document.head.appendChild(link);
  });
  var scripts = [base + "/katex/katex.min.js", base + "/mc_engine.js",
                 base + "/mc_popup.js", %(host)s];
  (function next(i) {
    if (i >= scripts.length) { return; }
    var s = document.createElement("script");
    s.src = scripts[i];
    s.onload = function () { next(i + 1); };
    document.head.appendChild(s);
  })(0);
})();
"""


_editors = weakref.WeakSet()  # éditeurs ouverts, pour leur pousser un changement de réglages


def _apply_settings():
    """Pousse les réglages aux écrans déjà ouverts : pas besoin de les rouvrir."""
    payload = json.dumps(_config())
    for editor in list(_editors):
        try:
            editor.web.eval(
                "window.MathCursorEditor && MathCursorEditor.apply(%s);" % payload)
        except Exception:  # éditeur en cours de fermeture
            pass
    if mw.state == "review":
        mw.reviewer.web.eval(
            "window.MathCursorReviewer && MathCursorReviewer.apply(%s);" % payload)


def _open_settings(parent=None):
    settings.show(parent, __name__, _apply_settings)


def _editor_buttons(buttons, editor):
    """Bouton « MathCursor » dans la barre de l'éditeur de cartes : ouvre les réglages."""
    buttons.append(editor.addButton(
        icon=None,
        cmd="mathcursor_settings",
        func=lambda ed: _open_settings(ed.parentWindow),
        tip="Réglages MathCursor (physique-chimie, unités, popup…)",
        label="MathCursor",
    ))


def _editor_did_init(editor):
    _editors.add(editor)
    if _is_legacy_editor(editor):
        return
    editor.web.eval(_LATE_LOADER % {
        "base": json.dumps(_BASE), "host": json.dumps(_host_script("mc_editor.js"))})


def _question_shown(card):
    """Active la popup du champ de réponse si la réponse attendue contient une formule."""
    reviewer = mw.reviewer
    expected = getattr(reviewer, "typeCorrect", None) or ""
    active = compare.has_formula(expected)
    reviewer.web.eval(
        "window.MathCursorReviewer && MathCursorReviewer.attach(%s);" % json.dumps(active))


def _display(text):
    """Formules en grand (fractions non tassées) dans la comparaison du verso."""
    return text.replace("\\(", "\\(\\displaystyle ")


def _render_compared(output, initial_expected, initial_provided, type_pattern):
    """Verso : les deux formules côte à côte au lieu du diff caractère par caractère."""
    if not compare.has_formula(initial_expected):
        return output
    labels = _LABELS[_config()["culture"]]
    expected = _display(html.escape(compare.plain(initial_expected).strip()))
    provided = (initial_provided or "").strip()
    if not provided:
        return ('<div class="mc-compare"><div class="mc-side">'
                '<div class="mc-label">%s</div>%s</div></div>' % (labels["expected"], expected))
    same = compare.same(initial_expected, provided)
    return (
        '<div class="mc-compare %s">'
        '<div class="mc-side"><div class="mc-label">%s</div>%s</div>'
        '<div class="mc-side"><div class="mc-label">%s</div>%s</div>'
        '<div class="mc-verdict">%s</div>'
        '</div>'
    ) % (
        "mc-same" if same else "mc-check",
        labels["yours"], _display(html.escape(provided)),
        labels["expected"], expected,
        labels["same"] if same else labels["check"],
    )


def _add_menu():
    action = QAction("MathCursor…", mw)
    action.triggered.connect(lambda: _open_settings(mw))
    mw.form.menuTools.addAction(action)


_add_menu()
# « Configuration » dans la liste des extensions ouvre la même fenêtre.
mw.addonManager.setConfigAction(__name__, lambda: _open_settings(mw))

gui_hooks.webview_will_set_content.append(_inject)
gui_hooks.editor_did_init_buttons.append(_editor_buttons)
gui_hooks.editor_did_init.append(_editor_did_init)
gui_hooks.reviewer_did_show_question.append(_question_shown)
gui_hooks.reviewer_will_render_compared_answer.append(_render_compared)
