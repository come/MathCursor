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
"""Libellés de l'extension, français ou anglais (pur).

La langue suit l'interface de LibreOffice (`set_lang`, appelé par `runtime`) :
français si elle est en français, anglais sinon, comme `Strings.cs` côté Word.
"""

_lang = "fr"

_T = {
    "more": ("voir plus", "show more"),
    "nothing_here": ("MathCursor : rien à convertir ici", "MathCursor: nothing to convert here"),
    "nothing_selection": ("MathCursor : rien à convertir dans la sélection",
                          "MathCursor: nothing to convert in the selection"),
    "paused": ("MathCursor : détection auto en pause pour ce document, Ctrl+Espace pour reprendre",
               "MathCursor: auto-detection paused for this document, Ctrl+Space to resume"),
    "engine_missing": ("Moteur MathCursor introuvable (binaire analyze).",
                       "MathCursor engine not found (analyze binary)."),
    "auto_unavailable": ("Détection automatique indisponible : modèle introuvable.\n"
                         "Ctrl+Espace reste utilisable.",
                         "Auto-detection unavailable: model not found.\n"
                         "Ctrl+Space still works."),
    "auto_on": ("Détection automatique activée.\nTape des maths : la popup apparaît "
                "(↓/↑ choisir, Entrée valider, Échap mettre en pause).",
                "Auto-detection on.\nType some math: the popup appears "
                "(↓/↑ to choose, Enter to accept, Esc to pause)."),
    "auto_off": ("Détection automatique désactivée.\nCtrl+Espace reste utilisable.",
                 "Auto-detection off.\nCtrl+Space still works."),
    "about_title": ("MathCursor : à propos / licence", "MathCursor: about / license"),
    "error": ("MathCursor erreur", "MathCursor error"),
    "auto_on_status": ("MathCursor : détection pendant la frappe activée",
                       "MathCursor: suggestions while typing on"),
    "auto_off_status": ("MathCursor : détection pendant la frappe désactivée, Ctrl+Espace reste disponible",
                        "MathCursor: suggestions while typing off, Ctrl+Space stays available"),
    "physchem_on": ("MathCursor : mode physique-chimie activé pour ce document",
                    "MathCursor: physics-chemistry mode on for this document"),
    "physchem_off": ("MathCursor : mode physique-chimie désactivé pour ce document",
                     "MathCursor: physics-chemistry mode off for this document"),
    "units_on": ("MathCursor : unités reconnues dans ce document",
                 "MathCursor: units recognized in this document"),
    "units_off": ("MathCursor : unités non reconnues dans ce document",
                  "MathCursor: units not recognized in this document"),
    "settings_title": ("Paramètres MathCursor", "MathCursor settings"),
    "update_available": ("MathCursor : version %s disponible (menu MathCursor, À propos)",
                         "MathCursor: version %s available (MathCursor menu, About)"),
    "report_title": ("Signaler une erreur", "Report an error"),
    "report_sent": ("MathCursor : signalement envoyé, merci", "MathCursor: report sent, thank you"),
    "report_failed": ("MathCursor : envoi du signalement impossible (pas de connexion ?)",
                      "MathCursor: could not send the report (no connection?)"),
    "tutorial_missing": ("Tutoriel introuvable dans l'extension.", "Tutorial not found in the extension."),
    "study_add_sign_row": ("＋ ligne de signe", "＋ sign row"),
    "study_add_variation_row": ("＋ ligne de variation", "＋ variation row"),
    "study_delete_row": ("Supprimer la ligne", "Delete the row"),
    "study_toggle_forbidden": ("‖  valeur interdite", "‖  forbidden value"),
    "study_add_value_left": ("＋ valeur de x à gauche", "＋ x value on the left"),
    "study_add_value_right": ("＋ valeur de x à droite", "＋ x value on the right"),
    "study_delete_value": ("Supprimer cette valeur de x", "Delete this x value"),
    "curve_title": ("Courbes", "Curves"),
    "curve_edit": ("Modifier la courbe…", "Edit the curve…"),
    "curve_nothing": ("MathCursor : aucune fonction à tracer", "MathCursor: no function to plot"),
    "edit_box": ("Encadrer cette formule", "Box this formula"),
    "edit_unbox": ("Retirer le cadre", "Remove the box"),
    "edit_revert": ("Revenir à la saisie initiale", "Revert to original input"),
}


def set_lang(locale):
    """`locale` : locale de l'interface (« fr », « fr-FR », « en-US »…)."""
    global _lang
    _lang = "fr" if str(locale or "").lower().startswith("fr") else "en"


def lang():
    return _lang


def t(key):
    fr, en = _T[key]
    return fr if _lang == "fr" else en
