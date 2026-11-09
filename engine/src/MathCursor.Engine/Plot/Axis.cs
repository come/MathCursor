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
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;

namespace MathCursor.Engine.Plot;

/// <summary>Graduations d'un axe : standard (1, 2, 5 × 10ⁿ), multiples de π,
/// logarithmique, ou pas choisi par l'utilisateur.</summary>
public enum AxisScale { Linear, Pi, Log, Step }

/// <summary>Une graduation, en coordonnée mathématique. <see cref="Label"/> null =
/// graduation secondaire (grille seulement, ex. 2…9 entre deux puissances de 10).</summary>
public readonly struct AxisTick
{
    public double Value { get; }
    public string? Label { get; }
    public bool Major => Label != null;
    public AxisTick(double value, string? label) { Value = value; Label = label; }
}

// Graduations et étiquettes par échelle, transformation log, lecture des bornes
// (« 2pi », « -pi/2 »). PUR. ADR 2026-11-09-Feat-curve-axis-scales.
public static class Axis
{
    /// <summary>Coordonnée « visuelle » (linéaire à l'écran) : log₁₀ en échelle log
    /// (NaN si ≤ 0), identité sinon.</summary>
    public static double Forward(AxisScale s, double v) =>
        s == AxisScale.Log ? (v > 0 ? Math.Log10(v) : double.NaN) : v;

    public static double Inverse(AxisScale s, double u) => s == AxisScale.Log ? Math.Pow(10, u) : u;

    /// <summary>Graduations dans [min ; max]. <paramref name="step"/> ne sert qu'en
    /// <see cref="AxisScale.Step"/> (absent, ≤ 0 ou trop fin : repli standard).</summary>
    public static IReadOnlyList<AxisTick> Ticks(AxisScale scale, double min, double max, double? step = null, int maxTicks = 10)
    {
        if (!(max > min)) return Array.Empty<AxisTick>();
        switch (scale)
        {
            case AxisScale.Pi:
                return Multiples(min, max, PiStep(max - min, maxTicks), pi: true);
            case AxisScale.Step when step is double s && s > 0 && (max - min) / s <= 100:
                return Multiples(min, max, s, pi: PiFraction(s) != null);
            case AxisScale.Log:
                return LogTicks(min, max, maxTicks);
            default:
                return Sampler.Ticks(min, max, maxTicks).Select(t => new AxisTick(t, Format(t))).ToList();
        }
    }

    // π/4 seulement sur un intervalle court ; puis π/2, π, 2π, 5π, 10π…
    private static double PiStep(double span, int maxTicks)
    {
        int limit = Math.Max(2, maxTicks - 2);
        if (span / (Math.PI / 4) <= limit - 2) return Math.PI / 4;
        if (span / (Math.PI / 2) <= limit) return Math.PI / 2;
        for (double mag = 1; ; mag *= 10)
            foreach (var k in new[] { 1, 2, 5 })
                if (span / (k * mag * Math.PI) <= limit) return k * mag * Math.PI;
    }

    private static IReadOnlyList<AxisTick> Multiples(double min, double max, double step, bool pi)
    {
        double eps = 1e-9 * (max - min);
        var ticks = new List<AxisTick>();
        for (long k = (long)Math.Ceiling((min - eps) / step); k * step <= max + eps; k++)
        {
            double t = k == 0 ? 0 : k * step;
            ticks.Add(new AxisTick(t, pi ? (PiFraction(t) ?? Format(t)) : Format(t)));
        }
        return ticks;
    }

