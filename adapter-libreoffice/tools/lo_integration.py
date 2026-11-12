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
"""Test d'intégration de l'extension dans Writer (manuel, hors gate).

Installe le `.oxt` dans un profil vierge, simule la frappe et observe ce que
l'extension envoie à la popup (remplacée par un enregistreur) et ce qu'elle
écrit dans le document.

  "C:\\Program Files\\LibreOffice\\program\\python.exe" lo_integration.py [MathCursor.oxt] [-k motif]

Code de sortie 0 si tous les scénarios passent.
"""
import sys
import traceback

import lo_harness as H


def latex_of(show):
    return [c["latex"] for c in show["candidates"]] if show else []


# ── scénarios : chacun reçoit le banc `lo`, lève AssertionError en cas d'échec ─
def frappe_puis_validation(lo):
    """Auto-détection à la frappe ; ↓ puis Entrée valide le premier candidat."""
    doc = lo.new_doc()
    lo.type(doc, "On pose f(x) = x2 + 3x - 1")
    show = lo.wait_popup()
    assert show, "pas de popup à la frappe"
    assert show["selectedIndex"] == -1, "à la frappe, rien ne doit être surligné"
    assert any("x^{2}" in l for l in latex_of(show)), latex_of(show)
    lo.accept(doc)
    assert len(lo.formulas(doc)) == 1, lo.formulas(doc)
    assert lo.text(doc).startswith("On pose"), lo.text(doc)
    doc.close(True)


def apres_une_formule(lo):
    """Une formule déjà insérée dans le paragraphe ne bloque plus la détection."""
    doc = lo.new_doc()
    lo.type(doc, "Soit f(x) = x2 + 1")
    assert lo.wait_popup(), "pas de popup (1re formule)"
    lo.accept(doc)
    assert len(lo.formulas(doc)) == 1
    lo.popup()
    lo.type(doc, " et g(x) = 2x + 3")
    show = lo.wait_popup()
    assert show, "pas de popup après une formule dans le même paragraphe"
    lo.accept(doc)
    assert len(lo.formulas(doc)) == 2, lo.formulas(doc)
    assert "et" in lo.text(doc), lo.text(doc)
    doc.close(True)


def entree_sans_navigation(lo):
    """Entrée sans avoir navigué : la popup se ferme, rien n'est converti."""
    doc = lo.new_doc()
    lo.type(doc, "y = 3x + 2")
    assert lo.wait_popup(), "pas de popup"
    lo.key(doc, H.K_RETURN)
    assert any(e["cmd"] == "close" for e in lo.quiet(0.5)), "la popup devait se fermer"
    assert lo.formulas(doc) == []
    doc.close(True)


def fleche_puis_entree(lo):
    """↓ puis Entrée valide la ligne surlignée."""
    doc = lo.new_doc()
    lo.type(doc, "y = 3x + 2")
    assert lo.wait_popup(), "pas de popup"
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)
    assert len(lo.formulas(doc)) == 1, lo.formulas(doc)
    doc.close(True)


def echap_met_en_pause(lo):
    """Échap ferme et met en pause ; Ctrl+Espace reprend et propose."""
    doc = lo.new_doc()
    lo.type(doc, "y = 3x")
    assert lo.wait_popup(), "pas de popup"
    lo.key(doc, H.K_ESCAPE)
    lo.popup()
    lo.type(doc, " + 2")
    assert not any(e["cmd"] == "show" for e in lo.quiet(2.0)), "en pause : pas de popup"
    lo.key(doc, H.K_SPACE, H.MOD_CTRL)
    show = lo.wait_popup(timeout=5)
    if show is None:  # sans fenêtre, le raccourci peut ne pas être distribué
        lo.invoke(doc, "trigger")
        show = lo.wait_popup(timeout=5)
    assert show, "Ctrl+Espace devait proposer"
    assert show["selectedIndex"] == 0, "Ctrl+Espace : premier candidat surligné"
    lo.key(doc, H.K_RETURN)
    assert len(lo.formulas(doc)) == 1, lo.formulas(doc)
    lo.popup()
    lo.type(doc, " puis z = 4x + 1")
    assert lo.wait_popup(), "la pause devait être levée par Ctrl+Espace"
    doc.close(True)


