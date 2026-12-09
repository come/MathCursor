// MathCursor: capturing mathematical intent from linear keyboard input.
// Copyright (C) 2026  Côme de Percin
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using MathCursor.Engine;
using Xunit;

namespace MathCursor.Engine.Tests;

// Invariance par renommage (ADR 2026-12-09-Feat-literal-readings-scored-not-lexed).
// Rejoue letter_invariance.json (partagé avec rust/mc-engine/tests/letter_invariance.rs) :
// dans chaque modèle, X devient chaque lettre de l'alphabet ; la première lecture doit
// rester la même à la lettre près. Une règle qui dépend d'une lettre précise échoue ici.
public class LetterInvarianceTests
{
    // Lecture où la lettre l est remplacée par §, hors noms de commandes (\frac).
    private static string Norm(string latex, char l)
    {
        var sb = new StringBuilder(latex.Length);
        for (int i = 0; i < latex.Length; i++)
        {
            char c = latex[i];
            if (c == '\\')
            {
                sb.Append(c);
                while (i + 1 < latex.Length && latex[i + 1] < 128 && char.IsLetter(latex[i + 1])) sb.Append(latex[++i]);
                continue;
            }
            sb.Append(c == l ? '§' : c);
        }
        return sb.ToString();
    }

    [Fact]
    public void FirstReadingDoesNotDependOnTheLetter()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "letter_invariance.json");
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var fails = new List<string>();
        foreach (var t in doc.RootElement.GetProperty("templates").EnumerateArray())
        {
            string tpl = t.GetProperty("tpl").GetString()!;
            bool physchem = t.TryGetProperty("physchem", out var pc) && pc.GetBoolean();
            var culture = EngineCulture.Fr.WithPhysChem(physchem);
            string alphabet = t.GetProperty("letters").GetString() switch
            {
                "upper" => "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                "lower" => "abcdefghijklmnopqrstuvwxyz",
                _ => "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
            };
            // lettres déjà écrites dans le modèle : le renommage y créerait une collision
            var fixedLetters = tpl.Where(c => c < 128 && char.IsLetter(c) && c != 'X').ToHashSet();
            (char L, string Top)? reference = null;
            foreach (char l in alphabet.Where(c => !fixedLetters.Contains(c)))
            {
                string src = tpl.Replace('X', l);
                var r = ForestEngine.Analyze(src, culture);
                string top = r.Ranked.Count > 0 ? Norm(r.Ranked[0].Latex, l) : "∅";
                if (reference == null) reference = (l, top);
                else if (reference.Value.Top != top)
                    fails.Add($"{tpl}{(physchem ? " [physchem]" : "")} : « {src} » → {top}  ≠  lettre {reference.Value.L} → {reference.Value.Top}");
            }
        }
        Assert.True(fails.Count == 0, $"{fails.Count} écart(s) :\n" + string.Join("\n", fails));
    }
}
