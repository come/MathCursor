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

using System.Collections.Generic;

namespace MathCursor.Engine;

// score.js — filtre COUPE + COÛT. GÉNÉRIQUE : ne lit que les FEATURES (class, looseness,
// cut, bracketed, mapping), jamais un nom d'opérateur.
internal static class Score
{
    private const double PENALTY = 1.5;
    private const double WIDEN = 1;
    private const double MODE_MIX = 3;
    private const double ORIENT = 0.5;
    private const double MAP_DEF = 2.5;
    private const double HOLE_COST = 3;
    // lecture secondaire d'un token Ranked (mode physique-chimie : v⁰ derrière v₀) :
    // reste dans la popup (< PopupGap = 2) mais toujours derrière la préférée.
    // COUPLAGE : doit dépasser l'écart d'inversion de 1 entre (x^2) et (x_2) sous une
    // fonction (la parenthèse d'un indice reste un nœud « paren », celle d'une
    // puissance se dissout) — sinon f(x2) lit x₂ d'abord. Gardé par les fixtures
    // physchem « f(x2) » et « cos(x2) ».
    private const double SECONDARY = 1.5;
    private const double SUM = 3; // pour cohérence avec looseness (non utilisé directement ici)
    // indice qui avale l'application d'une lettre (P_{A(B)}) : au moins l'écart de popup
    // (ForestEngine.PopupGap = 2) → la lecture « nom indicé appliqué » passe en auto.
    private const int SWALLOW = 2;

    private static VocabEntry? Decl(Node n) => n.Sym != null && Vocabulary.Vocab.TryGetValue(n.Sym, out var v) ? v : null;
    private static List<Node> Parts(Node n) => n.EffectiveParts();
    private static bool IsStrong(Node n) { var d = Decl(n); return n.Type != "atom" && d != null && d.Class == Vocabulary.STRONG; }
    private static bool IsWeak(Node n) { var d = Decl(n); return n.Type != "atom" && d != null && d.Class == Vocabulary.WEAK; }

    // ── Filtre COUPE ─────────────────────────────────────────────────────────
    private static bool CoversSpacedWeak(Node n)
    {
        if (n.Type == "atom" || n.Grouped) return false;
        if (IsWeak(n) && n.Spaced) return true;
        foreach (var c in Parts(n)) if (CoversSpacedWeak(c)) return true;
        return false;
    }

    private static bool IsCutOp(Node n) { var d = Decl(n); return n.Type != "atom" && d != null && d.Cut; }

    public static bool CrossesCut(Node n)
    {
        if (n.Type == "atom") return false;
        if (IsStrong(n)) { foreach (var c in Parts(n)) if (CoversSpacedWeak(c)) return true; }
        if (!IsCutOp(n)) { foreach (var c in Parts(n)) if (IsCutOp(c) && !c.Grouped) return true; }
        foreach (var c in Parts(n)) if (CrossesCut(c)) return true;
        return false;
    }

    // ── Coût ───────────────────────────────────────────────────────────────
    private static double Loose(Node n)
    {
        var d = Decl(n);
        if (d == null) return 0;
        return d.Looseness + (d.Shape == "infix" && n.Spaced ? 1.5 : 0);
    }

    private static int Inversions(Node n)
    {
        if (n.Type == "atom") return 0;
        int inv = 0;
        var d = Decl(n);
        var parts = Parts(n);
        for (int k = 0; k < parts.Count; k++)
        {
            var c = parts[k];
            // Devant une unité, un script atomique (x² m, 10⁻³ ms) n'est pas une
            // inversion : il se lit d'un bloc (cf. LatexRenderer.Child). Idem un nom
            // INDICÉ appliqué à une parenthèse : P_A(B), f_n(x), u_n(1+r) (ADR
            // 2026-10-28-Fix-indexed-name-application).
            bool block = (d != null && d.UnitOp && AtomicScript(c))
                || (d != null && d.Apply && k == 0 && IndexedName(c));
            if (c.Type != "atom" && d != null && Loose(n) < Loose(c) && !block) inv++;
            // Indice qui avale une application (P_{A(B)}) : écarté au-delà de la popup.
            if (d != null && d.Sub && k == 1 && SwallowsApply(c)) inv += SWALLOW;
            inv += Inversions(c);
        }
        return inv;
    }