def ctrl_espace_sans_selection(lo):
    """Ctrl+Espace : plus longue zone lisible au caret, puis extension."""
    doc = lo.new_doc()
    lo.type(doc, "On sait que P(A) = 0,4")
    lo.wait_popup(timeout=4)
    lo.key(doc, H.K_ESCAPE)  # on ne veut ici que le déclencheur manuel
    lo.popup()
    lo.invoke(doc, "trigger")
    show = lo.wait_popup(timeout=5)
    assert show, "pas de popup sur Ctrl+Espace"
    assert any("P(A)=0{,}4" in l for l in latex_of(show)), latex_of(show)
    lo.key(doc, H.K_RETURN)
    assert lo.formulas(doc) == ["P ( A ) = 0,4"], lo.formulas(doc)
    assert lo.text(doc).strip() == "On sait que", repr(lo.text(doc))
    doc.close(True)


def selection(lo):
    """Sélection non vide : convertie directement si une seule lecture."""
    doc = lo.new_doc()
    text = doc.getText()
    text.setString("1/2")
    cur = text.createTextCursor()
    cur.gotoStart(False)
    cur.gotoEnd(True)
    doc.getCurrentController().select(cur)
    lo.invoke(doc, "trigger")
    assert lo.formulas(doc) == ["{{1} over {2}}"], lo.formulas(doc)
    doc.close(True)


def exposant_de_writer(lo):
    """Mise en forme Exposant de Writer lue comme un exposant."""
    doc = lo.new_doc()
    vc = doc.getCurrentController().getViewCursor()
    t = vc.getText()
    t.insertString(vc, "x", False)
    vc.setPropertyValue("CharEscapement", 33)
    vc.setPropertyValue("CharEscapementHeight", 58)
    t.insertString(vc, "2", False)
    vc.setPropertyValue("CharEscapement", 0)
    vc.setPropertyValue("CharEscapementHeight", 100)
    t.insertString(vc, "+1", False)
    lo.invoke(doc, "trigger")
    show = lo.wait_popup(timeout=5)
    assert show and latex_of(show)[0] == "x^{2}+1", latex_of(show)
    doc.close(True)


def chaine(lo):
    """Une ligne « = … » sous une équation validée étend le bloc aligné ; la
    popup montre la fusion ; la ligne suivante s'ouvre avec le marqueur."""
    doc = lo.new_doc()
    lo.type(doc, "(x+1)2 = x2 + 2x + 1")
    assert lo.wait_popup(), "pas de popup (1re ligne)"
    lo.accept(doc)
    assert len(lo.formulas(doc)) == 1
    lo.popup()
    lo.new_paragraph(doc)
    lo.type(doc, "= x2 + 2x + 1 + 0")
    show = lo.wait_popup()
    assert show, "pas de popup (ligne de chaîne)"
    first = latex_of(show)[0]
    assert "\\color" in first and "(x+1)^{2}" in first, "aperçu de fusion attendu : " + first
    lo.accept(doc)
    f = lo.formulas(doc)
    assert len(f) == 1 and "matrix{" in f[0] and f[0].count(" ## ") == 1, f
    # flux : nouvelle ligne ouverte avec « = » déjà posé
    assert lo.text(doc).splitlines()[-1] == "= ", repr(lo.text(doc))
    lo.popup()
    lo.type(doc, "x2 + 2x + 1")
    show = lo.wait_popup()
    assert show, "pas de popup (3e ligne)"
    assert "\\cdots" in latex_of(show)[0], "« ⋯ » attendu au-delà d'une ligne : " + latex_of(show)[0]
    lo.accept(doc)
    f = lo.formulas(doc)
    assert len(f) == 1 and f[0].count(" ## ") == 2, f
    # Entrée sur la ligne restée au marqueur seul : elle est effacée
    assert lo.text(doc).splitlines()[-1] == "= ", repr(lo.text(doc))
    lo.key(doc, H.K_RETURN)
    assert lo.text(doc).rstrip("\n").count("=") == 0, repr(lo.text(doc))
    doc.close(True)


