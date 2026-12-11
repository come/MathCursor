// Pont AppleScript vers Word Mac (ADR 2026-12-11-Feat-macos-word-parity-and-scope).
//
// La méthode de saisie ne voit que le texte du paragraphe APRÈS sa dernière
// équation : tout ce qui touche aux équations (voisines, bloc du dessus, liste,
// sortie de zone math) se demande à Word, comme l'add-in Windows le fait par
// son modèle objet.
//
// Source d'une équation MathCursor : variable du document `mc_<empreinte>`
// (JSON sténo / LaTeX / type), empreinte = SHA-1 du texte de l'équation tel que
// Word le donne — l'équivalent de la clé K1 du source-map Windows
// (2026-06-11-Feat-hash-source-map-no-cc). Elle suit le document (copie,
// réouverture) ; une équation retouchée à la main n'est plus reconnue.

import Foundation
import CryptoKit

enum WordBridge {
    /// Un seul script à la fois (fil principal ou lecture de contexte en arrière-plan).
    private static let lock = NSLock()
    /// File des lectures faites pendant la frappe : hors du fil principal, qui doit
    /// rester libre pour Word (il attend la méthode de saisie à chaque touche).
    static let queue = DispatchQueue(label: "mathcursor.word")

    @discardableResult
    static func run(_ src: String) -> NSAppleEventDescriptor? {
        lock.lock(); defer { lock.unlock() }
        var err: NSDictionary?
        // Délai borné : si Word attend lui-même la méthode de saisie (frappe en
        // cours), l'appel échoue vite au lieu de tout figer 60 s.
        let r = NSAppleScript(source: "with timeout of 2 seconds\ntell application id \"com.microsoft.Word\"\n\(src)\nend tell\nend timeout")?.executeAndReturnError(&err)
        if let err = err { log("Word AppleScript: \(err[NSAppleScript.errorNumber] ?? "?") \(err[NSAppleScript.errorMessage] ?? "")"); return nil }
        return r
    }