    private static bool AllAtomParts(Node n)
    {
        foreach (var c in Parts(n)) if (c.Type != "atom") return false;
        return true;
    }

    // Script à opérandes atomiques (x², u_n, 10⁻³ tight) : une lettre habillée,
    // visuellement d'un seul bloc.
    internal static bool AtomicScript(Node n) =>
        Decl(n) is { Sup: true } or { Sub: true } or { AtomicLook: true } && AllAtomParts(n);

    // Nom INDICÉ (P_A, f_n, P_Ā) : indice dont la base est un atome et l'indice un
    // atome ou une décoration tight d'atome — se lit d'un bloc devant une parenthèse
    // (ADR 2026-10-28-Fix-indexed-name-application).
    private static bool IndexedName(Node n)
    {
        if (Decl(n) is not { Sub: true }) return false;
        var p = Parts(n);
        // base = lettre ou symbole (P, f, \Gamma), jamais un nombre (« 1_n » n'est pas un nom)
        return p.Count == 2 && p[0].Type == "atom" && p[0].Sym is { Length: > 0 } b && b[0] is not (>= '0' and <= '9')
            && (p[1].Type == "atom" || (Decl(p[1]) is { AtomicLook: true } && Parts(p[1]).TrueForAll(AtomLike)));
    }

    // l'indice commence par l'application d'une LETTRE, éventuellement sous un script :
    // A(B), n(x)², n(x)_k — c'est la parenthèse du nom indicé qui a été avalée. Une
    // fonction nommée (φ(n), sin(x)) reste ambiguë (u_{φ(n)} sous-suite) : pas de pénalité.
    private static bool SwallowsApply(Node c)
    {
        if (Decl(c) is { Apply: true })
            return Parts(c) is { Count: > 0 } a && a[0].Type == "atom"
                && a[0].Sym is { Length: 1 } h && h[0] is >= 'A' and <= 'Z' or >= 'a' and <= 'z';
        return Decl(c) is { Sup: true } or { Sub: true } && Parts(c) is { Count: > 0 } p && SwallowsApply(p[0]);
    }

    // atome, ou atome entre parenthèses tapées (« bar(A) » → paren(A))
    private static bool AtomLike(Node x) =>
        x.Type == "atom" || (x.Type == "paren" && Parts(x) is { Count: 1 } q && q[0].Type == "atom");

    // Les décorations TIGHT (bar/vec/hat : opérande d'un seul morceau) sont
    // visuellement atomiques — \bar{z} est une lettre décorée, pas une
    // imbrication : elles ne déclenchent pas la pénalité de nesting (sinon
    // « abs z-conjz » perdait la lecture large \left|z-\bar{z}\right| que
    // « abs z+1 » propose).
    // Grandeur à exposant (10⁻³ ms, x² m) : la puissance et son unité forment un
    // seul bloc — pas une imbrication (sinon 2,5×10⁻³ ms passait derrière la
    // soustraction, ADR 2026-10-14-Feat-scientific-notation-linear-minus).
    private static bool NestStrong(Node n) =>
        IsStrong(n) && !n.Implicit && Decl(n) is not { AtomicLook: true } && !ScriptQuantity(n);
    private static bool ScriptQuantity(Node n) =>
        Decl(n) is { UnitOp: true } && Parts(n) is { Count: > 0 } p && AtomicScript(p[0]);
    // inBrackets : sous un conteneur Bracketed (fraction…), un script
    // atomique est aplati par les accolades — x² n'y est pas une imbrication
    // (sinon « 1/x+x2 » perd \frac{1}{x+x^2}). HORS conteneur bracketed
    // (lim, ÷…), il compte toujours : c'est ce qui écarte les lectures
    // absurdes \frac{\lim…1}{x} et f÷R² (mesuré, 2026-06-10).
    private static bool ContainsNest(Node n, bool inBrackets)
    {
        if (n.Type == "atom") return false;
        if (NestStrong(n) && !(inBrackets && AtomicScript(n))) return true;
        foreach (var c in Parts(n)) if (ContainsNest(c, inBrackets)) return true;
        return false;
    }