def tab_optionnel(lo):
    """Tab ne valide que si le réglage `tab_validate` est activé."""
    doc = lo.new_doc()
    lo.type(doc, "y = 3x + 2")
    assert lo.wait_popup(), "pas de popup"
    lo.key(doc, H.K_TAB)
    assert lo.formulas(doc) == [], "par défaut, Tab ne valide pas"
    doc.close(True)
    lo.settings(tab_validate=True)
    try:
        doc = lo.new_doc()
        lo.popup()
        lo.type(doc, "y = 3x + 2")
        assert lo.wait_popup(), "pas de popup"
        lo.key(doc, H.K_TAB)
        assert len(lo.formulas(doc)) == 1, "avec le réglage, Tab valide le premier candidat"
        doc.close(True)
    finally:
        lo.settings()


def pied_de_popup(lo):
    """Le pied porte la source lue, le rappel de pause et la langue."""
    doc = lo.new_doc()
    lo.type(doc, "On pose f(x) = x2 + 1")
    show = lo.wait_popup()
    assert show, "pas de popup"
    foot = show.get("footer") or {}
    assert foot.get("source") and "x2 + 1" in foot["source"], foot
    assert foot.get("hint") is True, foot
    assert foot.get("lang") in ("fr", "en"), foot
    doc.close(True)


def detection_coupee(lo):
    """Réglage `auto_detect` à faux : plus de popup à la frappe, Ctrl+Espace reste."""
    lo.settings(auto_detect=False)
    try:
        doc = lo.new_doc()
        lo.popup()
        lo.type(doc, "y = 3x + 2")
        assert not any(e["cmd"] == "show" for e in lo.quiet(2.0)), "pas de popup attendue"
        lo.invoke(doc, "trigger")
        show = lo.wait_popup(timeout=5)
        assert show, "Ctrl+Espace devait proposer"
        assert (show.get("footer") or {}).get("hint") is False, show.get("footer")
        doc.close(True)
    finally:
        lo.settings()


def deux_documents(lo):
    """Chaque document ouvert a sa détection."""
    a = lo.new_doc()
    b = lo.new_doc()
    lo.type(b, "a2 + b2 = c2")
    assert lo.wait_popup(), "pas de popup dans le 2e document"
    lo.accept(b)
    assert len(lo.formulas(b)) == 1
    lo.popup()
    lo.type(a, "u2 + v2 = w2")
    assert lo.wait_popup(), "pas de popup dans le 1er document"
    lo.accept(a)
    assert len(lo.formulas(a)) == 1 and len(lo.formulas(b)) == 1
    a.close(True)
    b.close(True)


def first_object(doc):
    return doc.getEmbeddedObjects().getByIndex(0)


def source_dans_la_formule(lo):
    """La saisie est rangée dans l'objet (titre + description)."""
    doc = lo.new_doc()
    lo.type(doc, "On pose f(x) = x2 + 1")
    assert lo.wait_popup(), "pas de popup"
    lo.accept(doc)
    obj = first_object(doc)
    assert obj.Title.startswith("mc:eq:"), obj.Title
    assert "x2 + 1" in obj.Description, obj.Description
    doc.close(True)


def fusion_meme_ligne(lo):
    """« f(x) » converti puis « = 2 » tapé derrière : une seule formule."""
    doc = lo.new_doc()
    text = doc.getText()
    text.setString("f(x)")
    cur = text.createTextCursor()
    cur.gotoStart(False)
    cur.gotoEnd(True)
    doc.getCurrentController().select(cur)
    lo.invoke(doc, "trigger")
    assert len(lo.formulas(doc)) == 1, lo.formulas(doc)
    vc = doc.getCurrentController().getViewCursor()
    vc.gotoEnd(False)
    lo.popup()
    lo.type(doc, " = 2")
    show = lo.wait_popup()
    assert show and latex_of(show)[0] == "f(x)=2", latex_of(show)
    lo.accept(doc)
    assert lo.formulas(doc) == ["f ( x ) = 2"], lo.formulas(doc)
    assert first_object(doc).Description == "f(x) = 2", first_object(doc).Description
    assert lo.text(doc).strip() == "", repr(lo.text(doc))
    doc.close(True)


