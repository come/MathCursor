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
"""Position ÉCRAN du caret (UNO), pour placer la popup. Fil UI uniquement.

Sans accessibilité : la relation document -> pixel est affine ; on en trouve
l'origine en sondant des pixels (`createTextRangeByPixelPosition`). Repli
géométrique (zoom + centrage de page) si le sondage est impossible. Les
coordonnées sont des pixels PHYSIQUES (ce qu'attend la coquille).
"""
import os

import uno

from . import runtime


def _trace(message):
    if os.environ.get("MATHCURSOR_DEBUG"):
        runtime.log("caret: " + str(message))


def _acc_of(win):
    """Contexte d'accessibilité d'une fenêtre (getAccessibleContext direct, sinon
    queryInterface XAccessible). None si la fenêtre n'est pas accessible."""
    if win is None:
        return None
    try:
        return win.getAccessibleContext()
    except Exception:
        pass
    try:
        xa = win.queryInterface(uno.getTypeByName("com.sun.star.accessibility.XAccessible"))
        if xa is not None:
            return xa.getAccessibleContext()
    except Exception:
        pass
    return None


def _caret_pos_geometric(doc):
    """(x, y) du caret RELATIVES à la fenêtre conteneur, APPROX (géométrie :
    zoom + centrage page). Repli quand l'accessibilité est désactivée."""
    ctrl = doc.getCurrentController()
    comp = ctrl.getFrame().getComponentWindow()
    off = comp.getPosSize()
    vc = ctrl.getViewCursor()
    pos = vc.getPosition()
    zoom = 100
    try:
        zoom = ctrl.getViewSettings().ZoomValue
    except Exception:
        pass
    # DPI RÉEL (device) pour rester cohérent avec _caret_pos_exact et avec le
    # positionnement PHYSIQUE de la coquille : sur écran HiDPI (ex. 125%) un 96 dpi
    # codé en dur décalerait la popup. convertPointToPixel mesure le vrai DPI.
    dpi = 96.0
    try:
        from com.sun.star.awt import Point as _P
        MM100 = uno.getConstantByName("com.sun.star.util.MeasureUnit.MM_100TH")
        p0 = _P(); p0.X = 0; p0.Y = 0
        p1 = _P(); p1.X = 2540; p1.Y = 0  # 2540/100 mm = 1 pouce
        r0 = comp.convertPointToPixel(p0, MM100)
        r1 = comp.convertPointToPixel(p1, MM100)
        d = abs(r1.X - r0.X)
        if d > 0:
            dpi = float(d)
    except Exception:
        pass
    f = (dpi / 2540.0) * (zoom / 100.0)
    page_w = 21000
    try:
        styles = doc.getStyleFamilies().getByName("PageStyles")
        sname = getattr(vc, "PageStyleName", None) or "Standard"
        page_w = styles.getByName(sname).Width
    except Exception:
        pass
    page_left = max(0, int((off.Width - page_w * f) / 2.0))
    try:
        line_h = int(float(vc.CharHeight) * 35.28)
    except Exception:
        line_h = 500
    x = off.X + page_left + int(pos.X * f)
    y = off.Y + int((pos.Y + line_h) * f)
    return x, y