    // Puissances de 10 étiquetées (une sur deux, trois… si beaucoup de décades) ;
    // 2…9 × 10ⁿ en secondaires. Intervalle sans deux puissances de 10 : tout étiqueté.
    private static IReadOnlyList<AxisTick> LogTicks(double min, double max, int maxTicks)
    {
        if (!(min > 0)) return Array.Empty<AxisTick>();
        double eps = 1e-9;
        int a = (int)Math.Floor(Math.Log10(min) + eps), b = (int)Math.Ceiling(Math.Log10(max) - eps);
        int every = Math.Max(1, (int)Math.Ceiling((b - a) / (double)Math.Max(1, maxTicks - 1)));
        var ticks = new List<(double V, bool Major)>();
        for (int k = a; k <= b; k++)
        {
            double p = Math.Pow(10, k);
            if (In(p)) ticks.Add((p, k % every == 0));
            if (every == 1 && k < b)
                for (int m = 2; m <= 9; m++)
                    if (In(m * p)) ticks.Add((m * p, false));
        }
        bool labelAll = ticks.Count(t => t.Major) < 2;
        return ticks.OrderBy(t => t.V)
            .Select(t => new AxisTick(t.V, t.Major || labelAll ? LogLabel(t.V) : null)).ToList();

        bool In(double v) => v >= min * (1 - eps) && v <= max * (1 + eps);
    }

    private static string LogLabel(double v)
    {
        int k = (int)Math.Round(Math.Log10(v));
        if (Math.Abs(v - Math.Pow(10, k)) > 1e-9 * v || Math.Abs(k) <= 4) return Format(v);
        const string sup = "⁰¹²³⁴⁵⁶⁷⁸⁹";
        var e = Math.Abs(k).ToString(CultureInfo.InvariantCulture).Select(c => sup[c - '0']);
        return "10" + (k < 0 ? "⁻" : "") + string.Concat(e);
    }

    /// <summary>Nombre à la française (virgule décimale, signe moins typographique) ;
    /// avec <paramref name="preferPi"/>, un multiple simple de π s'écrit « 3π/4 ».</summary>
    public static string Format(double v, bool preferPi = false)
    {
        if (preferPi && PiFraction(v) is string p) return p;
        var s = Math.Round(v, 6).ToString("0.######", CultureInfo.InvariantCulture).Replace('.', ',');
        if (s == "-0") s = "0";
        return s.StartsWith("-") ? "−" + s.Substring(1) : s;
    }

    /// <summary>« π/2 », « −3π/4 », « 2π », « 0 » si <paramref name="v"/> est un multiple
    /// de π à petit dénominateur (≤ 12), sinon null.</summary>
    public static string? PiFraction(double v)
    {
        if (v == 0) return "0";
        double r = v / Math.PI;
        for (int q = 1; q <= 12; q++)
        {
            double pq = r * q, p = Math.Round(pq);
            if (p == 0 || Math.Abs(pq - p) > 1e-6 * Math.Max(1, Math.Abs(pq))) continue;
            long n = (long)Math.Abs(p);
            return (p < 0 ? "−" : "") + (n == 1 ? "" : n.ToString(CultureInfo.InvariantCulture)) + "π"
                + (q == 1 ? "" : "/" + q.ToString(CultureInfo.InvariantCulture));
        }
        return null;
    }

    private static readonly Regex PiExpr = new Regex(
        @"^([+-]?)(\d+(?:\.\d*)?|\.\d+)?\*?(pi)?(?:/(\d+(?:\.\d*)?))?$", RegexOptions.CultureInvariant);

    /// <summary>Borne ou pas tapé : « −2,5 », « 1e3 », « 2pi », « -pi/2 », « 3π/4 », « 1/3 ».
    /// Faux si vide ou illisible.</summary>
    public static bool TryParseValue(string? text, out double value)
    {
        value = 0;
        var s = (text ?? "").Trim().Replace('−', '-').Replace(',', '.').Replace(" ", "").Replace("π", "pi").ToLowerInvariant();
        if (s.Length == 0) return false;
        if (double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out value)) return true;
        var m = PiExpr.Match(s);
        bool hasCoef = m.Groups[2].Success, hasPi = m.Groups[3].Success;
        if (!m.Success || !(hasCoef || hasPi)) return false;
        double v = hasCoef ? double.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) : 1;
        if (hasPi) v *= Math.PI;
        if (m.Groups[4].Success)
        {
            double d = double.Parse(m.Groups[4].Value, CultureInfo.InvariantCulture);
            if (d == 0) return false;
            v /= d;
        }
        value = m.Groups[1].Value == "-" ? -v : v;
        return true;
    }
}