def chaine_apres_reouverture(lo):
    """Une chaîne se poursuit après enregistrement et réouverture (.odt)."""
    import os
    import uno
    doc = lo.new_doc()
    lo.type(doc, "(x+1)2 = x2 + 2x + 1")
    assert lo.wait_popup(), "pas de popup"
    lo.accept(doc)
    url = uno.systemPathToFileUrl(os.path.join(lo.work, "chaine.odt"))
    doc.storeAsURL(url, (H.prop("FilterName", "writer8"),))
    doc.close(True)
    doc = lo.desktop.loadComponentFromURL(url, "_blank", 0, ())
    lo.focus(doc)
    assert first_object(doc).Title.startswith("mc:eq:"), "source perdue à l'enregistrement"
    vc = doc.getCurrentController().getViewCursor()
    vc.gotoEnd(False)
    lo.new_paragraph(doc)
    lo.popup()
    lo.type(doc, "= x2 + 2x + 1 + 0")
    show = lo.wait_popup()
    assert show, "pas de popup (ligne de chaîne après réouverture)"
    assert "\\color" in latex_of(show)[0], "aperçu de fusion attendu : " + latex_of(show)[0]
    lo.accept(doc)
    f = lo.formulas(doc)
    assert len(f) == 1 and f[0].count(" ## ") == 1, f
    assert first_object(doc).Title.startswith("mc:chain:"), first_object(doc).Title
    doc.close(True)


def menu_de_formule(lo):
    """Formule sélectionnée : encadrer, puis revenir à la saisie."""
    doc = lo.new_doc()
    lo.type(doc, "On pose f(x) = x2 + 1")
    assert lo.wait_popup(), "pas de popup"
    lo.accept(doc)
    lo.popup()
    obj = first_object(doc)
    doc.getCurrentController().select(obj)
    show = lo.wait_popup(timeout=5)
    assert show, "pas de menu sur la formule sélectionnée"
    texts = [c.get("text") for c in show["candidates"]]
    assert len(texts) == 2 and all(texts), show["candidates"]
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)  # 1re ligne : encadrer
    assert obj.TopBorder.LineWidth > 0, "la formule devait être encadrée"
    # resélection : le menu propose maintenant de retirer le cadre
    cur = doc.getText().createTextCursor()
    doc.getCurrentController().select(cur)
    lo.popup()
    doc.getCurrentController().select(obj)
    show = lo.wait_popup(timeout=5)
    assert show and show["candidates"][0]["text"] != texts[0], show
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)  # 2e ligne : revenir à la saisie
    assert lo.formulas(doc) == [], lo.formulas(doc)
    assert lo.text(doc) == "On pose f(x) = x2 + 1", repr(lo.text(doc))
    doc.close(True)


def modes_du_document(lo):
    """Physique-chimie et unités : bascules par document, enregistrées avec lui."""
    doc = lo.new_doc()
    lo.select_all(doc, "H2O")
    lo.invoke(doc, "trigger")
    plain = lo.formulas(doc)
    doc.close(True)
    doc = lo.new_doc()
    lo.invoke(doc, "toggle_physchem")
    props = doc.getDocumentProperties().getUserDefinedProperties()
    assert props.getPropertyValue("MathCursor.PhysChem") == "1"
    lo.select_all(doc, "H2O")
    lo.invoke(doc, "trigger")
    chem = lo.formulas(doc)
    assert chem and chem != plain and '"H"' in chem[0], (plain, chem)
    lo.invoke(doc, "toggle_physchem")
    assert not props.getPropertySetInfo().hasPropertyByName("MathCursor.PhysChem")
    lo.invoke(doc, "toggle_units")
    assert props.getPropertyValue("MathCursor.UnitsOff") == "1"
    doc.close(True)


def reglages_de_notation(lo):
    """Matrices entre crochets et police des formules suivent les réglages."""
    lo.settings(matrix_env="bmatrix", math_font="Latin Modern Math")
    try:
        doc = lo.new_doc()
        lo.select_all(doc, "(1 2 ; 3 4)")
        lo.invoke(doc, "trigger")
        show = lo.wait_popup(timeout=3)
        if show:  # plusieurs lectures : on prend la première
            lo.accept(doc)
        f = lo.formulas(doc)
        assert f and "left [" in f[0], f
        model = first_object(doc).Component
        assert model.FontNameVariables == "Latin Modern Math", model.FontNameVariables
        assert model.FontVariablesIsItalic, "les variables restent en italique"
        assert first_object(doc).Height > 600, "formule minuscule : %d" % first_object(doc).Height
        doc.close(True)
    finally:
        lo.settings()


