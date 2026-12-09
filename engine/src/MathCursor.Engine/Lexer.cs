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

// lexer.js — chars → tokens. GÉNÉRIQUE : consulte le VOCABULAIRE pour savoir si un
// lexème est infixe/préfixe/n-aire. Ne nomme aucun opérateur.
internal static class Lexer
{
    private const int SplitCap = 4; // ≤ 2^4 flux ; au-delà, on découpe tout (un seul flux)
    // Points de choix « lecture littérale » par flux (2^n flux en plus) ; au-delà, seul le
    // flux spécialisé. ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
    private const int LitCap = 3;
    // Clé d'un point de choix « formule chimique » (distincte des mots, clé = position).
    private const int ChemKey = 1 << 30;
    private static readonly List<string?> LabelDom = new() { "label" };

    private static bool IsAlpha(char c) => (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
    private static bool IsDigit(char c) => c >= '0' && c <= '9';
    private static bool IsUpper(char c) => c >= 'A' && c <= 'Z';

    // L'autocorrection typographique FR de Word insère U+00A0 (et U+202F en
    // versions récentes) avant « : ; ! ? » — pour le lexer ce sont des espaces.
    // Domaine des lectures à lecture unique produites ici (ADR 2026-11-26-Feat-reading-domain-tags).
    private static readonly List<string?> UnitDom = new() { "unit" };
    private static readonly List<string?> PhysDom = new() { "phys" };

    private static bool IsSpace(char c) => c == ' ' || c == '\u00A0' || c == '\u202F';

    // ── jonction de tokens collés (JOIN) — premier match gagne ───────────────
    private sealed class JoinRule
    {
        public string[] Left = Array.Empty<string>();
        public string[] Right = Array.Empty<string>();
        public string[] Roles = Array.Empty<string>();
        public bool Sticky;
        public bool CrossSpace;
        // mode physique-chimie : indice ET puissance, ordre par PhysChem.ScriptOrder
        public bool PhysChemAlt;
    }

    private static readonly JoinRule[] Join =
    {
        // « x2 » → puissance SEULE (ADR 2026-06-10 sup-only : l'indice se
        // force avec _, les suites s'écrivent u_1 — contre-cas documenté).
        new() { Left = new[] { "name" }, Right = new[] { "num" }, Roles = new[] { "sup" }, Sticky = true, PhysChemAlt = true },
        new() { Left = new[] { "close" }, Right = new[] { "num" }, Roles = new[] { "sup" }, Sticky = true },
        new() { Left = new[] { "unit" }, Right = new[] { "num" }, Roles = new[] { "sup" }, Sticky = true, PhysChemAlt = true },
        new() { Left = new[] { "num" }, Right = new[] { "unit" }, Roles = new[] { "unitOp" }, Sticky = true, CrossSpace = true },
        new() { Left = new[] { "name", "unit", "post" }, Right = new[] { "open" }, Roles = new[] { "apply" } },
        new() { Left = new[] { "num", "name", "close", "post" }, Right = new[] { "name", "open", "func" }, Roles = new[] { "implicit" } },
        // lettre-unité (A, B, m, g…) derrière un postfixe ou une parenthèse fermante : une
        // unité ne s'attache qu'à un nombre, ici c'est une lettre (A'B', f'g, (a+b)m). Pas
        // derrière un nom : « sinus » ne doit pas se lire sin(u)·s.
        // ADR 2026-11-26-Fix-bar-like-cos-and-primed-letters.
        new() { Left = new[] { "close", "post" }, Right = new[] { "unit" }, Roles = new[] { "implicit" } },
    };

    public static List<Token> Lex(string src, EngineCulture culture, Func<int, bool>? choices = null, List<int>? runsOut = null,
        Func<int, bool>? litTake = null, List<int>? litsOut = null)
    {
        var toks = new List<Token>();
        int i = 0;
        // début du mot en cours (clé de son point de choix littéral) ; -1 = pas de choix
        // (raccourci @, morceau d'un découpage du moteur)
        int wstart = -1;
        bool litActive = litTake != null || litsOut != null;
        // point de choix rencontré : collecté, et lu littéralement si ce flux le demande
        bool TakeLiteral(int key)
        {
            litsOut?.Add(key);
            return litTake?.Invoke(key) ?? false;
        }
        bool sawSpace = false;
        int brk = 0, brc = 0;

        char Ch(int idx) => idx >= 0 && idx < src.Length ? src[idx] : '\0';
        bool Spaced(int a, int b) => IsSpace(Ch(a)) || IsSpace(Ch(b));
        void Push(Token t) { t.SpaceBefore = sawSpace; toks.Add(t); sawSpace = false; }
        Token? Last() => toks.Count > 0 ? toks[toks.Count - 1] : null;
        // Fin d'opérande : ce qui précède un infixe binaire. Un crochet ne l'est que s'il
        // FERME (]-2;3[ et [-2;3] : le crochet ouvre, le « - » est un signe).
        static bool EndsOperand(Token? t) => t != null && (t.Kind is "atom" or "rparen" or "bar" or "postfix" || (t.Kind == "bracket" && !t.Opens));

        bool StartsWithAt(string needle, int at)
        {
            if (at + needle.Length > src.Length) return false;
            return string.CompareOrdinal(src, at, needle, 0, needle.Length) == 0;
        }

        // classe+pousse UN mot (grec / mot-infixe / forme déclarée / mot-unité / atome).
        // Les alias de la culture sont résolus ICI (match exact) : les tokens
        // portent des Sym canoniques, l'aval (parser/score/render) ne voit
        // jamais un mot alias. Les replis « atome littéral » gardent le mot
        // original (« dans » isolé doit rendre « dans », pas « in »).
        void Word(string w, bool sp)
        {
            string k = culture.Canon(w);
            Vocabulary.Vocab.TryGetValue(k, out var v);
            VocabEntry? g = v is { Shape: "atom" } ? v
                : Vocabulary.Vocab.TryGetValue(w.ToLowerInvariant(), out var gl) ? gl : null;

            // Word AutoCorrect capitalise en début de phrase (« sum » → « Sum ») :
            // repli insensible à la casse pour les MOTS-CLÉS non-atomes ≥ 2
            // lettres (alias compris : « Somme » → somme → sum). Les atomes
            // gardent leur sémantique de casse (Pi → \Pi, R = ensemble) — leur
            // chemin (g) prime.
            if (v == null && g is not { Shape: "atom" } && w.Length >= 2)
            {
                var k2 = culture.Canon(w.ToLowerInvariant());
                if (k2 != k && Vocabulary.Vocab.TryGetValue(k2, out var v2)
                    && v2.Shape is not null and not "atom") // opérateurs seulement : ni atomes (casse signifiante) ni unités (Sym = mot original)
                { k = k2; v = v2; }
            }

            // Lecture spécialisée (mot-clé, mot-unité) = point de choix : le flux « littéral »
            // lit le mot tel quel, le score tranche. Un mot de plusieurs lettres lu
            // littéralement est une étiquette (domaine label : seulement en indice/exposant).
            // ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
            bool special = v != null && ((v.Shape is not null and not "atom") || (v.UnitWord && culture.Allows("unit")));
            if (special && litActive && wstart >= 0 && TakeLiteral(wstart))
                Push(new Token { Kind = "atom", Sym = w, Doms = w.Length >= 2 ? LabelDom : null });
            else if (g is { Shape: "atom", Alts: { } alts })
                Push(new Token { Kind = "atom", Syms = alts, Coh = g.Coh, Doms = g.AltDomains });
            else if (g is { Shape: "atom" })
                Push(new Token { Kind = "atom", Sym = IsUpper(w[0]) ? g.Upper : g.Lower });
            else if (v is { Shape: "infix" })
            {
                var prev = Last();
                bool binaryPos = EndsOperand(prev);
                if (binaryPos) Push(new Token { Kind = "infix", Sym = k, Spaced = sp });
                else if (v.Unary != null) Push(new Token { Kind = "prefix", Sym = v.Unary, Spaced = sp });
                // Relation-MOT (cut:true — approx, in, equiv, cong…) sans opérande
                // gauche : reste INFIXE comme les relations-symbole « = ≤ < »
                // (tête-de-relation → géré par la couche chaîne / erreur). Les
                // autres infixes-mots seuls (union, mod…) restent littéraux.
                else if (v.Cut) Push(new Token { Kind = "infix", Sym = k, Spaced = sp });
                else Push(new Token { Kind = "atom", Sym = w });
            }
            else if (v is { WordSpace: true } && !IsSpace(Ch(i)))
                Push(new Token { Kind = "atom", Sym = w });
            else if (v is { Shape: { } shape })
                Push(new Token { Kind = shape, Sym = k, Spaced = sp });
            // unités désactivées (ADR 2026-11-02-Feat-units-toggle) : le mot-unité
            // retombe sur l'atome littéral (« h » = variable h)
            else if (v is { UnitWord: true } && culture.Allows("unit"))
                Push(new Token { Kind = "atom", Sym = w, UnitWord = true, Doms = UnitDom });
            else
                Push(new Token { Kind = "atom", Sym = w });
        }

        // plus long mot-clé Splittable présent dans str à la position at.
        static string BestSplittableAt(string str, int at)
        {
            string b = "";
            foreach (var k in Vocabulary.SplittableTokens)
                if (k.Length > b.Length && at + k.Length <= str.Length && string.CompareOrdinal(str, at, k, 0, k.Length) == 0)
                    b = k;
            return b;
        }

        List<string> Decompose(string s)
        {
            var outp = new List<string>();
            int j = 0;
            while (j < s.Length)
            {
                string best = BestSplittableAt(s, j);
                // capitale de début de phrase (Word AutoCorrect) : « VecAB »,
                // « Sinx »… — en TÊTE de run seulement (c'est là que Word
                // capitalise), retenter en abaissant la 1re lettre et émettre
                // la clé minuscule (la capitale est involontaire).
                if (best.Length == 0 && j == 0 && IsUpper(s[0]) && s.Length >= 2)
                    best = BestSplittableAt(char.ToLowerInvariant(s[0]) + s.Substring(1), 0);
                if (best.Length > 0) { outp.Add(best); j += best.Length; }
                else if (IsUpper(s[j]))
                {
                    // suite de MAJUSCULES = UN morceau (paire de points géo :
                    // « vecAB » → vec + AB, pas vec·A·B où « A » mot-unité
                    // bloquerait la jonction — ADR split-distance-cost-vec).
                    int st = j;
                    while (j < s.Length && IsUpper(s[j])) j++;
                    outp.Add(s.Substring(st, j - st));
                }
                else { outp.Add(s[j].ToString()); j++; }
            }
            return outp;
        }

        // Notation scientifique linéaire « 2,5×10-3 » (ADR 2026-10-14-Feat-
        // scientific-notation-linear-minus) : nombre, multiplication TAPÉE
        // (l'opérateur qui porte le rôle implicit : * ×), « 10 » collé à
        // l'opérateur, chiffre collé derrière.
        bool SciContext(int after)
        {
            int n = toks.Count;
            if (n < 3 || sawSpace || !IsDigit(Ch(after))) return false;
            return toks[n - 1] is { Num: true, Sym: "10" } && SciLead(n - 1);
        }

        // « nombre × » juste avant l'index end des tokens (fin de liste par défaut).
        bool SciLead(int end)
        {
            if (end < 2) return false;
            Token mant = toks[end - 2], times = toks[end - 1];
            return mant.Num && times is { Kind: "infix", Implicit: false, Sym: { } ts }
                && Vocabulary.Vocab.TryGetValue(ts, out var tv) && tv.Implicit;
        }

        // Indice / exposant EXACT : groupe analysé à part puis émis en UN atome
        // derrière un _ / ^ sticky (vide = ignoré).
        void EmitScript(bool sub, string inner)
        {
            string latex = ScriptGroupLatex(inner, culture);
            if (latex.Length == 0) return;
            Push(new Token { Kind = "infix", Sym = Vocabulary.Role[sub ? "sub" : "sup"], Sticky = true, Hard = true });
            Push(new Token { Kind = "atom", Sym = latex });
        }

        while (i < src.Length)
        {
            char c = src[i];
            if (IsSpace(c)) { sawSpace = true; i++; continue; }
            // antislash LaTeX avalé devant un mot : \sum ≡ sum, \forall ≡
            // forall — le mot se résout ensuite par vocab + alias (les noms
            // divergents sont des alias génériques : \infty → inf, etc.).
            if (c == '\\' && IsAlpha(Ch(i + 1))) { i++; continue; }

            // Indice / exposant EXACTS (ScriptMarkers, mise en forme Word) :
            // groupe analysé à part puis émis en UN atome derrière un _ / ^
            // sticky. Non fermé = jusqu'à la fin ; orphelin/vide = ignoré.
            if (c == ScriptMarkers.SubOpen || c == ScriptMarkers.SupOpen)
            {
                bool sub = c == ScriptMarkers.SubOpen;
                int close = src.IndexOf(sub ? ScriptMarkers.SubClose : ScriptMarkers.SupClose, i + 1);
                int stop = close < 0 ? src.Length : close;
                string inner = src.Substring(i + 1, stop - i - 1);
                i = close < 0 ? src.Length : close + 1;
                EmitScript(sub, inner);
                continue;
            }
            if (ScriptMarkers.IsMarker(c)) { i++; continue; }
            // Run de caractères exposant/indice Unicode (x², x⁻¹, H₂O) = même groupe exact.
            if (ScriptMarkers.TryScriptChar(c, out bool usub, out _))
            {
                var gb = new System.Text.StringBuilder();
                while (i < src.Length && ScriptMarkers.TryScriptChar(src[i], out bool s2, out char p) && s2 == usub) { gb.Append(p); i++; }
                EmitScript(usub, gb.ToString());
                continue;
            }
            // mode physique-chimie : une formule chimique bornée (H2O, Fe2+) = UN atome à lectures
            // multiples ; une particule (e-) = un atome (ADR 2026-10-16-Feat-physics-chemistry-mode)
            // Domaines chem / phys (ADR 2026-11-26-Feat-reading-domain-tags).
            if (culture.Allows("chem") || culture.Allows("phys"))
            {
                int len = 0;
                List<string> readings = new();
                List<string?> doms = new();
                if (culture.Allows("chem")) len = ChemFormula.Scan(src, i, out readings, out doms);
                if (len == 0 && culture.Allows("phys") && PhysChem.ScanParticle(src, i, out var particle) is var pl && pl > 0)
                {
                    len = pl;
                    readings = new List<string> { particle };
                    doms = new List<string?> { "phys" };
                }
                // lecture chimique = point de choix (lecture littérale = lexing ordinaire)
                if (len > 0 && !(litActive && TakeLiteral(i | ChemKey)))
                {
                    Push(readings.Count > 1 ? new Token { Kind = "atom", Syms = readings, Doms = doms } : new Token { Kind = "atom", Sym = readings[0], Doms = doms });
                    i += len;
                    continue;
                }
            }

            if (c == '(') { Push(new Token { Kind = "lparen" }); i++; continue; }
            if (c == ')') { Push(new Token { Kind = "rparen" }); i++; continue; }
            if (c == '[' || c == ']') { Push(new Token { Kind = "bracket", Sym = c.ToString(), Opens = !EndsOperand(Last()) }); brk++; i++; continue; }
            if (c == '{') { Push(new Token { Kind = "lbrace" }); brc++; i++; continue; }
            if (c == '}') { Push(new Token { Kind = "rbrace" }); brc--; i++; continue; }
            if (c == '|') { bool norm = Ch(i + 1) == '|'; Push(new Token { Kind = "bar", Sym = norm ? "norm" : "abs" }); i += norm ? 2 : 1; continue; }
            if (Vocabulary.Sep.TryGetValue(c, out var rank)) { Push(new Token { Kind = "sep", Sym = c.ToString(), Rank = rank }); i++; continue; }

            // raccourcis grecs « @ » (ADR 2026-06-15) : @ + lettre(s) → atome grec.
            // Lettre SEULE = raccourci (alias case-insensible) ; la CASSE tapée
            // choisit min/MAJ : @d→δ, @D→Δ, @t→[θ,τ], @T→Θ, @P→[Π,Φ,Ψ]. Lettre
            // sans capitale grecque distincte (@A, @E…) ou nom complet (@theta,
            // @Delta) → Word (qui gère la casse). @ sans lettre derrière reste
            // une erreur (chute vers le match symbole).
            if (c == '@' && IsAlpha(Ch(i + 1)))
            {
                int at0 = i; i++;
                var gb = new System.Text.StringBuilder();
                while (i < src.Length && IsAlpha(src[i])) gb.Append(src[i++]);
                string gr = gb.ToString();
                bool gsp = Spaced(at0 - 1, i);
                if (gr.Length == 1)
                {
                    bool up = IsUpper(gr[0]);
                    string low = "@" + char.ToLowerInvariant(gr[0]);
                    string key = culture.Canon(low);
                    if (key != low)
                    {
                        var ve = Vocabulary.Vocab[key];
                        if (ve.Alts != null)
                        {
                            var alts = up ? ve.AltsUpper : ve.Alts;
                            if (alts != null) { Push(new Token { Kind = "atom", Syms = alts }); continue; }
                        }
                        else if (!up || ve.Upper != ve.Lower)
                        {
                            Push(new Token { Kind = "atom", Sym = up ? ve.Upper : ve.Lower });
                            continue;
                        }
                    }
                }
                wstart = -1;
                Word(gr, gsp);   // nom complet (@theta, @Delta) ou repli lettre latine (@A)
                continue;
            }

            // unité COMPOSÉE juste après un nombre (5 m/s)
            var pv = Last();
            if (pv is { Num: true } && culture.Allows("unit"))
            {
                string best = "";
                foreach (var k in Units.Compound.Keys)
                    if (k.Length > best.Length && StartsWithAt(k, i)) best = k;
                if (best.Length > 0) { Push(new Token { Kind = "atom", Sym = Units.Compound[best], UnitWord = true, Doms = UnitDom }); i += best.Length; continue; }
            }

            if (IsAlpha(c)) // run de lettres
            {
                int st = i; var sb = new System.Text.StringBuilder();
                while (i < src.Length && IsAlpha(src[i])) sb.Append(src[i++]);
                string s = sb.ToString();
                bool sp = Spaced(st - 1, i);
                // mode physique-chimie : grandeur usuelle indicée en lettres (Ec → E_c)
                if (culture.Allows("phys") && PhysChem.TryQuantity(s, out var qty))
                {
                    Push(new Token { Kind = "atom", Sym = qty, Doms = PhysDom });
                    continue;
                }
                // raccourcis dots « v... » / « d... » / « c... » (et formes
                // autocorrigées « v… ») : le mot absorbe les points qui
                // suivent si l'ALIAS « mot... » existe (table aliasGeneric,
                // résolue via Canon — pas un mot, d'où le lookahead). Repli
                // minuscule pour l'autocapitalisation Word (« V... »).
                int dotsLen = StartsWithAt("...", i) ? 3 : Ch(i) == '…' ? 1 : 0;
                if (dotsLen > 0
                    && (Vocabulary.Vocab.TryGetValue(culture.Canon(s + "..."), out var dotsV)
                        || Vocabulary.Vocab.TryGetValue(culture.Canon(s.ToLowerInvariant() + "..."), out dotsV))
                    && dotsV.Shape == "atom")
                {
                    Push(new Token { Kind = "atom", Sym = dotsV.Lower });
                    i += dotsLen;
                    continue;
                }
                // canonicaliser AUSSI ici : « existe » contient « xi » (ξ,
                // Splittable) et ne survit au découpage que si l'alias le
                // rend « connu » dans la culture courante.
                // un mot-unité seul ne compte pas comme « connu » quand les unités
                // sont désactivées : « mol » se découpe alors comme un mot inconnu
                bool InVocab(string key) => Vocabulary.Vocab.TryGetValue(key, out var e)
                    && (culture.Allows("unit") || !(e.UnitWord && e.Shape == null));
                bool known = InVocab(culture.Canon(s))
                    || (Vocabulary.Vocab.TryGetValue(s.ToLowerInvariant(), out var lv) && lv.Shape == "atom")
                    || (s.Length >= 2 && InVocab(culture.Canon(s.ToLowerInvariant())));
                if (!known)
                {
                    var pieces = Decompose(s);
                    bool anySplit = pieces.Count >= 2 && pieces.Exists(p => Vocabulary.IsSplittable(p));
                    if (anySplit)
                    {
                        runsOut?.Add(st);
                        if (choices?.Invoke(st) ?? true)
                        {
                            // morceaux d'un découpage du moteur : pas de lecture littérale
                            // (le littéral porte sur ce qui a été TAPÉ = le flux non découpé)
                            wstart = -1;
                            for (int k = 0; k < pieces.Count; k++) Word(pieces[k], k == 0 && sp);
                            continue;
                        }
                    }
                }
                wstart = st;
                Word(s, sp);
                continue;
            }

            if (IsDigit(c)) // run de chiffres
            {
                var sb = new System.Text.StringBuilder();
                while (i < src.Length && IsDigit(src[i])) sb.Append(src[i++]);
                bool integer = true;
                if (Array.IndexOf(culture.DecimalsIn, Ch(i)) >= 0
                    && !(Ch(i) == ',' && brc > 0) && IsDigit(Ch(i + 1)))
                {
                    integer = false;
                    i++; sb.Append(culture.DecimalTex);
                    while (i < src.Length && IsDigit(src[i])) sb.Append(src[i++]);
                }
                string num = sb.ToString();
                // « 2,5×103 » : 103 se lit AUSSI 10³ (notation scientifique sans
                // exposant). Le nombre reste la 1re lecture : c'est un vrai nombre.
                if (num.Length >= 3 && num.StartsWith("10") && num[2] != '0'
                    && integer && SciLead(toks.Count))
                    Push(new Token { Kind = "atom", Syms = new List<string> { num, "10^{" + num.Substring(2) + "}" }, Num = true });
                else
                    Push(new Token { Kind = "atom", Sym = num, Num = true });
                continue;
            }

            // opérateur infixe / postfixe / symbole-atome : PLUS-LONG-MATCH (3, 2 puis 1)
            bool matched = false;
            foreach (int len in new[] { 3, 2, 1 })
            {
                if (i + len > src.Length) continue;
                string op = src.Substring(i, len);
                if (!Vocabulary.Vocab.TryGetValue(op, out var v)
                    || (v.Shape != "infix" && v.Shape != "postfix" && v.Shape != "atom" && v.Shape != "prefix")) continue;
                // symbole-atome (« ... » 3 chars, « … » autocorrigé par Word →
                // \ldots) : poussé comme un mot-atome, Sym = LaTeX du Lit.
                if (v.Shape == "atom") { Push(new Token { Kind = "atom", Sym = v.Lower }); i += len; matched = true; break; }
                if (v.Shape == "postfix") { Push(new Token { Kind = "postfix", Sym = op }); i += len; matched = true; break; }
                // symbole-préfixe (« √ ») : comme un mot-préfixe (sqrt).
                if (v.Shape == "prefix") { Push(new Token { Kind = "prefix", Sym = op, Spaced = Spaced(i - 1, i + len) }); i += len; matched = true; break; }

                var prev = Last();
                bool binaryPos = EndsOperand(prev);
                char after = Ch(i + len);
                bool detachedR = IsSpace(after) || ")],;".IndexOf(after) >= 0;
                if (len == 1 && v.PostSign != null && binaryPos && !sawSpace && detachedR)
                {
                    Push(new Token { Kind = "infix", Sym = Vocabulary.Role["sup"], Sticky = true, SignSup = true });
                    Push(new Token { Kind = "atom", Sym = v.PostSign });
                }
                else if (len == 1 && v.Unary != null && !binaryPos)
                    Push(new Token { Kind = "prefix", Sym = v.Unary, Spaced = Spaced(i - 1, i + 1) });
                else if (v.Alts != null)
                    Push(new Token { Kind = "infix", Syms = v.Alts, Spaced = Spaced(i - 1, i + len) });
                else if (v.SciAlt != null && SciContext(i + len))
                    Push(new Token { Kind = "infix", Syms = new List<string> { v.SciAlt, op }, Spaced = Spaced(i - 1, i + len) });
                else
                    Push(new Token { Kind = "infix", Sym = op, Spaced = Spaced(i - 1, i + len) });
                i += len; matched = true; break;
            }
            if (matched) continue;
            throw new Exception("caractère inattendu: " + c);
        }

        // saisie en cours : fermer VIRTUELLEMENT les ( non fermées
        int depth = 0;
        foreach (var t in toks) depth += t.Kind == "lparen" ? 1 : t.Kind == "rparen" ? -1 : 0;
        while (depth-- > 0) toks.Add(new Token { Kind = "rparen", SpaceBefore = false, Virtual = true });
        if (brk % 2 == 1) toks.Add(new Token { Kind = "bracket", Sym = "]", SpaceBefore = false, Virtual = true });

        return Juxtapose(toks, culture.Allows("phys"));
    }

    // Contenu d'un groupe indice/exposant exact → meilleure lecture du moteur
    // (marqueurs internes retirés) ; illisible → texte brut, vide → "".
    private static string ScriptGroupLatex(string inner, EngineCulture culture)
    {
        var sb = new System.Text.StringBuilder();
        foreach (char ch in inner) if (!ScriptMarkers.IsMarker(ch)) sb.Append(ch);
        string text = sb.ToString().Trim();
        if (text.Length == 0) return "";
        try
        {
            var r = ForestEngine.Analyze(text, culture);
            if (r.Decision != "erreur" && r.Ranked.Count > 0) return r.Ranked[0].Latex;
        }
        catch { }
        return text;
    }

    private static string? Cat(Token? t)
    {
        if (t == null) return null;
        if (t.Kind == "atom")
        {
            if (t.UnitWord) return "unit";
            bool allDigits = t.Sym != null && t.Sym.Length > 0;
            if (allDigits) foreach (var ch in t.Sym!) if (!IsDigit(ch)) { allDigits = false; break; }
            return t.Num || allDigits ? "num" : "name";
        }
        return t.Kind switch
        {
            "lparen" => "open",
            "rparen" => "close",
            "postfix" => "post",
            "prefix" or "nary" => "func",
            _ => "op",
        };
    }

    private static List<Token> Juxtapose(List<Token> toks, bool physChem)
    {
        var scriptOrder = physChem ? new PhysChem.ScriptOrder(toks) : null;
        var outp = new List<Token>();
        for (int i = 0; i < toks.Count; i++)
        {
            var L = toks[i];
            var R = i + 1 < toks.Count ? toks[i + 1] : null;
            outp.Add(L);
            if (R == null) continue;

            var lc = Cat(L); var rc = Cat(R);
            JoinRule? rule = null;
            foreach (var r in Join)
                if (Array.IndexOf(r.Left, lc) >= 0 && Array.IndexOf(r.Right, rc) >= 0) { rule = r; break; }
            if (rule == null || (R.SpaceBefore && !rule.CrossSpace)) continue;

            var syms = new List<string>();
            foreach (var role in rule.Roles) if (Vocabulary.Role.TryGetValue(role, out var sym)) syms.Add(sym);
            if (syms.Count == 0) continue;
            // mode physique-chimie : indice et puissance, ordonnés (v0 → v₀ puis v⁰)
            var ordered = rule.PhysChemAlt ? scriptOrder?.For(toks, i, lc == "unit") : null;
            bool ranked = ordered != null;
            if (ranked) syms = ordered!;

            var t = new Token { Kind = "infix", Spaced = rule.CrossSpace && R.SpaceBefore };
            if (syms.Count > 1) t.Syms = syms; else t.Sym = syms[0];
            if (Array.IndexOf(rule.Roles, "implicit") >= 0 || Array.IndexOf(rule.Roles, "apply") >= 0) t.Implicit = true;
            if (rule.Sticky) t.Sticky = true;
            if (ranked) t.Ranked = true;
            outp.Add(t);
        }
        MarkPointOpens(outp);
        return outp;
    }

    // « ( » collée à une lettre MAJUSCULE seule (via la jonction implicite) : ouvre peut-être
    // des coordonnées de point B(1;18). Marqué ici car la segmentation coupe à la jonction
    // et le parseur ne voit plus la lettre. ADR 2026-11-03-Feat-semicolon-points-and-sets.
    private static void MarkPointOpens(List<Token> toks)
    {
        for (int k = 2; k < toks.Count; k++)
        {
            var p = toks[k]; var j = toks[k - 1]; var a = toks[k - 2];
            if (p.Kind == "lparen" && !p.SpaceBefore && j.Kind == "infix" && j.Implicit && a.TypedUpperLetter)
                p.PointOpen = true;
        }
    }

    private static int PopCount(int m) { int c = 0; while (m != 0) { c += m & 1; m >>= 1; } return c; }

    // NIVEAU 2 — lexAll : tous les flux (run entier OU découpé), tagués du nb de découpes.
    public static List<(List<Token> Toks, int Splits)> LexAll(string src, EngineCulture culture)
    {
        var runs = new List<int>();
        var whole = Lex(src, culture, _ => false, runs);
        int n = runs.Count;
        if (n == 0) return new() { (whole, 0) };
        if (n > SplitCap) return new() { (Lex(src, culture, _ => true), n), (whole, 0) };
        var outp = new List<(List<Token>, int)>();
        for (int m = 0; m < (1 << n); m++)
        {
            int mm = m;
            outp.Add((Lex(src, culture, st => (mm & (1 << runs.IndexOf(st))) != 0), PopCount(mm)));
        }
        return outp;
    }

    // NIVEAU 3 — flux de découpe × lectures littérales : chaque point de choix (mot du
    // vocabulaire, formule chimique) donne un flux où il est lu tel quel, tagué du nombre de
    // lectures littérales (coût côté moteur). ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
    public static List<(List<Token> Toks, int Splits, int Lits)> LexStreams(string src, EngineCulture culture)
    {
        var outp = new List<(List<Token>, int, int)>();
        foreach (var (t, s) in LexAll(src, culture)) outp.Add((t, s, 0));
        var runs = new List<int>();
        Lex(src, culture, _ => false, runs);
        int n = runs.Count;
        // masques de découpe rejoués, comme LexAll : null = aucune, -1 = toutes
        var masks = new List<int?>();
        if (n == 0) masks.Add(null);
        else if (n > SplitCap) { masks.Add(-1); masks.Add(null); }
        else for (int m = 0; m < (1 << n); m++) masks.Add(m);
        foreach (var sm in masks)
        {
            Func<int, bool> f = sm switch
            {
                null => _ => false,
                -1 => _ => true,
                int m => st => runs.IndexOf(st) is var b && b >= 0 && (m & (1 << b)) != 0,
            };
            int splits = sm switch { null => 0, -1 => n, int m => PopCount(m) };
            var lits = new List<int>();
            Lex(src, culture, f, null, _ => false, lits);
            lits = lits.Distinct().ToList();
            int nl = lits.Count;
            if (nl == 0 || nl > LitCap) continue;
            for (int lm = 1; lm < (1 << nl); lm++)
            {
                int mm = lm;
                outp.Add((Lex(src, culture, f, null, k => lits.IndexOf(k) is var b && b >= 0 && (mm & (1 << b)) != 0), splits, PopCount(mm)));
            }
        }
        return outp;
    }
}
