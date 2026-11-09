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
using System.Linq;
using MathCursor.Engine;
using MathCursor.Engine.Plot;
using Xunit;

namespace MathCursor.Engine.Tests;

// Graduations par axe : standard / π / log / pas. ADR 2026-11-09-Feat-curve-axis-scales.
public sealed class AxisTests
{
    private static string Labels(AxisScale s, double min, double max, double? step = null, int maxTicks = 10) =>
        string.Join(" ", Axis.Ticks(s, min, max, step, maxTicks).Where(t => t.Major).Select(t => t.Label));

    [Fact]
    public void Linear_matches_the_historical_ticks() =>
        Assert.Equal("0 1 2 3 4 5 6", Labels(AxisScale.Linear, 0, 2 * Math.PI));

    [Theory]
    [InlineData(0, 2 * Math.PI, 10, "0 π/2 π 3π/2 2π")]
    [InlineData(-Math.PI, Math.PI, 10, "−π −π/2 0 π/2 π")]
    [InlineData(0, Math.PI, 10, "0 π/4 π/2 3π/4 π")]
    [InlineData(-2 * Math.PI, 2 * Math.PI, 10, "−2π −3π/2 −π −π/2 0 π/2 π 3π/2 2π")]
    [InlineData(-10, 10, 10, "−3π −2π −π 0 π 2π 3π")]
    [InlineData(-1.2, 1.2, 8, "−π/4 0 π/4")]
    public void Pi_ticks_pick_a_readable_step(double min, double max, int maxTicks, string expected) =>
        Assert.Equal(expected, Labels(AxisScale.Pi, min, max, maxTicks: maxTicks));

    [Fact]
    public void Custom_step_decimal() =>
        Assert.Equal("−1 −0,75 −0,5 −0,25 0 0,25 0,5 0,75 1", Labels(AxisScale.Step, -1, 1, 0.25));

    [Fact]
    public void Custom_step_multiple_of_pi_is_labelled_with_pi() =>
        Assert.Equal("0 π/3 2π/3 π", Labels(AxisScale.Step, 0, Math.PI, Math.PI / 3));

    [Theory]
    [InlineData(null)]
    [InlineData(0.0)]
    [InlineData(-1.0)]
    [InlineData(0.001)]      // 2 000 graduations : repli standard
    public void Invalid_step_falls_back_to_standard(double? step) =>
        Assert.Equal(Labels(AxisScale.Linear, -1, 1), Labels(AxisScale.Step, -1, 1, step));

    [Fact]
    public void Log_ticks_label_powers_of_ten_with_minor_ticks_between()
    {
        var ticks = Axis.Ticks(AxisScale.Log, 0.1, 100);
        Assert.Equal("0,1 1 10 100", string.Join(" ", ticks.Where(t => t.Major).Select(t => t.Label)));
        Assert.Contains(ticks, t => !t.Major && Math.Abs(t.Value - 20) < 1e-9);
        Assert.Equal(ticks.Count, ticks.Select(t => t.Value).Distinct().Count());
    }

    [Fact]
    public void Log_ticks_thin_out_over_many_decades()
    {
        var major = Axis.Ticks(AxisScale.Log, 1e-6, 1e12).Where(t => t.Major).ToList();
        Assert.InRange(major.Count, 2, 10);
        Assert.Contains(major, t => t.Label == "10¹²");
        Assert.Contains(major, t => t.Label == "10⁻⁶");
    }

    [Fact]
    public void Log_range_inside_one_decade_labels_the_minor_ticks() =>
        Assert.Equal("2 3 4 5 6 7 8", Labels(AxisScale.Log, 2, 8));

    [Fact]
    public void Log_with_non_positive_bound_has_no_tick() =>
        Assert.Empty(Axis.Ticks(AxisScale.Log, 0, 10));

    [Theory]
    [InlineData("2pi", 2 * Math.PI)]
    [InlineData("-pi/2", -Math.PI / 2)]
    [InlineData("−3π/4", -3 * Math.PI / 4)]
    [InlineData("pi", Math.PI)]
    [InlineData("2*pi", 2 * Math.PI)]
    [InlineData("1/3", 1.0 / 3)]
    [InlineData("-2,5", -2.5)]
    [InlineData("1e3", 1000)]
    [InlineData(" 0.25 ", 0.25)]
    public void Bounds_accept_pi_expressions(string text, double expected)
    {
        Assert.True(Axis.TryParseValue(text, out var v));
        Assert.Equal(expected, v, 9);
    }

    [Theory]
    [InlineData("")]
    [InlineData("abc")]
    [InlineData("pi/0")]
    [InlineData("-")]
    public void Unreadable_bounds_are_rejected(string text) =>
        Assert.False(Axis.TryParseValue(text, out _));

    [Theory]
    [InlineData(2 * Math.PI, "2π")]
    [InlineData(-Math.PI / 2, "−π/2")]
    [InlineData(1.5, "1,5")]
    [InlineData(0, "0")]
    public void Format_prefers_pi_when_exact(double v, string expected) =>
        Assert.Equal(expected, Axis.Format(v, preferPi: true));

    [Fact]
    public void Log_y_sampling_turns_an_exponential_into_a_straight_line()
    {
        Assert.True(ForestEngine.TryCompileFunction("e^x", out var f, out _));
        var lines = Sampler.Sample(f!, new PlotWindow(0, 5, 0.1, 1000), AxisScale.Linear, AxisScale.Log);
        var pts = Assert.Single(lines);
        foreach (var p in pts) Assert.Equal(Math.Exp(p.X), p.Y, 6);
    }

    [Fact]
    public void Log_y_cuts_where_the_function_is_not_positive()
    {
        Assert.True(ForestEngine.TryCompileFunction("x", out var f, out _));
        var lines = Sampler.Sample(f!, new PlotWindow(-5, 5, 0.01, 10), AxisScale.Linear, AxisScale.Log);
        Assert.All(lines.SelectMany(l => l), p => Assert.True(p.X > 0 && p.Y > 0));
    }

    [Fact]
    public void Log_x_sampling_is_dense_near_the_small_values()
    {
        Assert.True(ForestEngine.TryCompileFunction("ln x", out var f, out _));
        var pts = Sampler.Sample(f!, new PlotWindow(0.01, 100, -5, 5), AxisScale.Log, AxisScale.Linear).SelectMany(l => l).ToList();
        Assert.True(pts.Count(p => p.X < 1) >= pts.Count / 3);
    }

    [Fact]
    public void Auto_y_on_log_axis_snaps_to_powers_of_ten()
    {
        Assert.True(ForestEngine.TryCompileFunction("e^x", out var f, out _));
        var (lo, hi) = Sampler.AutoY(new[] { f! }, 0, 5, AxisScale.Linear, AxisScale.Log);
        Assert.Equal(1, lo, 9);
        Assert.Equal(1000, hi, 9);
    }
}
