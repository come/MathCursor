// Contrôleur de la méthode de saisie : portage de l'add-in Word Windows
// (ConversionController, ChainController, EquationDeletionGuard, EditMode,
// undo-grab) sur un hôte qui ne voit que le texte avant le caret et insère par
// collage de MathML. ADR 2026-12-11-Feat-macos-word-parity-and-scope.

import Carbon
import Cocoa
import InputMethodKit

/// Ce que Ctrl+Z rend après une conversion : l'ancienne équation (LaTeX) s'il y
/// en avait une, un saut de paragraphe, puis le texte tapé.
struct Restore { var latex: String?; var lineBreak: Bool; var text: String }

/// Ce qui sera proposé puis inséré — la décision d'`AnalyzeAndShow` +
/// `ChainController.FindMergeTarget` de l'add-in Windows.
struct Plan {
    enum Kind { case simple, marked, system, edit }
    var kind: Kind
    var start: Int, end: Int            // zone dans le texte vu par l'IME (UTF-16)
    var decision: String
    var display: [String]               // LaTeX montré dans la popup
    var insert: [String]                // LaTeX collé (bloc complet), par candidat
    var sources: [WordBridge.Source]    // source gardée dans le document, par candidat
    var footer: String                  // sténo montrée en pied de popup
    var replaceFrom: Int? = nil         // Word : début de la plage remplacée (sinon la zone est effacée)
    var replaceTo: Int? = nil           // Word : fin de la plage (sinon le caret)
    var flowMarker: String? = nil       // ligne suivante ouverte avec ce marqueur (flux M4)
    var restore: Restore
    var revert: String? = nil           // réédition : candidat 0 = retour à cette sténo
    var label: String {
        switch kind {
        case .simple: return "simple"
        case .marked: return replaceFrom == nil ? "ligne marquée" : (flowMarker == nil ? "fusion même ligne" : "chaîne (au-dessus)")
        case .system: return "système"
        case .edit: return "réédition"
        }
    }
}

struct Pending {
    let client: IMKTextInput
    let bundleId: String
    let plan: Plan
    let zoneText: String     // texte vu par l'IME, du début de zone au caret
    let trailing: String     // entre la fin de zone et le caret, remis après
}

/// Dernière conversion, pour Ctrl+Z : plage Word de ce qui a été inséré.
struct UndoRecord { let start: Int; let end: Int; let restore: Restore }

private func isBlank(_ c: UInt16) -> Bool { c == 0x20 || c == 0xA0 || c == 0x202F || c == 0x200B }

@objc(MathCursorInputController)
final class MathCursorInputController: IMKInputController {
    /// Repli quand l'application ne donne pas son texte : fin de la frappe vue ici.
    private var typed = ""
    private var pending: Pending?
    // Autodétection à la frappe (ADR 2026-06-10-Feat-ner-auto-detection-debounce).
    private var paused = false          // Échap sur une suggestion : pause jusqu'à Ctrl+Espace
    private var autoShown = false       // la popup ouverte vient de l'autodétection
    private var navigated = false       // une ligne a été choisie aux flèches
    private var committing = false
    private var detectWork: DispatchWorkItem?
    private var shownKey = ""           // zone + candidats affichés (évite de redessiner)
    private var lastUndo: UndoRecord?
    // Contexte Word de la ligne (équation à gauche, bloc du dessus), lu une fois
    // par ligne, en arrière-plan pendant la frappe. Clé : début de ligne vu par l'IME.
    private var lineCtx: (key: Int, ctx: WordBridge.LineContext?)?
    private var ctxLoading: Int?
    private var ctxMissing = false   // le dernier blockPlan attendait ce contexte
    // Jamais d'appel à Word pendant `handle` : Word attend la réponse de la méthode
    // de saisie, un appel AppleScript à ce moment-là les bloque tous les deux.
    // Les décisions prises à la frappe s'appuient donc sur des positions IME
    // notées après coup (hors frappe) :
    private var afterEquationAt: Int?   // position IME juste après notre dernière équation
    private var flowLineAt: Int?        // position IME après le marqueur pré-posé (flux M4)
    static let debounce = 0.25

