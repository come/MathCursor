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
using System.Linq;

namespace MathCursor.Engine;

// Domaines des lectures (ADR 2026-11-26-Feat-reading-domain-tags). Les étiquettes vivent
// sur les lectures : vocabulaire (symbols.json domain / altDomains) et sources du lexer
// (formule chimique, particule, grandeur, unité). Ce fichier ne nomme aucun domaine : la
// liste et les mélanges interdits viennent de domains.json.
internal static class Domains
{
    private static readonly Dictionary<string, object?> Data = EngineData.Obj(EngineData.Load("domains.json"));

    private static readonly HashSet<string> Known = new(EngineData.Arr(Data["domains"]).Select(EngineData.Str));

    // (porteur, interdit) : un nœud du domaine porteur ne contient pas, dans son opérande,
    // un nœud du domaine interdit.
    private static readonly HashSet<(string, string)> ForbiddenUnder = new(
        EngineData.Arr(Data["forbiddenUnder"]).Select(p =>
        {
            var a = EngineData.Arr(p);
            return (Check(EngineData.Str(a[0])), Check(EngineData.Str(a[1])));
        }));

    // Domaines recevables seulement en indice / exposant : label = mot du vocabulaire lu
    // littéralement (p_int, v_max). ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
    private static readonly HashSet<string> ScriptOnly = new(
        Data.TryGetValue("scriptOnly", out var so) && so != null
            ? EngineData.Arr(so).Select(x => Check(EngineData.Str(x)))
            : Enumerable.Empty<string>());

    // Un nom de domaine inconnu est une faute de données : on la signale au chargement.
    internal static string Check(string d) =>
        Known.Contains(d) ? d : throw new InvalidOperationException($"domaine inconnu : {d}");

    // Domaine d'un nœud : celui de sa lecture (atome), sinon celui de son opérateur.
    internal static string? Of(Node n)
    {
        if (n.Type == "atom") return n.Dom;
        return n.Dom ?? (n.Sym != null && Vocabulary.Vocab.TryGetValue(n.Sym, out var v) ? v.Domain : null);
    }

    // Lecture recevable sous ces options : tous ses domaines actifs, aucun mélange interdit.
    internal static bool Accepts(Node root, EngineCulture culture)
    {
        bool ok = true;
        var carriers = new List<string>();   // domaines des ancêtres porteurs
        void Walk(Node x, bool inScript)
        {
            if (!ok) return;
            string? d = Of(x);
            if (d != null)
            {
                if (!culture.Allows(d)) { ok = false; return; }
                if (!inScript && ScriptOnly.Contains(d)) { ok = false; return; }
                foreach (var c in carriers) if (ForbiddenUnder.Contains((c, d))) { ok = false; return; }
            }
            if (d != null) carriers.Add(d);
            // opérande droit d'un indice / exposant = position d'étiquette
            bool script = x.Type == "infix" && x.Sym != null && Vocabulary.Vocab.TryGetValue(x.Sym, out var v) && (v.Sub || v.Sup);
            var parts = x.EffectiveParts();
            for (int k = 0; k < parts.Count; k++) Walk(parts[k], inScript || (script && k == 1));
            if (d != null) carriers.RemoveAt(carriers.Count - 1);
        }
        Walk(root, false);
        return ok;
    }
}