    /// Chaîne AppleScript littérale.
    static func quote(_ s: String) -> String {
        "\"" + s.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"") + "\""
    }

    static func sourceKey(_ equationText: String) -> String {
        let d = Insecure.SHA1.hash(data: Data(equationText.utf8))
        return "mc_" + d.map { String(format: "%02x", $0) }.joined().prefix(20)
    }

    /// Position du caret (caractères Word).
    static func caret() -> Int? {
        run("return selection start of selection").map { Int($0.int32Value) }
    }

    struct Equation { let start: Int; let end: Int; let text: String }

    // MARK: Sources

    /// Entrée de la map, comme `EquationSource` de l'add-in Windows. Blocs :
    /// lignes jointes par "\n" (sténo complète par ligne, LaTeX SANS le marqueur
    /// des lignes marquées).
    struct Source: Codable { var steno: String; var latex: String; var type: String? }

    static func source(ofText text: String) -> Source? {
        let key = quote(sourceKey(text))
        let v = run("""
        set v to missing value
        try
            set v to variable value of variable \(key) of active document
        end try
        if v is missing value then return ""
        return v
        """)?.stringValue ?? ""
        guard let d = v.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode(Source.self, from: d)
    }

    static func storeSource(_ src: Source, forEquationText text: String) {
        guard let d = try? JSONEncoder().encode(src), let json = String(data: d, encoding: .utf8) else { return }
        let key = quote(sourceKey(text))
        // Une variable absente se lit « missing value » sans erreur (Word Mac) :
        // la créer explicitement.
        run("""
        set d to active document
        set v to missing value
        try
            set v to variable value of variable \(key) of d
        end try
        if v is missing value then
            make new variable at d with properties {name:\(key), variable value:\(quote(json))}
        else
            set variable value of variable \(key) of d to \(quote(json))
        end if
        """)
    }

    // MARK: Contexte de la ligne

    /// Ce qui entoure la ligne en cours de frappe, stable tant qu'on tape dans
    /// cette ligne (lu une fois par ligne) : la dernière équation du paragraphe
    /// avant le caret (le texte vu par l'IME commence juste après) et sa source ;
    /// sinon (ligne seule) la dernière équation du paragraphe du dessus, sa source
    /// et le début de la plage à remplacer pour l'étendre (début du ¶ si rien de
    /// visible ne la précède, sinon son début — `ChainController.ReplaceStart`).
    struct LineContext {
        var left: Equation?
        var leftSource: Source?
        var above: Equation?
        var aboveSource: Source?
        var aboveReplaceStart: Int?
        var alone: Bool { left == nil }
    }

    static func lineContext() -> LineContext? {
        guard let r = run("""
        set s to selection
        set c to selection start of s
        set p to text object of paragraph 1 of s
        set ps to start of content of p
        set leftEq to ""
        repeat with i from 1 to (count of math objects of p)
            set t to text range of math object i of p
            set e to end of content of t
            if e ≤ c + 1 and (start of content of t) < c then set leftEq to (start of content of t as text) & tab & (e as text) & tab & (content of t)
        end repeat
        set aboveEq to ""
        if leftEq is "" and ps > 0 then
            set pp to text object of paragraph 1 of (create range active document start (ps - 1) end (ps - 1))
            set n to count of math objects of pp
            if n > 0 then
                set t to text range of math object n of pp
                set pps to start of content of pp
                set lead to ""
                if (start of content of t) > pps then set lead to content of (create range active document start pps end (start of content of t))
                set aboveEq to (start of content of t as text) & tab & (end of content of t as text) & tab & (pps as text) & tab & lead & tab & (content of t)
            end if
        end if
        return "ok" & linefeed & leftEq & linefeed & aboveEq
        """)?.stringValue, r.hasPrefix("ok") else { return nil }
        let lines = r.components(separatedBy: "\n")
        var ctx = LineContext()
        if lines.count > 1 {
            let f = lines[1].components(separatedBy: "\t")
            if f.count >= 3, let s = Int(f[0]), let e = Int(f[1]) {
                ctx.left = Equation(start: s, end: e, text: f[2...].joined(separator: "\t"))
            }
        }
        if lines.count > 2 {
            let f = lines[2...].joined(separator: "\n").components(separatedBy: "\t")
            if f.count >= 5, let s = Int(f[0]), let e = Int(f[1]), let pps = Int(f[2]) {
                ctx.above = Equation(start: s, end: e, text: f[4...].joined(separator: "\t"))
                let lead = f[3].replacingOccurrences(of: "\u{200B}", with: "").trimmingCharacters(in: .whitespacesAndNewlines)
                ctx.aboveReplaceStart = lead.isEmpty ? pps : s
            }
        }
        ctx.leftSource = ctx.left.flatMap { source(ofText: $0.text) }
        ctx.aboveSource = ctx.above.flatMap { source(ofText: $0.text) }
        return ctx
    }

    /// Équation du paragraphe du caret qui finit (ou commence) à `pos` (± 1).
    static func equation(endingAt pos: Int) -> Equation? { equation(pos, useEnd: true) }
    static func equation(startingAt pos: Int) -> Equation? { equation(pos, useEnd: false) }

    private static func equation(_ pos: Int, useEnd: Bool) -> Equation? {
        let r = run("""
        set p to text object of paragraph 1 of selection
        repeat with i from 1 to (count of math objects of p)
            set t to text range of math object i of p
            set k to \(useEnd ? "end" : "start") of content of t
            if k ≥ \(pos - 1) and k ≤ \(pos + 1) then return (start of content of t as text) & tab & (end of content of t as text) & tab & (content of t)
        end repeat
        return ""
        """)?.stringValue ?? ""
        let f = r.components(separatedBy: "\t")
        guard f.count >= 3, let s = Int(f[0]), let e = Int(f[1]) else { return nil }
        return Equation(start: s, end: e, text: f[2...].joined(separator: "\t"))
    }

    /// Le paragraphe du caret contient-il une équation ?
    static func paragraphHasEquation() -> Bool {
        (run("return (count of math objects of (text object of paragraph 1 of selection)) > 0")?.booleanValue) ?? false
    }

    // MARK: Édition

    /// Sélectionne [start, end) : le collage suivant remplace la sélection.
    static func select(_ start: Int, _ end: Int) {
        run("""
        set selection start of selection to \(start)
        set selection end of selection to \(end)
        """)
    }

    /// Remplace [start, end) par le contenu du presse-papiers (MathML → équation),
    /// par AppleScript : synchrone, sans frappe simulée. (Des retours arrière +
    /// Cmd+V passent par la méthode de saisie : l'interroger pendant ce temps
    /// bloquait Word, et le presse-papiers était rendu avant le collage.)
    @discardableResult
    static func pasteClipboard(replacing start: Int, _ end: Int) -> Bool {
        run("""
        set selection start of selection to \(start)
        set selection end of selection to \(end)
        paste object text object of selection
        return true
        """) != nil
    }

    /// Ouvre un paragraphe après celui du caret (hors de l'équation) et y tape
    /// `text` — flux multiligne (marqueur pré-posé) et Ctrl+Z d'un bloc.
    static func openLine(_ text: String) {
        run("""
        set d to active document
        set p to text object of paragraph 1 of selection
        set pe to end of content of p
        insert paragraph at (create range d start (pe - 1) end (pe - 1))
        set q to create range d start pe end pe
        set selection start of selection to pe
        set selection end of selection to pe
        if \(quote(text)) is not "" then type text selection text \(quote(text))
        """)
    }

    /// Remplace [start, end) par du texte (Ctrl+Z, retour à la saisie).
    static func replace(_ start: Int, _ end: Int, with text: String) {
        run("""
        set r to create range active document start \(start) end \(end)
        set content of r to \(quote(text))
        set selection start of selection to \(start) + (count of \(quote(text)))
        set selection end of selection to \(start) + (count of \(quote(text)))
        """)
    }

    /// Après collage : cherche l'équation qui commence en `zoneStart` (± 1, ou
    /// plus large si `wide`) ; absente → "wait" (collage pas encore fait).
    /// Sinon, comme `OMathInserter` : en liste à puces/numéros elle reste EN
    /// LIGNE ; en display elle est calée à GAUCHE (une équation en ligne refuse
    /// l'alignement : ignoré) ; le caret va à sa fin. Renvoie "in" si le caret
    /// est encore dans la zone math (il faut alors →), sinon "out", avec le
    /// texte et la fin de l'équation, et si le paragraphe est dans une liste.
    struct Pasted { var state: String; var text: String; var start: Int; var end: Int; var inList: Bool }

    static func exitPasted(zoneStart: Int, wide: Bool) -> Pasted {
        let lo = wide ? zoneStart - 5 : zoneStart - 1
        let hi = wide ? "c" : "\(zoneStart + 1)"
        let r = run("""
        set s to selection
        set c to selection start of s
        set p to text object of paragraph 1 of s
        set m to missing value
        set seen to ""
        repeat with i from 1 to (count of math objects of p)
            set b to start of content of (text range of math object i of p)
            set seen to seen & b & " "
            if b ≥ \(lo) and b ≤ \(hi) then set m to math object i of p
        end repeat
        if m is missing value then return "wait (début attendu \(zoneStart), caret " & c & ", équations à " & seen & ")"
        set inList to false
        try
            set inList to (list type of list format of p) is not list no numbering
        end try
        if inList then
            try
                set display type of m to equation display inline
            end try
        else
            try
                set justification of m to equation justification left
            end try
        end if
        set t to text range of m
        set e to end of content of t
        set selection start of s to e
        set selection end of s to e
        set mcState to "out"
        if (count of math objects of (text object of selection)) > 0 then set mcState to "in"
        return mcState & tab & (start of content of t as text) & tab & (e as text) & tab & (inList as text) & tab & (content of t)
        """)?.stringValue ?? "out"
        let f = r.components(separatedBy: "\t")
        guard f.count >= 5, let s = Int(f[1]), let e = Int(f[2]) else {
            return Pasted(state: f[0], text: "", start: zoneStart, end: zoneStart, inList: false)
        }
        return Pasted(state: f[0], text: f[4...].joined(separator: "\t"), start: s, end: e, inList: f[3] == "true")
    }

    /// Caret encore dans une zone math ? (sortie de liste : plusieurs →).
    static func caretInMath() -> Bool {
        (run("return (count of math objects of (text object of selection)) > 0")?.booleanValue) ?? false
    }

    /// Comme `ThisAddIn` au démarrage Windows : Word ne remplace plus « 1/2 » par
    /// « ½ » pendant la frappe, ni n'applique l'autocorrection mathématique
    /// hors des équations (elle déformait la sténo avant lecture).
    static func disableInterferingAutocorrect() {
        run("""
        try
            set auto format as you type replace fractions of settings to false
        end try
        try
            set use outside equations of math ac to false
        end try
        """)
    }
}