    override func recognizedEvents(_ sender: Any!) -> Int {
        Int(NSEvent.EventTypeMask([.keyDown]).rawValue)
    }

    override func activateServer(_ sender: Any!) {
        typed = ""
        activeController = self; activeClient = sender
    }

    override func deactivateServer(_ sender: Any!) {
        Popup.shared.hide()
        pending = nil
        setUndoHotKey(false)
    }

    // MARK: Clavier

    override func handle(_ event: NSEvent!, client sender: Any!) -> Bool {
        guard let event = event, event.type == .keyDown else { return false }
        if event.cgEvent?.getIntegerValueField(.eventSourceUserData) == magic { return false }
        // Hors de Word et Pages, MathCursor est transparent.
        guard let client = sender as? IMKTextInput, isSupportedApp(client.bundleIdentifier()) else {
            if Popup.shared.isVisible { closePopup() }
            return false
        }
        activeController = self; activeClient = sender
        // Toute frappe après une conversion rend Cmd+Z à Word (undo natif).
        setUndoHotKey(false)
        if ![36, 76, 51].contains(event.keyCode) { afterEquationAt = nil; flowLineAt = nil }
        let mods = event.modifierFlags.intersection([.command, .control, .option])
        let word = client.bundleIdentifier() == wordBundleId

        if Popup.shared.isVisible {
            switch event.keyCode {
            case 125: arrow(1); return true                                // ↓
            case 126 where Popup.shared.navMode: arrow(-1); return true    // ↑ (en navigation)
            case 48: Popup.shared.activate(); return true                  // Tab : 1er candidat si rien de choisi
            case 36, 76:                                                   // Entrée
                if autoShown && !navigated {
                    closePopup()        // suggestion non choisie : Entrée reste un saut de ligne
                    break
                }
                Popup.shared.activate(); return true
            case 53:                                                       // Échap
                if autoShown { paused = true; log("auto: pause (Échap)") }
                closePopup(); return true
            default:
                if !autoShown { closePopup() }  // la suggestion, elle, est rafraîchie après la pause
            }
        }
        if word && mods.isEmpty {
            switch event.keyCode {
            case 36, 76:
                if exitFlowOnEnter(client) { return true }
                afterEquationAt = nil
            case 51:
                if guardDeletion(client, forward: false) { return true }
            case 117:
                if guardDeletion(client, forward: true) { return true }
            default: break
            }
        }
        trackTyped(event, mods: mods)
        scheduleDetect()
        return false
    }

    /// Règles de la popup Word : ↓ entre en navigation (1er candidat) puis
    /// descend ; ↑ remonte, et sur le 1er candidat ressort de la navigation.
    func arrow(_ delta: Int) {
        guard Popup.shared.isVisible else { return }
        if delta > 0 {
            if !Popup.shared.navMode { Popup.shared.setNavMode(true) }
            navigated = true
            Popup.shared.nav(1)
            return
        }
        Popup.shared.selected { i in
            if i <= 0 {
                Popup.shared.clearSelection()
                Popup.shared.setNavMode(false)
                self.navigated = false
            } else {
                Popup.shared.nav(-1)
            }
        }
    }

    private func closePopup() {
        Popup.shared.hide()
        pending = nil; autoShown = false; navigated = false; shownKey = ""
    }

    private func trackTyped(_ event: NSEvent, mods: NSEvent.ModifierFlags) {
        if mods.contains(.command) || mods.contains(.control) { typed = ""; return }
        if event.keyCode == 51 { if !typed.isEmpty { typed.removeLast() }; return }
        guard let s = event.characters else { return }
        if s.isEmpty { return }  // touche morte : le caractère composé suit
        if s.unicodeScalars.allSatisfy({ !CharacterSet.controlCharacters.contains($0) && $0.value < 0xF700 }) {
            typed += s
            if typed.count > 300 { typed.removeFirst(typed.count - 300) }
        } else {
            typed = ""  // flèches, Entrée… : le caret a pu bouger
        }
    }