def fenetre_parametres(lo):
    """Paramètres : la fenêtre reçoit les réglages courants ; Enregistrer les écrit."""
    doc = lo.new_doc()
    lo.dialog_reply({"values": {"culture": "us", "tab_validate": True, "auto_detect": True,
                                "send_usage_stats": False, "interval_sep": None,
                                "matrix_env": None, "math_font": None}})
    try:
        lo.invoke(doc, "settings")
        opened = [d for d in lo.dialogs() if d["name"] == "settings"]
        assert opened, "la fenêtre Paramètres devait s'ouvrir"
        data = opened[-1]["data"]
        assert data["values"]["culture"] == "fr" and data["fonts"], data
        saved = lo.read_settings()
        assert saved["culture"] == "us" and saved["tab_validate"] is True, saved
        assert saved["send_usage_stats"] is False, saved
    finally:
        lo.dialog_reply(None)
        lo.settings()
    doc.close(True)


def bascule_detection(lo):
    """Le menu coupe et rétablit la détection pendant la frappe (réglage partagé)."""
    doc = lo.new_doc()
    try:
        lo.invoke(doc, "toggle_autodetect")
        assert lo.read_settings()["auto_detect"] is False
        lo.popup()
        lo.type(doc, "y = 3x + 2")
        assert not any(e["cmd"] == "show" for e in lo.quiet(2.0)), "détection coupée : pas de popup"
        lo.invoke(doc, "toggle_autodetect")
        assert lo.read_settings()["auto_detect"] is True
        lo.type(doc, " + 1")
        assert lo.wait_popup(), "détection rétablie : popup attendue"
    finally:
        lo.settings()
    doc.close(True)


def compteur_d_usage(lo):
    """Chaque formule validée compte ; le compteur part à la fermeture du document,
    sans rien d'autre qu'un nombre et une version. Réglage coupé : rien."""
    before = len(lo.site.posts("/usage"))
    doc = lo.new_doc()
    lo.select_all(doc, "1/2")
    lo.invoke(doc, "trigger")
    assert len(lo.formulas(doc)) == 1
    doc.close(True)
    lo.new_doc().close(True)  # la fermeture suivante déclenche l'envoi si besoin
    sent = lo.site.wait_post("/usage")
    assert sent and len(lo.site.posts("/usage")) > before, "le compteur devait partir"
    assert sorted(sent.keys()) == ["count", "version"] and sent["count"] >= 1, sent
    assert sent["version"].startswith("lo-"), sent
    lo.settings(send_usage_stats=False)
    try:
        n = len(lo.site.posts("/usage"))
        doc = lo.new_doc()
        lo.select_all(doc, "1/3")
        lo.invoke(doc, "trigger")
        doc.close(True)
        lo.new_doc().close(True)
        import time
        time.sleep(1.5)
        assert len(lo.site.posts("/usage")) == n, "réglage coupé : rien ne doit partir"
    finally:
        lo.settings()


def signalement(lo):
    """Signaler une erreur : la fenêtre reçoit la source ; l'envoi suit le clic."""
    doc = lo.new_doc()
    lo.type(doc, "On pose f(x) = x2 + 1")
    assert lo.wait_popup(), "pas de popup"
    lo.dialog_reply({"comment": "lecture inattendue", "email": "", "include_context": True})
    try:
        lo.invoke(doc, "report")
        opened = [d for d in lo.dialogs() if d["name"] == "report"]
        assert opened, "la fenêtre de signalement devait s'ouvrir"
        assert "x2 + 1" in opened[-1]["data"]["source"], opened[-1]["data"]
        sent = lo.site.wait_post("/report")
        assert sent, "le signalement devait partir"
        assert sent["user_comment"] == "lecture inattendue", sent
        assert "x2 + 1" in sent["source_text"] and "x^{2}" in sent["proposed_latex"], sent
        assert "On pose" in sent["paragraph_context"], sent
        assert sent["metadata"]["host"] == "libreoffice", sent["metadata"]
        assert sent["log_tail"] == "", "le journal ne part que si la case est cochée"
    finally:
        lo.dialog_reply(None)
    doc.close(True)