    private static int Nesting(Node n)
    {
        if (n.Type == "atom") return 0;
        int c = 0;
        foreach (var x in Parts(n)) c += Nesting(x);
        if (NestStrong(n))
        {
            bool br = Decl(n) is { Bracketed: true };
            foreach (var x in Parts(n)) if (ContainsNest(x, br)) { c++; break; }
        }
        // Décoration LARGE (\overline{…}, \overrightarrow{…}) sur un contenu non plat
        // (autre décoration, matrice, fraction…) = double imbrication (2 = écart de popup :
        // jamais l'intention, la lecture sort de la fenêtre) :
        // « vec AB+vec BC » ne propose pas \overrightarrow{AB+\overrightarrow{BC}}.
        // ADR 2026-11-26-Fix-bar-like-cos-and-primed-letters.
        if (Decl(n) is { Deco: true } && !Parts(n).TrueForAll(AtomLike) && !Parts(n).TrueForAll(Flat)) c += 2;
        return c;
    }

    // Contenu « plat » sous une décoration large : lettres, nombres, primes, scripts
    // atomiques, reliés par des opérateurs faibles ou des produits implicites.
    private static bool Flat(Node x)
    {
        if (x.Type == "atom") return true;
        if (x.Type == "postfix" || (x.Type == "infix" && (x.Implicit || IsWeak(x)))) return Parts(x).TrueForAll(Flat);
        return AtomicScript(x) && Decl(x) is not { Deco: true };
    }

    private static double Widen(Node n)
    {
        if (n.Type == "atom") return 0;
        double c = 0;
        foreach (var x in Parts(n)) c += Widen(x);
        if (n.Implicit)
        {
            var parts = Parts(n);
            for (int k = 0; k < parts.Count; k++)
            {
                var p = parts[k];
                // nom indicé collé à sa parenthèse (P_A(B), P_bar(A)(B)) : un seul bloc,
                // pas un élargissement — application, ou produit implicite devant un groupe
                if (k == 0 && IndexedName(p) && parts.Count == 2
                    && (Decl(n) is { Apply: true } || parts[1].Type == "paren" || parts[1].Grouped)) continue;
                if (p.Type != "atom" && !p.Grouped) { c += WIDEN; break; }
            }
        }
        return c;
    }

    private static double Base(Node n) => Inversions(n) + Nesting(n) + Widen(n);

    private static string Shape(Node n)
    {
        if (n.Type == "atom") return "a";
        var sb = new System.Text.StringBuilder();
        sb.Append(n.Sym ?? n.Type).Append('(');
        var parts = Parts(n);
        for (int k = 0; k < parts.Count; k++) { if (k > 0) sb.Append(','); sb.Append(Shape(parts[k])); }
        sb.Append(')');
        return sb.ToString();
    }

    private static double ParentRefund(Node n)
    {
        double r = 0;
        foreach (var c in Parts(n)) r += ParentRefund(c);
        var groups = new Dictionary<string, List<Node>>();
        foreach (var c in Parts(n))
        {
            if (c.Type == "atom" || c.Sig == null) continue;
            if (!groups.TryGetValue(c.Sig, out var g)) groups[c.Sig] = g = new List<Node>();
            g.Add(c);
        }
        double sym = 0;
        foreach (var g in groups.Values)
        {
            if (g.Count < 2) continue;
            var shapes = new HashSet<string>();
            foreach (var c in g) shapes.Add(Shape(c));
            if (shapes.Count == 1)
                foreach (var c in g) if (Loose(n) < Loose(c)) sym++;
        }
        double gestalt = 0;
        var d = Decl(n);
        if (d != null && d.Bracketed)
        {
            int inv = 0;
            foreach (var c in Parts(n)) if (c.Type != "atom" && Loose(n) < Loose(c)) inv++;
            if (inv >= 2) gestalt = inv - 1;
        }
        return r + (sym > gestalt ? sym : gestalt);
    }

