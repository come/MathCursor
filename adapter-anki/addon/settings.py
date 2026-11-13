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

"""Fenêtre de réglages MathCursor (cases à cocher), ouverte depuis le bouton de
l'éditeur de cartes, le menu Outils, ou « Configuration » dans la liste des
extensions. Remplace l'édition à la main du JSON de configuration."""

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

# (clé de config, libellé, valeur par défaut)
_CHECKS = [
    ("physchem", "Mode physique-chimie (H2O, Fe2+, équations de réaction)", False),
    ("units", "Reconnaître les unités (3 m/s, 5 kg)", True),
    ("auto_popup", "Ouvrir la popup pendant la frappe dans l'éditeur de cartes", True),
    ("tab_validate", "Tab valide le premier candidat", True),
    ("show_latex", "Afficher le LaTeX sous chaque candidat", False),
    ("play_sounds", "Jouer un petit son à la validation d'une formule", False),
]
_CULTURES = [("fr", "Français"), ("us", "English (US)")]


def show(parent, addon_module, on_saved):
    """Ouvre la fenêtre ; `on_saved()` est appelé après enregistrement."""
    conf = dict(mw.addonManager.getConfig(addon_module) or {})

    dialog = QDialog(parent or mw)
    dialog.setWindowTitle("MathCursor")
    layout = QVBoxLayout(dialog)

    form = QFormLayout()
    culture = QComboBox()
    for code, label in _CULTURES:
        culture.addItem(label, code)
    culture.setCurrentIndex(1 if conf.get("culture") == "us" else 0)
    form.addRow("Langue des mots-clés", culture)
    layout.addLayout(form)

    boxes = {}
    for key, label, default in _CHECKS:
        box = QCheckBox(label)
        box.setChecked(bool(conf.get(key, default)))
        layout.addWidget(box)
        boxes[key] = box

    hint = QLabel("Ctrl+Espace convertit toujours la formule autour du curseur.")
    hint.setEnabled(False)
    layout.addWidget(hint)

    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    if not dialog.exec():
        return
    conf["culture"] = culture.currentData()
    for key, box in boxes.items():
        conf[key] = box.isChecked()
    mw.addonManager.writeConfig(addon_module, conf)
    on_saved()
