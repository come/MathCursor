// Moteur MathCursor via rust/mc-ffi (protocole ligne de mc_engine::service).

import Foundation

struct Candidate {
    let latex: String
}

struct ZoneResult {
    /// Bornes de la zone dans le texte envoyé, en unités UTF-16.
    let start: Int
    let end: Int
    let decision: String
    let ranked: [Candidate]
}

enum Engine {
    static var culture = "fr"

    static func handle(_ request: String) -> [String: Any]? {
        guard let raw = request.withCString({ mc_handle_line($0) }) else { return nil }
        defer { mc_free_string(raw) }
        let data = Data(bytes: raw, count: strlen(raw))
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    /// Zone de Ctrl+Espace autour du caret (verbe TRIGGER).
    static func trigger(text: String, caret: Int) -> ZoneResult? {
        zoneVerb("TRIGGER", ["text": text, "caret": caret, "omath": [Any]()])
    }

    /// Lecture d'une zone NER (verbe AUTO), offsets UTF-16.
    static func auto(text: String, caret: Int, zone: (Int, Int), exact: Bool = false) -> ZoneResult? {
        zoneVerb("AUTO", ["text": text, "caret": caret, "zone": [zone.0, zone.1], "omath": [Any](), "exact": exact])
    }

    /// Lecture d'une sténo entière (protocole « <culture>\t<src> »).
    static func analyze(_ src: String) -> (decision: String, ranked: [Candidate])? {
        guard let r = handle("\(culture)\t\(src)") else { return nil }
        let ranked = (r["ranked"] as? [[String: Any]] ?? []).compactMap { c in
            (c["latex"] as? String).map(Candidate.init(latex:))
        }
        let d = r["decision"] as? String ?? "erreur"
        return d == "erreur" || ranked.isEmpty ? nil : (d, ranked)
    }

    /// Ligne qui commence par un marqueur de chaîne (= ⟺ ⟹ ≤ approx…), comme
    /// RelationLineDetector.TryDetect de l'add-in Windows (mc_engine::chain).
    struct RelLine { let typed: String; let latex: String; let connector: Bool; let rest: String }
    static func relationLine(_ line: String) -> RelLine? {
        guard let r = handle("RELLINE\t" + line.replacingOccurrences(of: "\t", with: " ")),
              let typed = r["typed"] as? String, let latex = r["latex"] as? String else { return nil }
        return RelLine(typed: typed, latex: latex, connector: r["connector"] as? Bool ?? false,
                       rest: r["rest"] as? String ?? "")
    }

    /// Bloc chaîne `aligned` à partir du LaTeX choisi par ligne (verbe hôte ALIGN,
    /// comme ChainComposer.ComposeChain de l'add-in Windows). `latex` : sans le
    /// marqueur pour une ligne marquée.
    static func alignChain(_ rows: [(steno: String, latex: String)]) -> String? {
        let arr = rows.map { ["steno": $0.steno, "latex": $0.latex] }
        guard let d = try? JSONSerialization.data(withJSONObject: arr), let j = String(data: d, encoding: .utf8),
              let r = handle("ALIGN\t" + j), let l = r["latex"] as? String, !l.isEmpty else { return nil }
        return l
    }

    /// Système `{` (accolade non fermée n'importe où, lignes par `;`) → LaTeX du bloc.
    static func composeSystem(_ line: String) -> String? {
        guard let r = handle("COMPOSE_SYSTEM\t\(culture)\t" + line.replacingOccurrences(of: "\t", with: " ")),
              let l = r["latex"] as? String, !l.isEmpty else { return nil }
        return l
    }

    /// Index UTF-16 d'une accolade `{` non fermée, ou nil.
    static func unclosedBrace(_ text: String) -> Int? {
        guard let r = handle("BRACE\t" + text.replacingOccurrences(of: "\t", with: " ")),
              let p = r["pos"] as? Int, p >= 0 else { return nil }
        return p
    }

    private static func zoneVerb(_ verb: String, _ payload: [String: Any]) -> ZoneResult? {
        guard let json = try? JSONSerialization.data(withJSONObject: payload),
              let body = String(data: json, encoding: .utf8),
              let r = handle("\(verb)\t\(culture)\t\(body)"),
              let start = r["start"] as? Int, start >= 0,
              let end = r["end"] as? Int else { return nil }
        let ranked = (r["ranked"] as? [[String: Any]] ?? []).compactMap { c in
            (c["latex"] as? String).map(Candidate.init(latex:))
        }
        return ZoneResult(start: start, end: end, decision: r["decision"] as? String ?? "erreur", ranked: ranked)
    }
}
