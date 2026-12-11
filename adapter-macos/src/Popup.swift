// Popup des candidats : panneau non activant au caret, page web partagée
// rust/mc-popup/web/index.html (KaTeX), copiée dans Resources/web au build.
// La page possède l'état (sélection, « voir plus ») ; l'hôte transmet mcNav /
// mcActivate et reçoit « commit:<i> » et « size:{w,h} ».

import Cocoa
import WebKit

final class Popup: NSObject, WKScriptMessageHandler {
    static let shared = Popup()

    private var panel: NSPanel!
    private var web: WKWebView!
    private var loaded = false
    private var pending: (() -> Void)?
    private var anchor = NSRect.zero
    var onCommit: ((Int) -> Void)?

    private override init() {
        super.init()
        let config = WKWebViewConfiguration()
        let shim = """
        window.ipc = { postMessage: function (s) { window.webkit.messageHandlers.mc.postMessage(String(s)); } };
        window.mcCommit = function (i) { window.ipc.postMessage("commit:" + i); };
        """
        config.userContentController.addUserScript(
            WKUserScript(source: shim, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let mathmlJS = Bundle.main.resourceURL!.appendingPathComponent("web/mc_mathml.js")
        if let src = try? String(contentsOf: mathmlJS, encoding: .utf8) {
            config.userContentController.addUserScript(
                WKUserScript(source: src, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        // Design de la popup Word (web/mac-word.css), par-dessus la page partagée.
        let cssURL = Bundle.main.resourceURL!.appendingPathComponent("web/mac-word.css")
        if let css = try? String(contentsOf: cssURL, encoding: .utf8),
           let arg = try? JSONSerialization.data(withJSONObject: [css]),
           let argJS = String(data: arg, encoding: .utf8) {
            let inject = "document.addEventListener('DOMContentLoaded', function () { var s = document.createElement('style'); s.textContent = \(argJS)[0]; document.head.appendChild(s); });"
            config.userContentController.addUserScript(
                WKUserScript(source: inject, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        config.userContentController.add(self, name: "mc")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 300, height: 120), configuration: config)
        web.setValue(false, forKey: "drawsBackground")

        panel = NSPanel(contentRect: web.frame, styleMask: [.nonactivatingPanel, .borderless],
                        backing: .buffered, defer: false)
        panel.level = .popUpMenu
        panel.hasShadow = false  // comme Word ; une ombre sur fenêtre transparente laisse des traces au redimensionnement
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hidesOnDeactivate = false
        panel.contentView = web

        let dir = Bundle.main.resourceURL!.appendingPathComponent("web")
        web.loadFileURL(dir.appendingPathComponent("index.html"), allowingReadAccessTo: dir)
    }

    var isVisible: Bool { panel.isVisible }

    /// Réglages de la popup Word : thème clair (même en mode sombre), 3 candidats
    /// puis « + N autres », pied avec la sténo lue.
    /// `selected` = -1 pour une suggestion à la frappe (rien de surligné ; Tab
    /// valide le premier) ; `hint` = rappel « Échap : pause » (autodétection active).
    func show(_ cands: [Candidate], at caret: NSRect, source: String, selected: Int = 0, hint: Bool = false) {
        anchor = caret
        let list = cands.map { ["latex": $0.latex] }
        let footer: [String: Any] = ["lang": "fr", "source": String(source.prefix(60)), "hint": hint, "report": false]
        let json = String(data: try! JSONSerialization.data(withJSONObject: list), encoding: .utf8)!
        let foot = String(data: try! JSONSerialization.data(withJSONObject: footer), encoding: .utf8)!
        run("mcRender(\(json), \(selected), 'light', false, 3, '+ {n} autre{s}', \(foot))")
        place(size: panel.frame.size)
        if !panel.isVisible { panel.alphaValue = 0 }
        panel.orderFrontRegardless()
        setNavMode(selected >= 0)
        setNavHotKey(.down, on: true)
    }

    /// Comme la popup Word : opacité 0,5 en simple affichage, 0,9 en navigation
    /// (fondu 150 ms) ; ↑ n'est intercepté qu'en navigation.
    private(set) var navMode = false
    func setNavMode(_ on: Bool) {
        navMode = on
        setNavHotKey(.up, on: on)
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.15
            panel.animator().alphaValue = on ? 0.9 : 0.5
        }
    }

    func hide() {
        panel.orderOut(nil)
        navMode = false
        setNavHotKey(.down, on: false)
        setNavHotKey(.up, on: false)
    }
    func nav(_ delta: Int) { run("mcNav(\(delta))") }
    func clearSelection() { run("mcSetIndex(-1)") }
    func selected(_ done: @escaping (Int) -> Void) {
        web.evaluateJavaScript("mcSel()") { r, _ in done((r as? Int) ?? -1) }
    }
    func activate() { run("mcActivate(true)") }

    /// LaTeX → MathML (web/mc_mathml.js, chargé par la même page).
    func mathML(_ latex: String, _ done: @escaping (String?) -> Void) {
        let arg = String(data: try! JSONSerialization.data(withJSONObject: [latex]), encoding: .utf8)!
        let js = "mcToMathML(\(arg)[0])"
        let go = { self.web.evaluateJavaScript(js) { r, err in
            if let err = err { log("mcToMathML error: \(err)") }
            done(r as? String)
        } }
        if loaded { go() } else { pending = go }
    }

    private func run(_ js: String) {
        let go = { self.web.evaluateJavaScript(js, completionHandler: nil) }
        if loaded { go() } else { pending = go }
    }

    /// Sous la ligne du caret (coordonnées écran, origine en bas à gauche) ; au-dessus
    /// si on sort de l'écran.
    private func place(size: NSSize) {
        var origin = NSPoint(x: anchor.minX, y: anchor.minY - size.height - 4)
        if let screen = NSScreen.screens.first(where: { $0.frame.contains(anchor.origin) }) ?? NSScreen.main {
            let vf = screen.visibleFrame
            if origin.y < vf.minY { origin.y = anchor.maxY + 4 }
            origin.x = min(max(origin.x, vf.minX), vf.maxX - size.width)
        }
        panel.setFrame(NSRect(origin: origin, size: size), display: true)
    }

    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let s = message.body as? String else { return }
        if s == "loaded" {
            loaded = true
            pending?(); pending = nil
        } else if s.hasPrefix("size:"),
                  let d = s.dropFirst(5).data(using: .utf8),
                  let o = try? JSONSerialization.jsonObject(with: d) as? [String: Double],
                  let w = o["w"], let h = o["h"] {
            // La page envoie des pixels physiques (contrat de la coquille Rust).
            let k = panel.backingScaleFactor
            place(size: NSSize(width: ceil(w / k), height: ceil(h / k)))
        } else if s.hasPrefix("commit:"), let i = Int(s.dropFirst(7)) {
            hide()
            onCommit?(i)
        }
    }
}
