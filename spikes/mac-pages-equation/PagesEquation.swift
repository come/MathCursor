// Insertion d'une équation dans Pages par la fenêtre Insertion > Équation,
// pilotée par l'API d'accessibilité (ADR 2026-12-11-Feat-macos-word-parity-and-scope).
// Le MathML collé reste du texte dans Pages, et son presse-papiers d'équation
// est un format iWork propriétaire : la fenêtre est la seule voie stable.

import Cocoa
import ApplicationServices

enum PagesEquation {
    /// À appeler juste après Option+Cmd+E. Rappel sur le fil principal.
    static func insert(_ latex: String, done: @escaping (Bool) -> Void) {
        guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: pagesBundleId).first else {
            done(false); return
        }
        let ax = AXUIElementCreateApplication(app.processIdentifier)
        let deadline = Date().addingTimeInterval(2)
        func poll() {
            if let (field, window) = equationField(ax) {
                AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, latex as CFString)
                // « Insérer » = bouton par défaut de la fenêtre ; repli : Entrée.
                if let button = attr(window, kAXDefaultButtonAttribute) {
                    // Laisse Pages prendre la valeur avant de valider.
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) {
                        AXUIElementPerformAction(button as! AXUIElement, kAXPressAction as CFString)
                        done(true)
                    }
                } else {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) {
                        post(keyCode: 36); done(true)
                    }
                }
                return
            }
            if Date() > deadline {
                #if DEBUG
                dumpFocus(ax)
                #endif
                done(false); return
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.02, execute: poll)
        }
        poll()
    }

    /// Champ de saisie focalisé dans une fenêtre qui a un bouton par défaut
    /// (la fenêtre d'équation) ; nil tant qu'elle n'est pas ouverte.
    private static func equationField(_ ax: AXUIElement) -> (AXUIElement, AXUIElement)? {
        guard let f = attr(ax, kAXFocusedUIElementAttribute) else { return nil }
        let field = f as! AXUIElement
        guard let role = attr(field, kAXRoleAttribute) as? String,
              role == kAXTextAreaRole || role == kAXTextFieldRole,
              let w = attr(field, kAXWindowAttribute) else { return nil }
        let window = w as! AXUIElement
        // Le corps du document est aussi une zone de texte : on exige une fenêtre
        // (ou feuille) à bouton par défaut.
        guard attr(window, kAXDefaultButtonAttribute) != nil
              || (attr(window, kAXSubroleAttribute) as? String) == "AXDialog" else { return nil }
        return (field, window)
    }

    #if DEBUG
    /// Diagnostic : structure autour du focus (rôles, sous-rôles, libellés de
    /// boutons ; jamais de valeur de champ).
    private static func dumpFocus(_ ax: AXUIElement) {
        func desc(_ e: AXUIElement) -> String {
            let role = attr(e, kAXRoleAttribute) as? String ?? "?"
            let sub = attr(e, kAXSubroleAttribute) as? String ?? ""
            let title = role == (kAXButtonRole as String) ? (attr(e, kAXTitleAttribute) as? String ?? attr(e, kAXDescriptionAttribute) as? String ?? "") : ""
            return "\(role)/\(sub)\(title.isEmpty ? "" : " «\(title)»")"
        }
        guard let f = attr(ax, kAXFocusedUIElementAttribute) else { log("Pages AX: pas de focus"); return }
        var chain: [String] = []
        var e: AXUIElement? = (f as! AXUIElement)
        while let cur = e, chain.count < 12 {
            chain.append(desc(cur))
            e = attr(cur, kAXParentAttribute).map { $0 as! AXUIElement }
        }
        log("Pages AX focus→parents: " + chain.joined(separator: " < "))
        if let w = attr(ax, kAXFocusedWindowAttribute) {
            func walk(_ el: AXUIElement, _ depth: Int, _ out: inout [String]) {
                guard depth < 6, out.count < 60 else { return }
                out.append(String(repeating: ".", count: depth) + desc(el))
                for c in (attr(el, kAXChildrenAttribute) as? [AXUIElement]) ?? [] { walk(c, depth + 1, &out) }
            }
            var out: [String] = []
            walk(w as! AXUIElement, 0, &out)
            log("Pages AX fenêtre:\n" + out.joined(separator: "\n"))
        }
    }
    #endif

    private static func attr(_ el: AXUIElement, _ name: String) -> AnyObject? {
        var v: AnyObject?
        return AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success ? v : nil
    }
}