    private static double GlobalCoherence(Node root)
    {
        var bySig = new Dictionary<string, (HashSet<string> Shapes, List<Node> Nodes)>();
        void Walk(Node x)
        {
            if (x.Type != "atom" && x.Sig != null)
            {
                if (!bySig.TryGetValue(x.Sig, out var g)) bySig[x.Sig] = g = (new HashSet<string>(), new List<Node>());
                g.Shapes.Add(Shape(x));
                g.Nodes.Add(x);
            }
            foreach (var c in Parts(x)) Walk(c);
        }
        Walk(root);
        double d = 0;
        foreach (var (shapes, nodes) in bySig.Values)
        {
            if (shapes.Count > 1) d += PENALTY * (shapes.Count - 1);
            else if (nodes.Count >= 2) d -= (nodes.Count - 1) * Base(nodes[0]);
        }
        return d;
    }

    private static double ModeCoherence(Node root)
    {
        var byCoh = new Dictionary<string, HashSet<int>>();
        void Walk(Node x)
        {
            if (x.Type == "atom" && x.Coh != null)
            {
                if (!byCoh.TryGetValue(x.Coh, out var g)) byCoh[x.Coh] = g = new HashSet<int>();
                g.Add(x.Ai);
            }
            foreach (var c in Parts(x)) Walk(c);
        }
        Walk(root);
        double d = 0;
        foreach (var idx in byCoh.Values) if (idx.Count > 1) d += MODE_MIX * (idx.Count - 1);
        return d;
    }

    // ── Cohérence de SLURP (« la symétrie », formulation utilisateur) ──────
    // Une fraction qui AVAIT la place de déborder (Node.Choice) a fait un
    // CHOIX : opérande droite composite (slurp) ou atomique (minimal). Comme
    // ModeCoherence pour R/ℝ : mélanger les choix dans une même expression
    // coûte MODE_MIX ; un choix slurp RÉPÉTÉ obtient la remise du dupliqué
    // (−min(Base)×(n−1), l'esprit de GlobalCoherence — un bonus fixe ne
    // réduit pas l'écart de base, qui vaut pile le PopupGap). Les fractions
    // SANS choix (1/2 en bord de segment) ne votent pas. Remplace les
    // régimes géométriques SiblingEcho (prolongement/jumelles) — couvre
    // « 1/2x + 1/2x2 », « 1/x+x2 * 1/x-x2 » ET « 1/x+x2 - 1/x-x2+x3 »
    // sans notion de fratrie ni de longueur.
    private static bool MinimalFrac(Node n) =>
        n.Type != "atom" && !n.Grouped && Decl(n) is { Bracketed: true }
        && Parts(n).Count == 2 && Parts(n)[1].Type == "atom";

    // feuille la plus à gauche — le LITTÉRAL que l'œil voit en premier.
    private static string? Leftmost(Node n)
    {
        while (n.Type != "atom")
        {
            var p = n.EffectiveParts();
            if (p.Count == 0) return null;
            n = p[0];
        }
        return n.Sym;
    }

    private readonly struct FracSite
    {
        public readonly bool Slurp; public readonly string Key; public readonly string Sig; public readonly double B;
        public FracSite(bool slurp, string key, string sig, double b) { Slurp = slurp; Key = key; Sig = sig; B = b; }
    }

