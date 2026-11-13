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

"""Tests de la comparaison souple (addon/compare.py). Sans Anki :

    python adapter-anki/tests/test_compare.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon"))

import compare  # noqa: E402


class CompareTests(unittest.TestCase):
    def test_formulas_extracted_in_order(self):
        self.assertEqual(
            compare.formulas(r"f'(x) = \(-\frac{1}{x^2}\) puis \[x^2\]"),
            [r"-\frac{1}{x^2}", "x^2"],
        )

    def test_has_formula(self):
        self.assertTrue(compare.has_formula(r"\(x\)"))
        self.assertFalse(compare.has_formula("le chat"))
        self.assertFalse(compare.has_formula(""))

    def test_html_is_ignored(self):
        self.assertEqual(
            compare.formulas(r"<div>\(a &lt; b\)</div>&nbsp;"),
            ["a < b"],
        )

    def test_identical_formula(self):
        self.assertTrue(compare.same(r"\(-\frac{1}{x^2}\)", r"\(-\frac{1}{x^2}\)"))

    def test_spacing_and_sizing_do_not_matter(self):
        self.assertTrue(compare.same(r"\(\dfrac{1}{x} \, + 1\)", r"\(\frac{1}{x}+1\)"))
        self.assertTrue(compare.same(r"\(\left(x+1\right)^{2}\)", r"\((x+1)^2\)"))

    def test_display_and_inline_are_equal(self):
        self.assertTrue(compare.same(r"\[x^2\]", r"\(x^2\)"))

    def test_text_around_the_formula_is_ignored(self):
        self.assertTrue(compare.same(r"f'(x) = \(2x\)", r"\(2x\)"))

    def test_different_writing_stays_different(self):
        self.assertFalse(compare.same(r"\(-\frac{1}{x^2}\)", r"\(\frac{-1}{x^2}\)"))

    def test_no_formula_never_matches(self):
        self.assertFalse(compare.same("le chat", "le chat"))
        self.assertFalse(compare.same(r"\(x\)", "x"))
        self.assertIsNone(compare.key("le chat"))

    def test_multi_char_braces_are_kept(self):
        self.assertFalse(compare.same(r"\(x^{12}\)", r"\(x^12\)"))


if __name__ == "__main__":
    unittest.main()