def mise_a_jour_et_tutoriel(lo):
    """La version annoncée par le site est vue ; le tutoriel s'ouvre en copie."""
    import time
    doc = lo.new_doc()
    end = time.time() + 8
    while time.time() < end and "99.0.0 disponible" not in lo.log():
        time.sleep(0.2)
    assert any(m == "GET" and p.endswith("/version") for m, p, _d in lo.site.requests), \
        "la vérification de mise à jour devait interroger /version"
    assert "99.0.0 disponible" in lo.log(), "mise à jour non signalée dans le journal"
    before = lo.desktop.getComponents().createEnumeration()
    n = 0
    while before.hasMoreElements():
        before.nextElement()
        n += 1
    lo.invoke(doc, "tutorial")
    after = lo.desktop.getComponents().createEnumeration()
    opened = []
    while after.hasMoreElements():
        opened.append(after.nextElement())
    assert len(opened) == n + 1, "le tutoriel devait s'ouvrir"
    tuto = [d for d in opened if d is not doc and hasattr(d, "getText")
            and "MathCursor" in d.getText().getString()[:60]]
    assert tuto, "document tutoriel introuvable"
    assert not tuto[0].hasLocation(), "le tutoriel doit s'ouvrir en copie sans nom"
    tuto[0].close(True)
    doc.close(True)


def encadres(lo):
    """Encadré autour d'un paragraphe : titre coloré, barre à gauche, sortie dessous."""
    doc = lo.new_doc()
    lo.type(doc, "Toute fonction dérivable est continue.")
    lo.quiet(0.5)
    lo.key(doc, H.K_ESCAPE)
    lo.invoke(doc, "callout_theorem")
    paras = lo.text(doc).splitlines()
    assert paras[0] in ("THÉORÈME", "THEOREM"), paras
    assert paras[1] == "Toute fonction dérivable est continue.", paras
    en = doc.getText().createEnumeration()
    title, body = en.nextElement(), en.nextElement()
    assert title.LeftBorder.LineWidth > 0 and body.LeftBorder.LineWidth > 0, "barre à gauche attendue"
    probe = doc.getText().createTextCursorByRange(body.getStart())
    fill = probe.getPropertyValue("ParaBackColor")
    assert fill in (0xFDF7F9, -1), hex(fill)  # la relecture rend -1 selon les versions ; le rendu fait foi
    tail = en.nextElement()
    assert tail.LeftBorder.LineWidth == 0, "le paragraphe de sortie ne doit pas être encadré"
    # encadré vide : le caret reste dedans
    vc = doc.getCurrentController().getViewCursor()
    vc.gotoEnd(False)
    lo.invoke(doc, "callout_definition")
    vc.getText().insertString(vc, "corps", False)
    cur = doc.getText().createTextCursorByRange(vc.getStart())
    assert cur.LeftBorder.LineWidth > 0, "le caret devait rester dans l'encadré"
    lo.close(doc)


def colonnes(lo):
    """Colonnes : tableau d'une ligne sans cadre, caret dans la première."""
    doc = lo.new_doc()
    lo.invoke(doc, "columns_3")
    tables = doc.getTextTables()
    assert tables.getCount() == 1
    table = tables.getByIndex(0)
    assert table.getColumns().getCount() == 3 and table.getRows().getCount() == 1
    b = table.TableBorder2
    assert b.TopLine.LineWidth == 0 and b.LeftLine.LineWidth == 0, "pas de cadre extérieur"
    assert b.VerticalLine.LineWidth > 0, "filet entre les colonnes"
    vc = doc.getCurrentController().getViewCursor()
    vc.getText().insertString(vc, "gauche", False)
    assert table.getCellByName("A1").getString() == "gauche"
    lo.close(doc)


def _goto_cell(doc, table, row, col):
    doc.getCurrentController().getViewCursor().gotoRange(
        table.getCellByPosition(col, row).getStart(), False)


def _texts(show):
    return [c.get("text") for c in show["candidates"]] if show else []