    private static double SlurpCoherence(Node root)
    {
        // SITES de choix : fraction qui a débordé (Choice + opérande droite
        // composite) = SLURP ; fraction minimale enfant gauche d'un infixe
        // NON-espacé (le matériau à droite était slurpable) = MIN. Une
        // fraction sans choix (bord de segment) ne vote pas.
        List<FracSite>? sites = null;
        void Add(Node f, bool slurp)
        {
            var p = Parts(f);
            string key = (Leftmost(p[0]) ?? "?") + "/" + (Leftmost(p[1]) ?? "?");
            (sites ??= new List<FracSite>()).Add(new FracSite(slurp, key, f.Sig ?? "", Base(f)));
        }
        void Walk(Node x)
        {
            if (x.Type == "atom") return;
            var parts = Parts(x);
            if (x.Type == "infix" && !x.Spaced && parts.Count == 2 && MinimalFrac(parts[0]))
                Add(parts[0], slurp: false);
            if (x.Choice && Decl(x) is { Bracketed: true } && parts.Count == 2 && parts[1].Type != "atom")
                Add(x, slurp: true);
            foreach (var c in parts) Walk(c);
        }
        Walk(root);
        if (sites == null || sites.Count < 2) return 0;

        // COMPARABLES = mêmes littéraux de tête (numérateur + 1re feuille du
        // dénominateur) : l'œil voit deux « 1/x… » — \frac{3}{4} et
        // \frac{1}{2x} n'ont rien à se dire (mesuré : un mode GLOBAL pénalise
        // les expressions mixtes légitimes). Par paire comparable : modes
        // mélangés → +1 ; slurps répétés à signatures DISTINCTES (les
        // identiques sont déjà remboursées par GlobalCoherence) → remise du
        // dupliqué −min(Base).
        double d = 0;
        for (int i = 0; i < sites.Count; i++)
            for (int k = i + 1; k < sites.Count; k++)
            {
                var a = sites[i]; var b = sites[k];
                if (a.Key != b.Key) continue;
                if (a.Slurp != b.Slurp) d += 1;
                // remise du dupliqué, prudente : min des deux bases (max
                // sur-corrige — mesuré : la paire symétrique MINIMALE de
                // « 1/2x + 1/2x2 » sortait de la fenêtre).
                else if (a.Slurp && a.Sig != b.Sig) d -= System.Math.Min(a.B, b.B);
            }
        return d;
    }

    private static double MatrixExtra(Node n)
    {
        if (n.Type == "atom") return 0;
        double e = 0;
        foreach (var c in Parts(n)) e += MatrixExtra(c);
        if (n.Type == "matrix" && n.Alt) e += ORIENT;
        return e;
    }

    private static double DefChain(Node n)
    {
        double r = 0;
        foreach (var c in Parts(n)) r += DefChain(c);
        var d = Decl(n);
        if (d != null && d.Mapping)
            foreach (var c in Parts(n)) if (IsCutOp(c) && !c.Grouped) { r += MAP_DEF; break; }
        return r;
    }

    private static int Holes(Node n)
    {
        int h = n.Hole ? 1 : 0;
        foreach (var c in Parts(n)) h += Holes(c);
        return h;
    }

    private static int Secondaries(Node n)
    {
        int s = n.Secondary ? 1 : 0;
        foreach (var c in Parts(n)) s += Secondaries(c);
        return s;
    }

    // ── homogénéité des grandeurs (ADR 2026-12-09-Feat-literal-readings-scored-not-lexed) ──
    // Dimension d'un nœud : nombre pur, grandeur (nombre·unité) ou inconnue (lettre). Tous les
    // termes d'une chaîne de somme et les membres d'une relation ne mêlent pas grandeur et
    // nombre pur (2 t + 1 : la lecture « tonne » est mal formée). Une incohérence coûte comme
    // un trou : un défaut de forme coûte toujours pareil.
    internal const double DIM_MIX = HOLE_COST;

    private enum Dim { Pure, Unit, Free }

    private static bool IsNumber(string? s)
    {
        if (string.IsNullOrEmpty(s)) return false;
        bool digit = false;
        foreach (var c in s!)
        {
            if (c >= '0' && c <= '9') digit = true;
            else if ("{},.".IndexOf(c) < 0) return false;
        }
        return digit;
    }

