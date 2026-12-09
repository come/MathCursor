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
using MathCursor.Engine;
using Xunit;

namespace MathCursor.Engine.Tests;

// Étiquettes de domaine (ADR 2026-11-26-Feat-reading-domain-tags) : correspondance
// options → domaines et filtre des mélanges interdits, sur des nœuds construits à la main.
public sealed class DomainTests
{
    private static Node Atom(string sym, string? dom = null) => new() { Type = "atom", Sym = sym, Dom = dom };
    private static Node Prefix(string sym, Node arg) => new() { Type = "prefix", Sym = sym, Parts = new List<Node> { arg } };

    [Fact]
    public void Allows_MapsOptionsToDomains()
    {
        var fr = EngineCulture.Fr;
        Assert.False(fr.Allows("chem"));
        Assert.False(fr.Allows("phys"));
        Assert.True(fr.Allows("unit"));
        Assert.True(fr.Allows("vector"));
        Assert.False(fr.WithUnits(false).Allows("unit"));

        var pc = fr.WithPhysChem(true).WithUnits(false);
        Assert.True(pc.Allows("chem"));
        Assert.True(pc.Allows("phys"));
        Assert.False(pc.Allows("unit")); // case Unités indépendante (ADR 2026-12-09)
    }

    [Fact]
    public void Domain_OfAtomComesFromReading_OfOperatorFromVocabulary()
    {
        Assert.Equal("chem", Domains.Of(Atom("\\mathrm{B}", "chem")));
        Assert.Null(Domains.Of(Atom("x")));
        Assert.Equal("vector", Domains.Of(Prefix("vec", Atom("u"))));
        Assert.Equal("complex", Domains.Of(Prefix("bar", Atom("z"))));
    }

    [Fact]
    public void Accepts_RejectsChemistryUnderDecoration()
    {
        var pc = EngineCulture.Fr.WithPhysChem(true);
        Assert.False(Domains.Accepts(Prefix("vec", Atom("\\mathrm{B}\\mathrm{C}", "chem")), pc));
        Assert.False(Domains.Accepts(Prefix("bar", Atom("\\mathrm{B}\\mathrm{C}", "chem")), pc));
        Assert.True(Domains.Accepts(Prefix("vec", Atom("BC")), pc));
        Assert.True(Domains.Accepts(Atom("\\mathrm{B}\\mathrm{C}", "chem"), pc));
    }

    [Fact]
    public void Accepts_RejectsInactiveDomain()
    {
        Assert.False(Domains.Accepts(Atom("\\mathrm{H}_{2}\\mathrm{O}", "chem"), EngineCulture.Fr));
        Assert.True(Domains.Accepts(Atom("\\mathrm{H}_{2}\\mathrm{O}", "chem"), EngineCulture.Fr.WithPhysChem(true)));
    }
}
