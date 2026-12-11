// Port de AutocorrectNormalizer.cs (add-in Windows) : ce que Word substitue
// pendant la frappe (tirets, guillemets typographiques, primes, caractères de
// contrôle) revient à l'ASCII que le moteur attend, et les lettres accentuées
// sont repliées (« intégrale » → « integrale »). UN caractère pour UN : les
// positions restent valables. × et ÷ ne sont pas touchés (opérateurs du
// moteur) ; l'espace insécable non plus (traitée par le lexer).

import Foundation

enum Normalizer {
    static func normalize(_ s: String) -> String {
        var out = String.UnicodeScalarView()
        for c in s.unicodeScalars {
            switch c {
            case "–", "—", "−": out.append("-")
            case "‘", "’", "‚", "′": out.append("'")
            case "“", "”", "„", "″": out.append("\"")
            case "\u{07}", "\u{08}", "\u{0B}", "\u{0C}": out.append(" ")
            default: out.append(fold(c))
            }
        }
        return String(out)
    }

    private static let folds: [Character: Character] = {
        var m: [Character: Character] = [:]
        for (letters, to) in [("àáâãäå", "a"), ("èéêë", "e"), ("ìíîï", "i"), ("òóôõö", "o"), ("ùúûü", "u"),
                              ("ç", "c"), ("ñ", "n"), ("ýÿ", "y"), ("ÀÁÂÃÄÅ", "A"), ("ÈÉÊË", "E"),
                              ("ÌÍÎÏ", "I"), ("ÒÓÔÕÖ", "O"), ("ÙÚÛÜ", "U"), ("Ç", "C"), ("Ñ", "N"), ("Ý", "Y")] {
            for l in letters { m[l] = Character(to) }
        }
        return m
    }()

    private static func fold(_ c: Unicode.Scalar) -> Unicode.Scalar {
        guard let f = folds[Character(c)] else { return c }
        return f.unicodeScalars.first!
    }
}
