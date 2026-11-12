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

# -*- coding: utf-8 -*-
"""MathCursor — extension LibreOffice Writer : points d'entrée des macros.

Ce fichier ne fait que localiser l'extension et déléguer au paquet `mc_lo`
(logique) : LibreOffice peut charger ce script une fois par document, alors que
`mc_lo` n'existe qu'en un exemplaire (moteur, modèle NER et popup partagés).

Deux modes de chargement :
  - installé (.oxt) : binaires, modèle NER et assets pris dans l'extension ;
  - dev (ce fichier copié dans <profil>/user/Scripts/python/) : variable
    d'environnement MATHCURSOR_DEV = racine du dépôt (binaires de
    rust/target/release, modèle de models/latest).
"""
import os
import sys
import traceback

import uno

_EXT_ID = "fr.mathcursor.libreoffice"


def _ext_root():
    """Racine de l'extension installée. Dans le contexte script de LibreOffice,
    le chemin du module n'est pas défini : on passe par le
    PackageInformationProvider (robuste quand le cache uno_packages change)."""
    ctx = uno.getComponentContext()
    pip = ctx.getValueByName("/singletons/com.sun.star.deployment.PackageInformationProvider")
    return uno.fileUrlToSystemPath(pip.getPackageLocation(_EXT_ID))


try:
    _root = _ext_root() or None
except Exception:
    _root = None
_dev = os.environ.get("MATHCURSOR_DEV") or None

for _p in (_root, os.path.join(_dev, "adapter-libreoffice") if _dev else None):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from mc_lo import app, runtime, writer  # noqa: E402

runtime.configure(_root, _dev)


def _doc():
    return XSCRIPTCONTEXT.getDocument()  # noqa: F821 (injecté par LibreOffice)


def _guard(fn, *args, **kw):
    """Une erreur dans une macro s'affiche (sinon échec silencieux) et se journalise."""
    try:
        fn(*args, **kw)
    except Exception as e:  # noqa: BLE001
        runtime.log("erreur: " + traceback.format_exc())
        if kw.get("quiet"):
            return
        try:
            writer.message(_doc(), "MathCursor erreur :\n%r\n\n%s" % (e, traceback.format_exc()))
        except Exception:
            pass


def trigger(*args):
    """Ctrl+Espace : convertit la sélection, sinon la zone autour du caret ;
    popup déjà ouverte → étend la zone d'un cran à gauche."""
    _guard(app.trigger, _doc())


# Ancien nom (raccourcis liés à la main avant la 0.2).
convert_selection = trigger


def autodetect_start(*args):
    """Active la détection automatique (menu)."""
    _guard(app.autodetect_start, _doc(), True)


def autodetect_autostart(*args):
    """Branche le document à son ouverture, sans boîte d'information (Job, qui
    passe le document en argument)."""
    try:
        doc = args[0] if args and hasattr(args[0], "getCurrentController") else _doc()
        app.autodetect_start(doc, False)
    except Exception:
        runtime.log("erreur: " + traceback.format_exc())


def autodetect_stop(*args):
    """Désactive la détection automatique (menu)."""
    _guard(app.autodetect_stop, _doc())


def toggle_autodetect(*args):
    """Bascule la détection pendant la frappe."""
    _guard(app.toggle_autodetect, _doc())


def toggle_physchem(*args):
    """Bascule le mode physique-chimie du document."""
    _guard(app.toggle_physchem, _doc())


def toggle_units(*args):
    """Bascule la reconnaissance des unités dans le document."""
    _guard(app.toggle_units, _doc())


def settings(*args):
    """Ouvre la fenêtre Paramètres."""
    _guard(app.open_settings, _doc())


def callout_theorem(*args):
    """Encadré Théorème."""
    _guard(app.callout, _doc(), "theorem")


def callout_definition(*args):
    """Encadré Définition."""
    _guard(app.callout, _doc(), "definition")


def callout_example(*args):
    """Encadré Exemple."""
    _guard(app.callout, _doc(), "example")


def callout_property(*args):
    """Encadré Propriété."""
    _guard(app.callout, _doc(), "property")


def columns_1(*args):
    """Bloc d'une colonne."""
    _guard(app.columns, _doc(), 1)


def columns_2(*args):
    """Deux colonnes."""
    _guard(app.columns, _doc(), 2)


def columns_3(*args):
    """Trois colonnes."""
    _guard(app.columns, _doc(), 3)


def columns_4(*args):
    """Quatre colonnes."""
    _guard(app.columns, _doc(), 4)


def sign_table(*args):
    """Tableau de signe."""
    _guard(app.study_table, _doc(), "sign")


def variation_table(*args):
    """Tableau de variation."""
    _guard(app.study_table, _doc(), "variation")


def curve(*args):
    """Outil Courbe."""
    _guard(app.curve, _doc())


def report(*args):
    """Ouvre la fenêtre « Signaler une erreur »."""
    _guard(app.report, _doc())


def tutorial(*args):
    """Ouvre le tutoriel."""
    _guard(app.tutorial, _doc())


def about(*args):
    """Notice « À propos / licence »."""
    _guard(app.about, _doc())


# Fonctions exposées au Script Provider de LibreOffice.
g_exportedScripts = (trigger, convert_selection, autodetect_start, autodetect_autostart,
                     autodetect_stop, toggle_autodetect, toggle_physchem, toggle_units,
                     callout_theorem, callout_definition, callout_example, callout_property,
                     columns_1, columns_2, columns_3, columns_4, sign_table, variation_table,
                     curve,
                     settings, report, tutorial, about)