def tableau_de_signe(lo):
    """Tableau de signe : gabarit, étiquette en formule, valeur de x sélectionnée."""
    doc = lo.new_doc()
    lo.invoke(doc, "sign_table")
    table = doc.getTextTables().getByIndex(0)
    assert table.getRows().getCount() == 2 and table.getColumns().getCount() == 6
    cell = table.getCellByPosition
    assert cell(0, 0).getString() == "x" and cell(3, 0).getString() == "0", "ligne x"
    assert [cell(c, 1).getString() for c in range(1, 6)] == ["", "+", "0", "−", ""]
    assert first_object(doc).Description == "f(x)", "l'étiquette f(x) est une formule"
    vc = doc.getCurrentController().getViewCursor()
    assert vc.Cell is not None and vc.Cell.CellName == "D1", "le caret arrive sur la valeur de x du milieu"
    lo.close(doc)


def tableau_de_variation(lo):
    """Tableau de variation : popups de case (flèches, valeur interdite, lignes,
    valeurs de x)."""
    doc = lo.new_doc()
    lo.invoke(doc, "variation_table")
    table = doc.getTextTables().getByIndex(0)
    cell = table.getCellByPosition
    assert table.getRows().getCount() == 3
    assert cell(2, 2).getString() == "↗" and cell(4, 2).getString() == "↘"
    # case de flèche : palette ↗ ↘ →
    lo.popup()
    _goto_cell(doc, table, 2, 2)
    show = lo.wait_popup(timeout=5)
    assert _texts(show) == ["↗", "↘", "→"], _texts(show)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)
    assert cell(2, 2).getString() == "→", cell(2, 2).getString()
    # frontière d'une ligne de signe : 0 / valeur interdite (toute la colonne)
    lo.popup()
    _goto_cell(doc, table, 1, 3)
    show = lo.wait_popup(timeout=5)
    assert len(_texts(show)) == 2 and _texts(show)[0] == "0", _texts(show)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)
    assert cell(3, 1).getString() == "‖" and cell(3, 2).getString() == "‖", "valeur interdite"
    # étiquette (formule cliquée) : ajouter une ligne de signe
    lo.popup()
    label = None
    objs = doc.getEmbeddedObjects()
    for i in range(objs.getCount()):
        if objs.getByIndex(i).Description == "f(x)":
            label = objs.getByIndex(i)
    doc.getCurrentController().select(label)
    show = lo.wait_popup(timeout=5)
    assert len(_texts(show)) == 3, _texts(show)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)
    assert table.getRows().getCount() == 4, "une ligne de signe devait s'ajouter"
    assert cell(3, 3).getString() == "‖", "la nouvelle ligne suit la valeur interdite"
    # valeur de x : Ctrl+Espace propose d'ajouter une valeur
    lo.popup()
    _goto_cell(doc, table, 0, 3)
    lo.quiet(0.4)
    lo.popup()
    lo.invoke(doc, "trigger")
    show = lo.wait_popup(timeout=5)
    assert len(_texts(show)) == 3, _texts(show)
    lo.key(doc, H.K_DOWN)
    lo.key(doc, H.K_RETURN)
    assert table.getColumns().getCount() == 8, table.getColumns().getCount()
    lo.close(doc)


def courbe(lo):
    """Outil Courbe : image vectorielle insérée, réglages gardés, modifiable."""
    doc = lo.new_doc()
    lo.dialog_reply({"spec": {"functions": ["x^2 - 1", "", "x + y", "1/x"], "ymin": "-4", "ymax": "6",
                              "xscale": "linear", "yscale": "linear", "grid": True}})
    try:
        lo.invoke(doc, "curve")
        opened = [d for d in lo.dialogs() if d["name"] == "curve"]
        assert opened and opened[-1]["page"] == "curve.html", opened
        graphics = doc.getGraphicObjects()
        end = __import__("time").time() + 8
        while __import__("time").time() < end and graphics.getCount() == 0:
            __import__("time").sleep(0.1)
        assert graphics.getCount() == 1, "l'image de la courbe devait être insérée"
        img = graphics.getByIndex(0)
        assert img.Title.startswith("MathCursor.Curve:"), img.Title
        assert "x^2 - 1" in img.Description and "1/x" in img.Description, img.Description
        assert "x + y" not in img.Description, "une saisie non traçable n'est pas décrite"
        props = doc.getDocumentProperties().getUserDefinedProperties()
        import json
        spec = json.loads(props.getPropertyValue("MathCursor.Curve." + img.Title.split(":")[1]))
        assert spec["functions"] == ["x^2 - 1", "x + y", "1/x"] and spec["ymax"] == "6", spec
        # modification : image sélectionnée, le panneau rouvre avec ses réglages
        lo.dialog_reply({"spec": {"functions": ["sin x"], "xscale": "pi", "yscale": "linear", "grid": False}})
        doc.getCurrentController().select(img)
        lo.invoke(doc, "curve")
        reopened = [d for d in lo.dialogs() if d["name"] == "curve"][-1]["data"]
        assert reopened["spec"]["functions"] == ["x^2 - 1", "x + y", "1/x"], reopened["spec"]
        assert reopened["figure"]["svg"].startswith("<svg"), "aperçu initial attendu"
        end = __import__("time").time() + 8
        while __import__("time").time() < end and "sin x" not in graphics.getByIndex(0).Description:
            __import__("time").sleep(0.1)
        assert graphics.getCount() == 1, "la modification remplace l'image"
        assert graphics.getByIndex(0).Description.endswith("sin x"), graphics.getByIndex(0).Description
    finally:
        lo.dialog_reply(None)
    lo.close(doc)