    /// Texte du paragraphe avant le caret (brut : les sauts de ligne Maj+Entrée
    /// `\v` sont gardés pour les systèmes), lu dans l'application ; repli sur la frappe.
    private func rawTextBeforeCaret(_ client: IMKTextInput) -> String {
        let sel = client.selectedRange()
        if sel.location != NSNotFound, sel.location > 0 {
            let from = max(0, sel.location - 300)
            var actual = NSRange()
            if let s = client.attributedSubstring(from: NSRange(location: from, length: sel.location - from))?.string
                ?? client.string(from: NSRange(location: from, length: sel.location - from), actualRange: &actual),
               !s.isEmpty {
                return s.components(separatedBy: CharacterSet(charactersIn: "\n\r\u{2029}")).last ?? s
            }
        }
        if sel.location == 0 { return "" }
        return typed  // l'application ne donne pas son texte (Pages)
    }

    // MARK: Autodétection

    private func scheduleDetect() {
        detectWork?.cancel()
        guard !paused else { return }
        let work = DispatchWorkItem { [weak self] in self?.autoTick() }
        detectWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.debounce, execute: work)
    }

    private func autoTick() {
        guard !paused, !committing, let client = activeClient as? IMKTextInput else { return }
        let raw = rawTextBeforeCaret(client)
        let text = Normalizer.normalize(raw)
        let u16 = Array(text.utf16)
        let caret = u16.count
        // Tabulation ou double espace juste avant le caret : « pas maintenant ».
        if caret == 0 || raw.hasSuffix("\t") || raw.hasSuffix("  ") { dropSuggestion(); return }
        // Blocs d'abord, hors NER (comme LibreOffice `_block`) : système `{`, ligne marquée.
        let cached = blockPlan(raw: raw, u16: u16, client: client, wait: false)
        if ctxMissing {
            // Ligne marquée : contexte Word lu en arrière-plan, puis on reprend.
            let key = client.selectedRange().location - u16.count
            guard ctxLoading != key else { return }
            ctxLoading = key
            WordBridge.queue.async {
                let ctx = WordBridge.lineContext()
                DispatchQueue.main.async { [weak self] in
                    guard let self = self, self.ctxLoading == key else { return }
                    self.ctxLoading = nil
                    self.lineCtx = (key, ctx)
                    self.autoTick()
                }
            }
            return
        }
        if let b = cached {
            if let plan = b { offer(plan, u16: u16, client: client) } else { dropSuggestion() }
            return
        }
        guard Ner.shared.available, !text.trimmingCharacters(in: .whitespaces).isEmpty else { dropSuggestion(); return }
        Ner.shared.detect(text, caret: caret) { [weak self] zone in
            guard let self = self, !self.paused, !self.committing else { return }
            guard let (zs, ze) = zone, zs <= caret, caret <= ze,
                  let z = Engine.auto(text: text, caret: caret, zone: (zs, ze)),
                  !z.ranked.isEmpty, z.start < z.end, z.end <= caret,
                  let plan = self.plan(z, u16: u16, client: client) else {
                self.dropSuggestion(); return
            }
            self.offer(plan, u16: u16, client: client)
        }
    }

    private func offer(_ plan: Plan, u16: [UInt16], client: IMKTextInput) {
        let key = "\(plan.start)|\(plan.end)|" + plan.display.joined(separator: "|")
        if key == shownKey && Popup.shared.isVisible { return }
        show(plan, u16: u16, client: client, auto: true)
        shownKey = key
    }

    private func dropSuggestion() {
        if autoShown { closePopup() }
    }

    // MARK: Ctrl+Espace

    func trigger(_ sender: Any?) {
        guard let client = sender as? IMKTextInput else { return }
        detectWork?.cancel()
        if paused { paused = false; log("auto: reprise (Ctrl+Espace)") }
        closePopup()
        let bundleId = client.bundleIdentifier() ?? "?"
        let raw = rawTextBeforeCaret(client)
        let text = Normalizer.normalize(raw)
        let u16 = Array(text.utf16)
        var found: Plan?
        if text.trimmingCharacters(in: .whitespaces).isEmpty {
            found = editPlan(u16: u16, client: client)  // juste après une équation : réédition
        } else if let b = blockPlan(raw: raw, u16: u16, client: client, wait: true) {
            found = b
        } else {
            var z = Engine.trigger(text: text, caret: u16.count)
            if let r = z, r.ranked.isEmpty || r.start >= r.end || r.end > u16.count { z = nil }
            found = z.flatMap { plan($0, u16: u16, client: client) }
        }
        guard let plan = found else {
            log("TRIGGER \(bundleId): pas de zone")
            NSSound.beep()
            return
        }
        log("TRIGGER \(bundleId): \(plan.label), decision=\(plan.decision), \(plan.display.count) candidat(s)")
        show(plan, u16: u16, client: client, auto: false)
        if plan.decision == "auto" && plan.kind == .simple { commit(0) }
    }

    // MARK: Plans

    /// Zone simple (moteur) — sans marqueur de tête.
    private func plan(_ z: ZoneResult, u16: [UInt16], client: IMKTextInput) -> Plan? {
        let steno = String(utf16CodeUnits: Array(u16[z.start..<z.end]), count: z.end - z.start)
        let latex = z.ranked.map(\.latex)
        let zoneText = String(utf16CodeUnits: Array(u16[z.start...]), count: u16.count - z.start)  // trailing compris
        return Plan(kind: .simple, start: z.start, end: z.end, decision: z.decision, display: latex, insert: latex,
                    sources: latex.map { .init(steno: steno.trimmingCharacters(in: .whitespaces), latex: $0, type: nil) },
                    footer: steno, restore: Restore(latex: nil, lineBreak: false, text: zoneText))
    }

    /// Bloc hors moteur, comme `AnalyzeAndShow` (Windows) / `_block` (LibreOffice) :
    /// système (accolade `{` non fermée dans le paragraphe) ou ligne qui commence
    /// par un marqueur de chaîne. nil = pas un bloc ; .some(nil) = bloc en cours
    /// de frappe (marqueur ou `{` seul : on attend la suite).
    private func blockPlan(raw: String, u16: [UInt16], client: IMKTextInput, wait: Bool) -> Plan?? {
        ctxMissing = false
        let caret = u16.count
        let lead = u16.firstIndex { !isBlank($0) } ?? caret
        var end = caret
        while end > lead && isBlank(u16[end - 1]) { end -= 1 }
        guard end > lead else { return nil }
        func str(_ a: Int, _ b: Int) -> String { String(utf16CodeUnits: Array(u16[a..<b]), count: b - a) }
        let zoneText = str(lead, caret)

        // SYSTÈME (ADR 2026-06-29-Feat-word-systems-matrix-model-backport) : toute
        // la ligne, lignes du système par `;` ou Maj+Entrée.
        let sysLine = String(raw.utf16.count == caret ? raw : String(utf16CodeUnits: u16, count: caret))
            .replacingOccurrences(of: "\u{0B}", with: ";").replacingOccurrences(of: "\u{2028}", with: ";")
        let sysU16 = Array(sysLine.utf16)
        if Engine.unclosedBrace(sysLine) != nil {
            let payload = Normalizer.normalize(String(utf16CodeUnits: Array(sysU16[lead..<end]), count: end - lead))
                .trimmingCharacters(in: .whitespaces)
            guard let brace = payload.firstIndex(of: "{"),
                  !payload[payload.index(after: brace)...].split(separator: ";").allSatisfy({ $0.trimmingCharacters(in: .whitespaces).isEmpty }),
                  let latex = Engine.composeSystem(payload) else { return .some(nil) }
            return .some(Plan(kind: .system, start: lead, end: end, decision: "popup", display: [latex], insert: [latex],
                              sources: [.init(steno: payload, latex: latex, type: "system")], footer: payload,
                              restore: Restore(latex: nil, lineBreak: false, text: zoneText)))
        }

        // CHAÎNE : ligne marquée (« = 2x », « <=> x=3 »…).
        guard let rel = Engine.relationLine(str(lead, end)) else { return nil }
        guard !rel.rest.trimmingCharacters(in: .whitespaces).isEmpty,
              let (decision, ranked) = Engine.analyze(rel.rest) else { return .some(nil) }
        let typedLine = str(lead, end)
        let rest = ranked.map(\.latex)
        let none = Plan(kind: .marked, start: lead, end: end, decision: decision,
                        display: rest.map { rel.latex + $0 }, insert: rest.map { rel.latex + $0 },
                        sources: rest.map { .init(steno: typedLine, latex: rel.latex + $0, type: nil) },
                        footer: typedLine, flowMarker: nil,
                        restore: Restore(latex: nil, lineBreak: false, text: zoneText))
        let loc = client.selectedRange().location
        guard client.bundleIdentifier() == wordBundleId, loc != NSNotFound else { return .some(none) }
        let key = loc - caret
        if lineCtx?.key != key {
            // Ctrl+Espace : lecture directe (pas de frappe en cours) ; autodétection : différée.
            guard wait else { ctxMissing = true; return .some(nil) }
            lineCtx = (key, WordBridge.lineContext())
        }
        guard let nb = lineCtx?.ctx else { return .some(none) }
        let aloneInParagraph = nb.alone
        var standalone = none
        if aloneInParagraph { standalone.flowMarker = rel.typed }  // flux M4

        // SameLine (ADR 2026-10-14-Feat-chain-same-line-merge) : équation SIMPLE à
        // nous juste à gauche, blancs seuls entre → une formule.
        if let left = nb.left {
            guard let src = nb.leftSource, src.type == nil else {
                log("chaîne: équation à gauche non fusionnable → ligne mixte, autonome")
                return .some(standalone)
            }
            let merged = rest.map { src.latex + rel.latex + $0 }
            let steno = src.steno + " " + typedLine
            return .some(Plan(kind: .marked, start: 0, end: end, decision: "popup", display: merged, insert: merged,
                              sources: merged.map { .init(steno: steno, latex: $0, type: nil) }, footer: steno,
                              replaceFrom: left.start,
                              restore: Restore(latex: src.latex, lineBreak: false, text: str(0, caret))))
        }

        // Above : ligne SEULE (le texte vu commence au début du ¶) sous une
        // équation/chaîne à nous dans le ¶ juste au-dessus → le bloc grandit.
        if aloneInParagraph, nb.above != nil, let from = nb.aboveReplaceStart,
           let src = nb.aboveSource, src.type == nil || src.type == "chain" {
            let prevSteno = src.steno.components(separatedBy: "\n")
            var prevLatex = src.latex.components(separatedBy: "\n")
            guard prevSteno.count == prevLatex.count else { return .some(standalone) }
            // Ligne marquée seule au-dessus : son LaTeX porte le marqueur, une ligne de
            // chaîne non (le bloc le remet).
            if src.type == nil, let m = Engine.relationLine(prevSteno[0]), prevLatex[0].hasPrefix(m.latex) {
                prevLatex[0] = String(prevLatex[0].dropFirst(m.latex.count))
            }
            let prev = Array(zip(prevSteno, prevLatex)).map { (steno: $0.0, latex: $0.1) }
            var insert: [String] = [], display: [String] = []
            for r in rest {
                guard let all = Engine.alignChain(prev + [(typedLine, r)]),
                      let two = Engine.alignChain([prev.last!, (typedLine, r)]) else { return .some(standalone) }
                insert.append(all); display.append(two)
            }
            let oldLatex = src.type == "chain" ? (Engine.alignChain(prev) ?? src.latex) : src.latex
            return .some(Plan(kind: .marked, start: lead, end: end, decision: "popup", display: display, insert: insert,
                              sources: rest.map { .init(steno: src.steno + "\n" + typedLine, latex: prevLatex.joined(separator: "\n") + "\n" + $0, type: "chain") },
                              footer: typedLine, replaceFrom: from, flowMarker: rel.typed,
                              restore: Restore(latex: oldLatex, lineBreak: true, text: str(0, caret))))
        }
        return .some(standalone)
    }

    /// Réédition (EditMode de l'add-in Windows) : Ctrl+Espace juste après une
    /// équation à nous → revenir à la saisie, l'encadrer, ou une autre lecture.
    private func editPlan(u16: [UInt16], client: IMKTextInput) -> Plan? {
        guard client.bundleIdentifier() == wordBundleId, let c = WordBridge.caret(),
              let eq = WordBridge.equation(endingAt: c - u16.count),
              let src = WordBridge.source(ofText: eq.text) else { return nil }
        let revertText = src.steno.replacingOccurrences(of: "\n", with: "\r")
        var display = ["\\text{↶ Revenir à la saisie}"], insert = [""], sources = [src]
        if src.type == nil {
            display.append("\\boxed{\(src.latex)}"); insert.append("\\boxed{\(src.latex)}"); sources.append(src)
            for r in Engine.analyze(src.steno)?.ranked ?? [] where r.latex != src.latex {
                display.append(r.latex); insert.append(r.latex)
                sources.append(.init(steno: src.steno, latex: r.latex, type: nil))
            }
        }
        return Plan(kind: .edit, start: u16.count, end: u16.count, decision: "popup", display: display, insert: insert,
                    sources: sources, footer: src.steno, replaceFrom: eq.start, replaceTo: eq.end,
                    restore: Restore(latex: src.type == "chain"
                        ? Engine.alignChain(zip(src.steno.components(separatedBy: "\n"), src.latex.components(separatedBy: "\n")).map { ($0.0, $0.1) }) ?? src.latex
                        : src.latex, lineBreak: false, text: ""),
                    revert: revertText)
    }

    /// Prépare la zone et ouvre la popup (sauf lecture sûre sur Ctrl+Espace).
    private func show(_ plan: Plan, u16: [UInt16], client: IMKTextInput, auto: Bool) {
        let zoneText = String(utf16CodeUnits: Array(u16[plan.start...]), count: u16.count - plan.start)
        let trailing = String(utf16CodeUnits: Array(u16[plan.end...]), count: u16.count - plan.end)
        pending = Pending(client: client, bundleId: client.bundleIdentifier() ?? "?", plan: plan,
                          zoneText: zoneText, trailing: trailing)
        if !auto && plan.decision == "auto" && plan.kind == .simple { return }
        var rect = NSRect.zero
        client.attributes(forCharacterIndex: 0, lineHeightRectangle: &rect)
        Popup.shared.onCommit = { [weak self] i in self?.commit(i) }
        autoShown = auto
        navigated = !auto
        Popup.shared.show(plan.display.map(Candidate.init(latex:)), at: rect, source: plan.footer,
                          selected: auto ? -1 : 0, hint: Ner.shared.available)
        if auto { log("AUTO: \(plan.label), \(plan.display.count) candidat(s)") }
    }

    // MARK: Insertion

    private func commit(_ index: Int) {
        guard let p = pending, index < p.plan.insert.count else { return }
        pending = nil
        typed = ""
        autoShown = false; navigated = false; shownKey = ""
        detectWork?.cancel()
        committing = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.committing = false }
        guard AXIsProcessTrustedWithOptions(
            [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary) else {
            log("COMMIT: Accessibilité non autorisée")
            return
        }
        lineCtx = nil; ctxLoading = nil
        if p.bundleId == pagesBundleId { commitPages(p, latex: p.plan.insert[index]); return }
        guard p.bundleId == wordBundleId else { return }
        let plan = p.plan

        // Réédition, candidat 0 : l'équation redevient la sténo tapée.
        if plan.kind == .edit, index == 0, let text = plan.revert, let a = plan.replaceFrom, let b = plan.replaceTo {
            WordBridge.replace(a, b, with: text)
            remember(UndoRecord(start: a, end: a + text.utf16.count, restore: plan.restore))
            log("COMMIT Word: retour à la saisie")
            return
        }

        let latex = plan.insert[index]
        let source = plan.sources[index]
        Popup.shared.mathML(latex) { [weak self] mathml in
            guard let self = self, let mathml = mathml else { return }
            let t0 = Date()
            guard let caretWord = WordBridge.caret() else { log("COMMIT Word: caret illisible"); return }
            // Plage remplacée : zone tapée, ou équation à gauche / bloc du dessus / équation rééditée.
            let from = plan.replaceFrom ?? caretWord - p.zoneText.utf16.count
            let to = plan.replaceTo ?? caretWord
            self.pasteEquation(mathml, from: from, to: to, exit: plan.flowMarker == nil || !p.trailing.trimmingCharacters(in: .whitespaces).isEmpty) { pasted in
                // Source gardée dans le document : la conversion suivante la reprend.
                if !pasted.text.isEmpty { WordBridge.storeSource(source, forEquationText: pasted.text) }
                var end = pasted.end
                // Blocs : les blancs après la zone ne sont pas remis (la ligne est finie).
                let trailing = plan.kind == .simple || !p.trailing.trimmingCharacters(in: .whitespaces).isEmpty ? p.trailing : ""
                if !trailing.isEmpty {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {  // après le → de sortie
                        p.client.insertText(trailing, replacementRange: NSRange(location: NSNotFound, length: 0))
                    }
                    end += trailing.utf16.count
                } else if let marker = plan.flowMarker {
                    // Flux M4 : ligne suivante ouverte, marqueur déjà posé.
                    WordBridge.openLine(marker + " ")
                    end += 1 + (marker + " ").utf16.count
                }
                self.remember(UndoRecord(start: pasted.start, end: end, restore: plan.restore),
                              flow: trailing.isEmpty ? plan.flowMarker : nil)
                log("COMMIT Word: \(plan.label) caret=\(pasted.state) en \(Int(Date().timeIntervalSince(t0) * 1000)) ms")
            }
        }
    }

    /// Remplace [from, to) par l'équation (MathML collé par AppleScript), puis la
    /// règle comme `OMathInserter` : en liste reste en ligne, sinon calée à
    /// gauche ; caret en fin puis → pour sortir de la zone math (plusieurs → en
    /// liste, comme le hop Windows). `exit: false` : l'appelant sort lui-même
    /// (ligne suivante ouverte par AppleScript).
    private func pasteEquation(_ mathml: String, from: Int, to: Int, exit: Bool = true,
                               done: @escaping (WordBridge.Pasted) -> Void) {
        let snap = snapshotPasteboard()
        let pb = NSPasteboard.general
        pb.clearContents()
        pb.setString(mathml, forType: .string)
        let ok = WordBridge.pasteClipboard(replacing: from, to)
        restorePasteboard(snap)
        guard ok else { log("collage: échec AppleScript"); return }
        var r = WordBridge.exitPasted(zoneStart: from, wide: false)
        if r.state.hasPrefix("wait") { r = WordBridge.exitPasted(zoneStart: from, wide: true) }
        if r.state.hasPrefix("wait") { log("collage: équation introuvable — \(r.state)") }
        guard exit, r.state == "in" else { done(r); return }
        // → (les flèches ne passent pas par la méthode de saisie : pas de blocage) ;
        // chaque → vérifié une fois traité par Word.
        func hop(_ n: Int) {
            post(keyCode: 124)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) {
                if r.inList && n < 3 && WordBridge.caretInMath() { hop(n + 1); return }
                if n > 0 { log("liste: \(n + 1) → pour sortir de la zone math") }
                done(r)
            }
        }
        hop(0)
    }

    private func commitPages(_ p: Pending, latex: String) {
        // Pages : le MathML collé reste du texte, et son presse-papiers d'équation
        // est un format iWork propriétaire (spike 2026-12-11) ; fenêtre Insertion >
        // Équation (Option+Cmd+E) avec des délais fixes : lent mais fiable.
        let snap = snapshotPasteboard()
        for _ in 0..<p.zoneText.count { post(keyCode: 51) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            post(keyCode: 14, flags: [.maskAlternate, .maskCommand])
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                let pb = NSPasteboard.general
                pb.clearContents()
                pb.setString(latex, forType: .string)
                post(keyCode: 9, flags: .maskCommand)
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
                    post(keyCode: 36)
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                        if !p.trailing.isEmpty { p.client.insertText(p.trailing, replacementRange: NSRange(location: NSNotFound, length: 0)) }
                        restorePasteboard(snap)
                        log("COMMIT Pages: fenêtre d'équation")
                    }
                }
            }
        }
    }

    // MARK: Ctrl+Z en un temps

    /// Après une conversion, Cmd+Z est pris par MathCursor jusqu'à la frappe
    /// suivante : il rend d'un coup l'état d'avant (texte tapé, et l'ancienne
    /// équation pour une fusion ou un bloc), comme le record undo unique de
    /// l'add-in Windows (2026-05-11-Fix-commit-grouped-in-single-undo-record).
    /// Ensuite, l'annulation native de Word reprend.
    private func remember(_ u: UndoRecord, flow: String? = nil) {
        afterEquationAt = nil; flowLineAt = nil
        // Fin = caret réel une fois Word à jour (→ de sortie, texte remis, marqueur).
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in
            let end = WordBridge.caret() ?? u.end
            self?.lastUndo = UndoRecord(start: u.start, end: max(end, u.start), restore: u.restore)
            setUndoHotKey(true)
            if let self = self, let client = activeClient as? IMKTextInput {
                let loc = client.selectedRange().location
                if self.rawTextBeforeCaret(client).isEmpty { self.afterEquationAt = loc }
                else if let m = flow, self.rawTextBeforeCaret(client).trimmingCharacters(in: .whitespaces) == m { self.flowLineAt = loc }
            }
        }
    }

    func undoLastConversion() {
        setUndoHotKey(false)
        guard let u = lastUndo, let client = activeClient as? IMKTextInput else { return }
        lastUndo = nil
        // Le caret a bougé depuis (clic, flèches) : annulation native de Word.
        guard WordBridge.caret() == u.end else {
            if let z = keyCode(for: "z") { post(keyCode: CGKeyCode(z), flags: .maskCommand) }
            return
        }
        committing = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.committing = false }
        guard let latex = u.restore.latex else {
            WordBridge.replace(u.start, u.end, with: u.restore.text)
            log("UNDO: saisie rendue")
            return
        }
        Popup.shared.mathML(latex) { [weak self] mathml in
            guard let self = self, let mathml = mathml else { return }
            self.pasteEquation(mathml, from: u.start, to: u.end, exit: !u.restore.lineBreak) { _ in
                if u.restore.lineBreak {
                    WordBridge.openLine(u.restore.text)
                } else if !u.restore.text.isEmpty {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
                        client.insertText(u.restore.text, replacementRange: NSRange(location: NSNotFound, length: 0))
                    }
                }
                log("UNDO: équation précédente et saisie rendues")
            }
        }
    }

    // MARK: Flux multiligne et effacement

    /// Sortie du flux M4 (`TryExitFlowOnEnter`) : Entrée sur une ligne qui ne
    /// contient QUE le marqueur pré-placé (« = », « ⟺ », « { ») → il est effacé
    /// et l'Entrée consommée ; la chaîne est close.
    private func exitFlowOnEnter(_ client: IMKTextInput) -> Bool {
        let raw = rawTextBeforeCaret(client)
        let t = raw.trimmingCharacters(in: .whitespaces)
        guard !t.isEmpty, t.count <= 8 else { return false }
        let markerOnly = t == "{" || (Engine.relationLine(t).map { $0.rest.trimmingCharacters(in: .whitespaces).isEmpty } ?? false)
        guard markerOnly, let at = flowLineAt, client.selectedRange().location == at else { return false }
        flowLineAt = nil
        let n = raw.count
        DispatchQueue.main.async { for _ in 0..<n { post(keyCode: 51) } }
        log("flux: sortie (ligne marqueur seul effacée)")
        return true
    }

    /// `EquationDeletionGuard` : retour arrière juste après l'équation qu'on vient
    /// d'insérer la SÉLECTIONNE d'abord ; l'appui suivant l'efface d'un bloc. (Sans
    /// appel à Word pendant la frappe : limité à notre dernière équation.)
    private func guardDeletion(_ client: IMKTextInput, forward: Bool) -> Bool {
        guard !forward, let at = afterEquationAt else { return false }
        afterEquationAt = nil   // 2ᵉ appui : Word efface la sélection
        let sel = client.selectedRange()
        guard sel.length == 0, sel.location == at, rawTextBeforeCaret(client).isEmpty else { return false }
        DispatchQueue.main.async {
            guard let c = WordBridge.caret(), let eq = WordBridge.equation(endingAt: c) else { return }
            WordBridge.select(eq.start, eq.end)
            log("effacement: équation sélectionnée d'abord")
        }
        return true
    }
}