    // Somme ARITHMÉTIQUE : classe SUM et aucune nature d'opérande déclarée (∪ est SUM mais
    // porte sur des ensembles).
    private static bool IsSum(Node n) =>
        n.Type == "infix" && Decl(n) is { } e && e.Looseness == Vocabulary.LoosenessOf("SUM") && e.Operands == null;

    // Termes d'une chaîne de somme (a + b - c + d), quel que soit le regroupement.
    private static void SumTerms(Node n, List<Node> outp)
    {
        if (IsSum(n)) foreach (var c in Parts(n)) SumTerms(c, outp);
        else outp.Add(n);
    }

    private static Dim DimOf(Node n, ref int bad)
    {
        List<Node> kids;
        if (IsSum(n)) { kids = new List<Node>(); SumTerms(n, kids); }
        else kids = Parts(n);
        var ds = new List<Dim>(kids.Count);
        foreach (var c in kids) ds.Add(DimOf(c, ref bad));

        switch (n.Type)
        {
            // une unité n'a de dimension que portée par un nombre (opérateur ·unit) : seule,
            // c'est une lettre
            case "atom": return IsNumber(n.Sym) ? Dim.Pure : Dim.Free;
            case "paren": return ds.Count > 0 ? ds[0] : Dim.Free;
            case "infix": case "prefix": case "nary": case "postfix": break;
            default: return Dim.Free;
        }
        var e = Decl(n);
        if (e == null) return Dim.Free;
        if (e.UnitOp) return Dim.Unit;
        // signature déclarée (ensembles, variable liée) : un nombre pur n'y est jamais reçu ;
        // l'homogénéité ne s'applique pas (opérateur non arithmétique)
        if (e.Operands is { } sorts)
        {
            for (int k = 0; k < ds.Count; k++)
                if (ds[k] == Dim.Pure && k < sorts.Count && sorts[k] != null) bad++;
            return Dim.Free;
        }
        double sum = Vocabulary.LoosenessOf("SUM"), rel = Vocabulary.LoosenessOf("REL");
        double prod = Vocabulary.LoosenessOf("PROD"), pow = Vocabulary.LoosenessOf("POW"), app = Vocabulary.LoosenessOf("APP");
        if (n.Type == "prefix" && ds.Count == 1 && (e.Looseness == app || e.Looseness == sum))
            // signe (neg / pos) : dimension de l'opérande ; fonction : inconnue
            return n.Sym is "neg" or "pos" ? ds[0] : Dim.Free;
        if (e.Looseness == sum || e.Looseness == rel)
        {
            bool unit = ds.Contains(Dim.Unit), pure = ds.Contains(Dim.Pure);
            if (unit && pure) { bad++; return Dim.Free; }
            if (ds.TrueForAll(d => d == Dim.Pure)) return Dim.Pure;
            return unit && !ds.Contains(Dim.Free) ? Dim.Unit : Dim.Free;
        }
        if (e.Looseness == prod)
            return ds.Contains(Dim.Free) ? Dim.Free : ds.Contains(Dim.Unit) ? Dim.Unit : Dim.Pure;
        if (e.Looseness == pow) return ds.Count > 0 ? ds[0] : Dim.Free;
        return Dim.Free;
    }

    // Nombre de défauts de forme (homogénéité, nature des opérandes) d'un arbre. Tranche le
    // CHOIX LEXICAL, jamais la structure : appliqué par flux (ForestEngine.Streams), pas ici.
    internal static int IllFormed(Node root)
    {
        int bad = 0;
        DimOf(root, ref bad);
        return bad;
    }

    public static double Cost(Node n) =>
        Base(n) + MatrixExtra(n) + HOLE_COST * Holes(n) + SECONDARY * Secondaries(n) + GlobalCoherence(n) + ModeCoherence(n) + SlurpCoherence(n) - ParentRefund(n) - DefChain(n);
}
