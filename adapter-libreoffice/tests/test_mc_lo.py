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

from mc_lo import detect  # noqa: E402
from mc_lo import paragraph as P  # noqa: E402
from mc_lo import relations as R  # noqa: E402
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