def _caret_pos_exact(doc, target=None):
    """(x, y) RELATIVES à la fenêtre conteneur, EXACT, sans accessibilité. Par
    défaut = position du caret ; si `target` (un XTextRange) est fourni, position
    de SON début (ex. le 1ᵉʳ caractère de la formule détectée, à gauche du caret).

    Principe : la relation doc->pixel est affine, pixel = origine + scale(doc).
    `convertPointToPixel` donne le scale exact (DPI réel). On trouve l'`origine`
    en sondant un pixel connu via `createTextRangeByPixelPosition` (pixel->texte)
    puis en lisant la position doc de ce point (on déplace le view-cursor le temps
    de la lecture, puis on le restaure — invisible car synchrone). Renvoie None
    si rien de sondable."""
    from com.sun.star.awt import Point
    ctrl = doc.getCurrentController()
    comp = ctrl.getFrame().getComponentWindow()
    off = comp.getPosSize()
    vc = ctrl.getViewCursor()
    MM100 = uno.getConstantByName("com.sun.star.util.MeasureUnit.MM_100TH")

    def cpp(xmm, ymm):
        p = Point()
        p.X, p.Y = int(xmm), int(ymm)
        r = comp.convertPointToPixel(p, MM100)
        return r.X, r.Y

    caret = vc.getStart()   # XTextRange du caret (collapsed)
    text = vc.getText()
    try:
        line_mm = float(vc.CharHeight) * 35.28 * 1.25
    except Exception:
        line_mm = 600.0
    ew, eh = off.Width, off.Height

    def cmp_pos(px, py, rng):
        """compareRegionStarts(pixel->début de range, rng) : 1 si AVANT rng, 0 si
        égal, -1 si APRÈS. None si non sondable. Ne déplace PAS le view-cursor."""
        pp = Point()
        pp.X, pp.Y = int(px), int(py)
        try:
            r = ctrl.createTextRangeByPixelPosition(pp)
            if r is None:
                return None
            return text.compareRegionStarts(r.getStart(), rng)
        except Exception:
            return None

    # Caret en fin de frappe : la région des pixels mappant au caret s'étend à
    # DROITE (même ligne) et EN DESSOUS. Son coin haut-gauche = le caret. On exige
    # que le coin bas-droit de la zone d'édition mappe au caret (sinon du texte
    # existe APRÈS le caret -> méthode inapplicable, repli géométrie). Robuste même
    # quand le doc est quasi vide (≠ la calibration par sondes, foireuse au 1er popup).
    if cmp_pos(ew - 4, eh - 4, caret) != 0:
        _trace("exact: coin bas-droit ne mappe pas au caret -> repli geometrie")
        return None
    # caret_y : plus petit Y (X très à droite) mappant encore au caret = haut de ligne.
    lo, hi = 0, eh - 4
    for _ in range(20):
        if hi - lo <= 1:
            break
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if cmp_pos(ew - 4, mid, caret) == 0 else (mid, hi)
    caret_y = hi
    # X (bord gauche) d'un range sur la ligne du caret : plus petit X dont le pixel
    # mappe AU/APRÈS le range. Renvoie None si non sondable (NE PAS s'effondrer à 0).
    probe_y = min(eh - 2, caret_y + 3)

    def find_x(rng):
        lo, hi = 0, ew - 4
        ok = False
        for _ in range(20):
            if hi - lo <= 1:
                break
            mid = (lo + hi) // 2
            c = cmp_pos(mid, probe_y, rng)
            if c is None:
                return None  # sondage impossible -> abandon (pas de collapse à gauche)
            ok = True
            # c == 1 : pixel AVANT le range -> aller à DROITE ; sinon à gauche.
            lo, hi = (mid, hi) if c == 1 else (lo, mid)
        return hi if ok else None

    caret_x = find_x(caret)
    if caret_x is None:
        _trace("exact: caret_x introuvable -> repli geometrie")
        return None
    # cible = début de la formule détectée (à gauche du caret, même ligne) si fourni ;
    # si son sondage échoue, on RETOMBE sur le caret (jamais collé au bord gauche).
    x = caret_x
    if target is not None:
        tx = find_x(target)
        if tx is not None:
            x = tx
        else:
            _trace("exact: target_x KO -> repli sur caret_x")
    _trace("exact: x=%d caret_x=%d caret_y=%d target=%s"
                   % (x, caret_x, caret_y, target is not None))
    _, lh = cpp(0, line_mm)
    return off.X + x, off.Y + caret_y + 2 * lh  # ~une ligne sous la ligne


def _caret_screen_xy(doc, win, target=None):
    """(x, y) RELATIVES à `win`. Calibration exacte (createTextRangeByPixelPosition
    + convertPointToPixel) si possible, sinon géométrie (APPROX). `target` = début
    de zone à pointer (sinon le caret). Trace dans _posdbg."""
    try:
        xy = _caret_pos_exact(doc, target)
        if xy is not None:
            _trace("methode=exacte (calibration pixel) -> %r" % (xy,))
            return xy
        _trace("calibration impossible -> repli geometrie")
    except Exception as e:
        _trace("calibration KO %r -> repli geometrie" % e)
    xy = _caret_pos_geometric(doc)
    _trace("methode=geometrie (approx) -> %r" % (xy,))
    return xy


def _win_screen_origin(win):
    """(X, Y) ÉCRAN absolus du coin haut-gauche de `win`. Accessibilité si dispo
    (getLocationOnScreen), sinon getPosSize (top-level = coords écran)."""
    a = _acc_of(win)
    if a is not None:
        try:
            p = a.getLocationOnScreen()
            return p.X, p.Y
        except Exception:
            pass
    try:
        ps = win.getPosSize()
        return ps.X, ps.Y
    except Exception:
        return 0, 0


def screen_position(doc, win, target=None):
    """(x, y) ÉCRAN absolus = origine écran de `win` + position RELATIVE
    (_caret_screen_xy). `target` = XTextRange dont on veut le début (ex. 1ᵉʳ
    caractère de la formule) ; sinon le caret. C'est ce qu'attend la coquille
    externe (fenêtre OS positionnée en coords écran)."""
    rx, ry = _caret_screen_xy(doc, win, target)
    ox, oy = _win_screen_origin(win)
    return rx + ox, ry + oy


def line_height_px(doc):
    """Hauteur d'une ligne en pixels écran (DPI réel) au caret, pour décaler la
    popup d'UNE ligne sous la frappe (sinon elle se place au-dessus de la ligne)."""
    try:
        from com.sun.star.awt import Point
        ctrl = doc.getCurrentController()
        comp = ctrl.getFrame().getComponentWindow()
        vc = ctrl.getViewCursor()
        MM100 = uno.getConstantByName("com.sun.star.util.MeasureUnit.MM_100TH")
        try:
            line_mm = float(vc.CharHeight) * 35.28 * 1.3  # pt -> 1/100mm + interligne
        except Exception:
            line_mm = 600.0
        p1 = Point(); p1.X = 0; p1.Y = int(line_mm)
        p0 = Point(); p0.X = 0; p0.Y = 0
        return abs(comp.convertPointToPixel(p1, MM100).Y - comp.convertPointToPixel(p0, MM100).Y)
    except Exception:
        return 24