def tiret_de_la_correction_automatique(lo):
    """« - » changé en « – » par Writer : la ligne de chaîne est lue quand même."""
    doc = lo.new_doc()
    lo.type(doc, "ax + 2 = 3x2 + x + 4")
    assert lo.wait_popup(), "pas de popup (1re ligne)"
    lo.accept(doc)
    assert len(lo.formulas(doc)) == 1
    lo.popup()
    lo.new_paragraph(doc)
    lo.type(doc, "<=> ax+2 – 4= 2")
    show = lo.wait_popup()
    assert show, "pas de popup sur la ligne au tiret demi-cadratin"
    lo.accept(doc)
    f = lo.formulas(doc)
    assert len(f) == 1 and "dlrarrow" in f[0] and "a x + 2 - 4" in f[0], f
    doc.close(True)


def raccourci_lie(lo):
    """Ctrl+Espace est lié à la macro `trigger` dans Writer."""
    sup = lo.smgr.createInstanceWithContext(
        "com.sun.star.ui.ModuleUIConfigurationManagerSupplier", lo.ctx)
    sc = sup.getUIConfigurationManager("com.sun.star.text.TextDocument").getShortCutManager()
    ke = H.KeyEvent()
    ke.KeyCode = H.K_SPACE
    ke.Modifiers = H.MOD_CTRL
    cmd = sc.getCommandByKeyEvent(ke)
    assert "mathcursor.py$trigger" in cmd, cmd


SCENARIOS = [raccourci_lie, selection, frappe_puis_validation, apres_une_formule, entree_sans_navigation,
             fleche_puis_entree, echap_met_en_pause, ctrl_espace_sans_selection,
             exposant_de_writer, chaine, tab_optionnel, pied_de_popup, detection_coupee,
             source_dans_la_formule, fusion_meme_ligne, chaine_apres_reouverture, menu_de_formule,
             modes_du_document, reglages_de_notation, fenetre_parametres, bascule_detection,
             compteur_d_usage, signalement, mise_a_jour_et_tutoriel, encadres, colonnes,
             tableau_de_signe, tableau_de_variation, courbe, tiret_de_la_correction_automatique,
             deux_documents]


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = sys.argv[1:]
    pattern = None
    if "-k" in args:
        i = args.index("-k")
        pattern = args[i + 1]
        del args[i:i + 2]
    args = [a for a in args if not a.startswith("-")]
    oxt = args[0] if args else None
    failures = 0
    with H.Office(oxt) as lo:
        lo.settings()
        for fn in SCENARIOS:
            if pattern and pattern not in fn.__name__:
                continue
            lo.popup()
            try:
                fn(lo)
                print("OK   %s" % fn.__name__)
            except AssertionError as e:
                failures += 1
                print("KO   %s : %s" % (fn.__name__, e))
            except Exception:
                failures += 1
                print("KO   %s :\n%s" % (fn.__name__, traceback.format_exc()))
        if failures or "-v" in sys.argv:
            print("\n--- journal de l'extension ---\n" + lo.log()[-4000:])
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
