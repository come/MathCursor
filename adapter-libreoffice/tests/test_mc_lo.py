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
"""Tests des modules purs de l'extension LibreOffice (sans LibreOffice).

  python adapter-libreoffice/tests/test_mc_lo.py

Les tests de `detect` pilotent le vrai moteur (`rust/target/release/analyze`) ;
ils sont sautés si le binaire n'est pas construit. Ceux qui demandent le NER
sont sautés sans `mc-ner` ou sans `models/latest`.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.dirname(HERE)
REPO = os.path.dirname(EXT)
sys.path.insert(0, EXT)

from mc_lo import detect, preview, services, settings, source, strings  # noqa: E402
from mc_lo import paragraph as P  # noqa: E402
from mc_lo import relations as R  # noqa: E402
from mc_lo import study as T  # noqa: E402
from rust_clients import EngineClient, NerClient  # noqa: E402

_EXE = ".exe" if sys.platform.startswith("win") else ""
_ANALYZE = os.path.join(REPO, "rust", "target", "release", "analyze" + _EXE)
_NER = os.path.join(REPO, "rust", "target", "release", "mc-ner" + _EXE)
_MODEL = os.path.join(REPO, "models", "latest")

X = "\U0001D465"  # 𝑥 : hors BMP, 1 point de code = 2 unités UTF-16


class ParagraphTests(unittest.TestCase):
    def test_build_places_objects_and_scripts(self):
        para = P.build([(P.TEXT, "ab ", 0), (P.OBJECT, 1), (P.TEXT, " cd x", 0),
                        (P.TEXT, "2", 33), (P.TEXT, " un", -33)])
        self.assertEqual(para.text, "ab " + P.OBJ + " cd x2 un")
        self.assertEqual(para.mask, "........." + "^" + "___")
        self.assertEqual(para.omath, [(3, 4)])
        self.assertTrue(para.has_scripts)

    def test_autocorrect_is_normalized_in_place(self):
        # Writer remplace « - » par « – » et l'apostrophe droite par « ’ »
        para = P.build([(P.TEXT, "ax+2 – 4= 2 et f’(x)", 0)])
        self.assertEqual(para.text, "ax+2 - 4= 2 et f'(x)")
        self.assertEqual(para.raw, "ax+2 – 4= 2 et f’(x)")
        self.assertEqual(len(para.text), len(para.raw))
        self.assertEqual(P.normalize("dérivée"), "dérivée")  # accents gardés

    def test_build_without_scripts(self):
        para = P.build([(P.TEXT, "x+1", 0)])
        self.assertFalse(para.has_scripts)
        self.assertEqual(para.omath, [])

    def test_utf16_conversions(self):
        t = "a" + X + "b"
        self.assertEqual([P.u16_index(t, i) for i in range(4)], [0, 1, 3, 4])
        self.assertEqual([P.cp_index(t, i) for i in (0, 1, 3, 4)], [0, 1, 2, 3])
        self.assertEqual(P.u16_mask(t, ".^_"), ".^^_")
        self.assertEqual(P.u16_mask("abc", ".^_"), ".^_")

    def test_exit_signal(self):
        self.assertTrue(P.exit_signal("x+1  ", 5))
        self.assertTrue(P.exit_signal("x+1\t", 4))
        self.assertFalse(P.exit_signal("x+1 ", 4))
        self.assertFalse(P.exit_signal("", 0))

    def test_ner_window_stops_at_objects(self):
        t = "soit " + P.OBJ + " et x2+1 puis " + P.OBJ + " fin"
        omath = [(5, 6), (20, 21)]
        window, cut = P.ner_window(t, omath, 14)
        self.assertEqual(window, " et x2+1 puis ")
        self.assertEqual(cut, 6)
        self.assertEqual(P.ner_window("x2+1", [], 4), ("x2+1", 0))


class RelationTests(unittest.TestCase):
    def test_relation_line(self):
        self.assertEqual(R.detect_relation_line("= 2x")[3], "2x")
        self.assertEqual(R.detect_relation_line("<=> x = 3")[0], "<=>")
        self.assertTrue(R.detect_relation_line("<=> x = 3")[2])
        self.assertEqual(R.detect_relation_line("approx 3,14")[1], "\\approx ")
        self.assertIsNone(R.detect_relation_line("approximation de pi"))
        self.assertIsNone(R.detect_relation_line("x = 3"))
        self.assertEqual(R.detect_relation_line("=")[3], "")

    def test_open_brace(self):
        self.assertEqual(R.find_open_brace("f(x) = { 2x ; 3"), 7)
        self.assertEqual(R.find_open_brace("{1 ; 3}"), -1)
        self.assertEqual(R.find_open_brace("x + 1"), -1)


class PreviewTests(unittest.TestCase):
    BLOCK = "\\begin{aligned}\n(x+1)^{2} &=x^{2}+2x+1 \\\\\n &=x^{2}+2x+1+0\n\\end{aligned}"

    def test_previous_line_is_grayed(self):
        out = preview.chain_preview(self.BLOCK, False)
        rows = out.split(" \\\\\n")
        self.assertEqual(len(rows), 2)
        self.assertIn("{\\color{#999999} {}(x+1)^{2} }", rows[0])
        self.assertIn("&{\\color{#999999} {}=x^{2}+2x+1}", rows[0])
        self.assertTrue(rows[1].startswith(" &=x^{2}+2x+1+0"))
        self.assertNotIn("\\color", rows[1])

    def test_dots_when_more_lines_above(self):
        out = preview.chain_preview(self.BLOCK, True)
        self.assertEqual(len(out.split(" \\\\\n")), 3)
        self.assertIn("\\cdots", out.split(" \\\\\n")[0])

    def test_unexpected_shape_is_refused(self):
        self.assertIsNone(preview.chain_preview("x+1", False))
        self.assertIsNone(preview.chain_preview("\\begin{aligned}\na &=b\n\\end{aligned}", False))


class SettingsTests(unittest.TestCase):
    def test_defaults_and_invalid_values(self):
        values, _raw = settings.parse('{"v":1,"culture":"us","tab_validate":true,"matrix_env":"nope"}')
        self.assertEqual(values["culture"], "us")
        self.assertTrue(values["tab_validate"])
        self.assertIsNone(values["matrix_env"])
        self.assertTrue(values["auto_detect"])
        self.assertEqual(settings.parse("pas du json")[0], settings.DEFAULTS)
        self.assertEqual(settings.parse('{"v":2,"culture":"us"}')[0], settings.DEFAULTS)

    def test_serialize_matches_word_and_keeps_unknown_keys(self):
        values, raw = settings.parse('{"v":1,"culture":"fr","play_sounds":true,"curve_style":"hand"}')
        values["tab_validate"] = True
        out = settings.serialize(values, raw)
        self.assertTrue(out.startswith('{"v":1,"culture":"fr",'))
        self.assertIn('"tab_validate":true', out)
        self.assertIn('"play_sounds":true', out)
        self.assertIn('"curve_style":"hand"', out)
        self.assertNotIn("null", out)
        self.assertNotIn(": ", out)

    def test_file_round_trip(self):
        import tempfile
        d = tempfile.mkdtemp(prefix="mc-settings-")
        old = os.environ.get("MATHCURSOR_SETTINGS")
        os.environ["MATHCURSOR_SETTINGS"] = os.path.join(d, "settings.json")
        try:
            self.assertFalse(settings.get("tab_validate"))
            self.assertTrue(settings.update({"tab_validate": True, "culture": "us"}))
            self.assertTrue(settings.get("tab_validate"))
            self.assertEqual(settings.engine_culture(), "us")
            self.assertEqual(settings.engine_culture(physchem=True, units=False), "us+physchem+nounits")
            settings.update({"interval_sep": ";", "matrix_env": "bmatrix"})
            self.assertEqual(settings.engine_culture(), "us+sep=;+mat=bmatrix")
            settings.update({"interval_sep": None, "matrix_env": None})
            self.assertEqual(settings.engine_culture(), "us")
        finally:
            if old is None:
                del os.environ["MATHCURSOR_SETTINGS"]
            else:
                os.environ["MATHCURSOR_SETTINGS"] = old


class SourceTests(unittest.TestCase):
    def test_round_trip(self):
        for kind, lines in (("eq", [("x2 + 1", 0)]),
                            ("chain", [("(x+1)2 = x2+2x+1", 1), ("= x2 + 2x + 1 + 0", 0)]),
                            ("system", [("{ 2x+y=5\nx-y=1", 0)])):
            title, desc = source.encode(kind, lines)
            self.assertTrue(title.startswith("mc:" + kind + ":"))
            self.assertEqual(source.decode(title, desc), (kind, lines))

    def test_description_is_what_was_typed(self):
        _title, desc = source.encode("chain", [("a = b", 0), ("= c", 2)])
        self.assertEqual(desc, "a = b\n= c")

    def test_foreign_objects_are_ignored(self):
        self.assertIsNone(source.decode("", ""))
        self.assertIsNone(source.decode("Figure 1", "une image"))
        self.assertIsNone(source.decode("mc:eq:0", ""))
        self.assertIsNone(source.decode("mc:eq:0,1", "une seule ligne"))
        self.assertIsNone(source.decode("mc:autre:0", "x"))

    def test_revert_text(self):
        self.assertEqual(source.text_of("chain", [("a = b", 0), ("= c", 0)]), ["a = b", "= c"])
        self.assertEqual(source.text_of("system", [("{ a\nb", 0)]), ["{ a\nb"])


class ServicesTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._env = {k: os.environ.get(k) for k in ("MATHCURSOR_DATA", "MATHCURSOR_FEEDBACK_URL")}
        os.environ["MATHCURSOR_DATA"] = tempfile.mkdtemp(prefix="mc-data-")
        os.environ.pop("MATHCURSOR_FEEDBACK_URL", None)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_endpoints_follow_the_report_url(self):
        self.assertEqual(services.report_url(), "https://mathcursor.pages.dev/api/v1/report")
        self.assertEqual(services.usage_url(), "https://mathcursor.pages.dev/api/v1/usage")
        self.assertEqual(services.version_url(), "https://mathcursor.pages.dev/api/v1/version")
        os.environ["MATHCURSOR_FEEDBACK_URL"] = "http://127.0.0.1:1234/api/v1/report"
        self.assertEqual(services.usage_url(), "http://127.0.0.1:1234/api/v1/usage")
        os.environ["MATHCURSOR_FEEDBACK_URL"] = "pas une url"
        self.assertEqual(services.report_url(), "https://mathcursor.pages.dev/api/v1/report")

    def test_version_compare(self):
        self.assertTrue(services.is_newer("0.2.1", "0.2.0"))
        self.assertTrue(services.is_newer("v1.0.0", "0.15.3"))
        self.assertFalse(services.is_newer("0.2.0", "0.2.0"))
        self.assertFalse(services.is_newer("0.1.9", "0.2.0"))
        self.assertFalse(services.is_newer("n'importe quoi", "0.2.0"))
        self.assertFalse(services.is_newer(None, "0.2.0"))

    def test_counter_respects_the_setting(self):
        self.assertEqual(services.pending(), 0)
        services.count_formula(False)
        self.assertEqual(services.pending(), 0)
        services.count_formula(True)
        services.count_formula(True)
        self.assertEqual(services.pending(), 2)
        self.assertIsNone(services.flush_usage(False))
        self.assertEqual(services.pending(), 2)

    def test_report_payload_matches_word(self):
        r = services.build_report("x2", "x^{2}", "soit x2", "faux", "", "LibreOffice 24.8", "journal")
        for key in ("version", "ts", "user_id", "session_id", "source_text", "proposed_latex",
                    "committed_latex", "paragraph_context", "user_comment", "user_email",
                    "log_tail", "metadata"):
            self.assertIn(key, r)
        self.assertEqual(r["metadata"]["host"], "libreoffice")
        self.assertEqual(r["source_text"], "x2")
        self.assertEqual(r["user_id"], "")  # aucun identifiant d'installation


class StudyTableTests(unittest.TestCase):
    """Mêmes attentes que StudyTableTemplateTests.cs."""

    @staticmethod
    def cols(pattern):
        return [{"L": T.LABEL, "F": T.FRONTIER, "I": T.INTERVAL}[c] for c in pattern]

    def test_templates(self):
        kinds, rows = T.build(T.SIGN)
        self.assertEqual(kinds, [T.X, T.SIGN])
        self.assertTrue(all(len(r) == T.VALUE_COLUMN_COUNT + 1 for r in rows))
        x = rows[0]
        self.assertEqual((x[0].text, x[0].italic, x[0].math), ("x", True, False))
        self.assertEqual([x[1].text, x[3].text, x[5].text], ["−∞", "0", "+∞"])
        self.assertEqual((rows[1][0].text, rows[1][0].math), ("f(x)", True))
        kinds, rows = T.build(T.VARIATION)
        self.assertEqual(kinds, [T.X, T.SIGN, T.VARIATION])
        self.assertEqual(rows[1][0].text, "f′(x)")
        self.assertEqual([c.text for c in rows[1][1:]], ["", "+", "0", "−", ""])
        self.assertEqual([c.text for c in rows[2][1:]], ["", T.ARROW_UP, "", T.ARROW_DOWN, ""])
        self.assertEqual([T.template_column_kind(c) for c in range(6)], self.cols("LFIFIF"))

    def test_roles_and_styles(self):
        self.assertEqual(T.role_for(T.SIGN, T.INTERVAL), T.R_INTERVAL)
        self.assertEqual(T.role_for(T.VARIATION, T.INTERVAL), T.R_ARROW)
        self.assertEqual(T.role_for(T.X, T.FRONTIER, forbidden=True), T.R_FRONTIER)
        self.assertEqual(T.role_for(T.SIGN, T.FRONTIER, forbidden=True), T.R_FORBIDDEN)
        for style in (T.LABEL_X_STYLE, T.LABEL_SIGN_STYLE, T.LABEL_VARIATION_STYLE):
            kind = T.row_kind_from_label_style(style)
            self.assertIsNotNone(kind)
            self.assertEqual(T.style_for(T.R_LABEL, kind), style)
        self.assertEqual(T.style_for(T.R_FRONTIER, T.X), T.HEADER_FRONTIER_STYLE)
        self.assertEqual(T.style_for(T.R_INTERVAL, T.X), T.HEADER_INTERVAL_STYLE)
        self.assertEqual(T.style_for(T.R_FRONTIER, T.SIGN), T.FRONTIER_STYLE)
        self.assertEqual(T.column_kind_from_x_row_style(T.FRONTIER_STYLE), T.FRONTIER)
        self.assertEqual(T.column_kind_from_x_row_style(T.INTERVAL_STYLE), T.INTERVAL)
        self.assertIsNone(T.column_kind_from_x_row_style("Normal"))

    def test_choices(self):
        self.assertEqual(T.choices_for(T.R_INTERVAL, T.SIGN, True, True), [])
        self.assertEqual(T.choices_for(T.R_FRONTIER, T.X, True, False), [])
        self.assertEqual(T.choices_for(T.R_INTERVAL, T.X, True, False), [])
        self.assertEqual(T.choices_for(T.R_FRONTIER, T.SIGN, True, True), [T.A_ZERO, T.A_FORBIDDEN])
        self.assertEqual(T.choices_for(T.R_FORBIDDEN, T.SIGN, True, True), [T.A_FORBIDDEN])
        self.assertEqual(T.choices_for(T.R_LABEL, T.SIGN, True, True),
                         [T.A_SIGN_ROW, T.A_VARIATION_ROW, T.A_DELETE_ROW])
        self.assertNotIn(T.A_DELETE_ROW, T.choices_for(T.R_LABEL, T.X, True, True))
        arrows = T.choices_for(T.R_ARROW, T.VARIATION, True, True)
        self.assertEqual([T.arrow_text(a) for a in arrows], [T.ARROW_UP, T.ARROW_DOWN, T.ARROW_RIGHT])
        # Ctrl+Espace dans une valeur de x : ajouter / supprimer une valeur
        self.assertEqual(T.choices_for(T.R_FRONTIER, T.X, True, False, explicit=True),
                         [T.A_VALUE_LEFT, T.A_VALUE_RIGHT, T.A_DELETE_VALUE])
        self.assertEqual(T.choices_for(T.R_FRONTIER, T.X, False, False, explicit=True),
                         [T.A_VALUE_LEFT, T.A_VALUE_RIGHT])

    def test_column_widths(self):
        for pattern in ("LFIFIF", "LFIFIFIFIF", "LFIFIFIFIFIFIF"):
            w = T.column_widths(self.cols(pattern))
            self.assertAlmostEqual(sum(w), 100.0, places=2)
            self.assertEqual(w[0], T.LABEL_COLUMN_PCT)
            self.assertTrue(all(x > 0 for x in w))
        few = T.column_widths(self.cols("LFIFIF"))
        many = T.column_widths(self.cols("LFIFIFIFIFIFIFIFIFIF"))
        self.assertEqual(few[1], T.MAX_FRONTIER_PCT)
        self.assertLess(many[1], few[1])
        self.assertGreater(many[2], many[1])

    def test_add_and_delete_value_plans(self):
        self.assertEqual(T.plan_add_value(3, True, 6), (4, T.INTERVAL, T.FRONTIER))
        self.assertEqual(T.plan_add_value(3, False, 6), (3, T.FRONTIER, T.INTERVAL))
        with self.assertRaises(IndexError):
            T.plan_add_value(0, True, 6)
        cols = self.cols("LFIFIF")
        self.assertEqual(T.plan_delete_value(cols, 3), [4, 3])
        self.assertEqual(T.plan_delete_value(cols, 5), [5, 4])
        self.assertIsNone(T.plan_delete_value(cols, 2))                  # un intervalle
        self.assertIsNone(T.plan_delete_value(self.cols("LFIF"), 1))     # il faut garder deux valeurs

    def test_extremum_alignment(self):
        self.assertEqual(T.extremum_align(T.ARROW_UP, T.ARROW_DOWN), "top")
        self.assertEqual(T.extremum_align(T.ARROW_DOWN, T.ARROW_UP), "bottom")
        self.assertEqual(T.extremum_align(T.ARROW_UP, T.ARROW_UP), "center")
        self.assertEqual(T.extremum_align(None, T.ARROW_UP), "bottom")
        self.assertEqual(T.extremum_align(None, T.ARROW_DOWN), "top")
        self.assertEqual(T.extremum_align(T.ARROW_UP, None), "top")
        self.assertEqual(T.extremum_align(T.ARROW_DOWN, None), "bottom")
        self.assertEqual(T.extremum_align(None, None), "center")

    def test_plain_value(self):
        for s in ("", " ", "0", "-3", "−∞", "+∞", "2,5"):
            self.assertTrue(T.is_plain_value(s), s)
        for s in ("racine 3", "pi/2", "x"):
            self.assertFalse(T.is_plain_value(s), s)


class StringsTests(unittest.TestCase):
    def test_language_follows_the_ui(self):
        strings.set_lang("fr-FR")
        self.assertEqual(strings.t("more"), "voir plus")
        strings.set_lang("en-US")
        self.assertEqual(strings.t("more"), "show more")
        strings.set_lang("de")
        self.assertEqual(strings.lang(), "en")
        strings.set_lang("fr")


@unittest.skipUnless(os.path.isfile(_ANALYZE), "analyze non construit (cargo build --release -p mc-engine)")
class DetectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = EngineClient(_ANALYZE)

    @classmethod
    def tearDownClass(cls):
        cls.engine.quit()

    def para(self, text, esc=None):
        return P.build([(P.TEXT, text, 0)] if esc is None else esc)

    def test_manual_takes_longest_readable_zone(self):
        para = self.para("On sait que P(A) = 0,4")
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(para.text[c.start:c.end], "P(A) = 0,4")
        self.assertEqual(c.kind, "zone")
        self.assertTrue(c.sms and c.labels)

    def test_manual_after_a_formula(self):
        para = P.build([(P.TEXT, "Soit ", 0), (P.OBJECT, 1), (P.TEXT, " et x2+1", 0)])
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(para.text[c.start:c.end], "x2+1")

    def test_manual_offsets_survive_astral_characters(self):
        para = self.para(X + " et x2+1")
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(para.text[c.start:c.end], "x2+1")

    def test_manual_reads_superscript_format(self):
        # « x2 » avec le 2 en exposant, puis « +1 » : x² + 1, pas x·2 + 1
        para = P.build([(P.TEXT, "x", 0), (P.TEXT, "2", 33), (P.TEXT, "+1", 0)])
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(c.labels[0], "x^{2}+1")

    def test_manual_nothing_to_read(self):
        self.assertIsNone(detect.manual(self.para("   "), 3, self.engine, "fr"))
        self.assertIsNone(detect.manual(self.para("bonjour à tous ?"), 16, self.engine, "fr"))

    def test_relation_line_is_a_block(self):
        para = self.para("= 2x + 1")
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(c.kind, "rel")
        self.assertTrue(c.labels[0].startswith("="))
        self.assertEqual(c.meta["steno"], "= 2x + 1")
        self.assertIsNone(detect.manual(self.para("="), 1, self.engine, "fr"))

    def test_system_is_a_block(self):
        para = self.para("{ 2x+y=5 ; x-y=1")
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(c.kind, "system")
        self.assertTrue(c.sms[0].startswith("left lbrace"))

    def test_same_line_relation_merges_with_our_equation(self):
        # « f(x) » déjà converti, puis « =2 » tapé derrière : une seule formule
        ours = P.build([(P.OBJECT, 1, [("eq", [("f(x)", 0)])]), (P.TEXT, " = 2", 0)])
        c = detect.manual(ours, len(ours.text), self.engine, "fr")
        self.assertEqual((c.start, c.end), (0, len(ours.text)))
        self.assertEqual(c.meta["steno"], "f(x) = 2")
        self.assertEqual(c.labels[0], "f(x)=2")
        # objet étranger (image, formule d'une autre origine) : pas de fusion
        other = P.build([(P.OBJECT, 1), (P.TEXT, " = 2", 0)])
        c = detect.manual(other, len(other.text), self.engine, "fr")
        self.assertTrue(c is None or c.start > 0)
        # marqueur seul : on attend la suite
        waiting = P.build([(P.OBJECT, 1, [("eq", [("f(x)", 0)])]), (P.TEXT, " =", 0)])
        self.assertIsNone(detect.manual(waiting, len(waiting.text), self.engine, "fr"))

    def test_culture_overrides_reach_the_engine(self):
        para = self.para("(1 2 ; 3 4)")
        c = detect.manual(para, len(para.text), self.engine, "fr+mat=bmatrix")
        self.assertIn("bmatrix", c.labels[0])
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertIn("pmatrix", c.labels[0])

    def test_chain_line_with_autocorrected_dash(self):
        para = P.build([(P.TEXT, "<=> ax+2 – 4= 2", 0)])
        c = detect.manual(para, len(para.text), self.engine, "fr")
        self.assertEqual(c.kind, "rel")
        self.assertIn("ax+2-4=2", c.labels[0])
        self.assertEqual(c.meta["steno"], "<=> ax+2 - 4= 2")

    def test_extended_goes_one_stop_left(self):
        para = self.para("soit f(x) = 2x")
        c = detect.extended(para, 12, 14, self.engine, "fr")
        self.assertEqual(para.text[c.start:c.end], "f(x) = 2x")
        self.assertIsNone(detect.extended(para, 0, 14, self.engine, "fr"))

    @unittest.skipUnless(os.path.isfile(_NER) and os.path.isdir(_MODEL), "mc-ner ou models/latest absent")
    def test_auto_detects_a_zone_at_the_caret(self):
        ner = NerClient(_NER, _MODEL)
        try:
            para = self.para("On pose f(x) = x2 + 3x - 1")
            c = detect.auto(para, len(para.text), self.engine, ner, "fr")
            self.assertIsNotNone(c)
            self.assertIn("x2 + 3x - 1", para.text[c.start:c.end])
            # signal de sortie : double espace
            para = self.para("f(x) = x2  ")
            self.assertIsNone(detect.auto(para, len(para.text), self.engine, ner, "fr"))
            # après une formule : le NER ne voit que ce qui suit
            para = P.build([(P.TEXT, "Soit ", 0), (P.OBJECT, 1), (P.TEXT, " et g(x) = 2x + 1", 0)])
            c = detect.auto(para, len(para.text), self.engine, ner, "fr")
            self.assertIsNotNone(c)
            self.assertGreater(c.start, 5)
        finally:
            ner.quit()


if __name__ == "__main__":
    unittest.main(verbosity=1)
