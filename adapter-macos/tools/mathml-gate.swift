// Porte du module LaTeX → MathML (web/mc_mathml.js) : exécute le module dans
// WebKit (même moteur que la popup) sur un corpus et compare au MathML de
// référence, celui validé dans Word Mac (753/753 équations, structure attendue,
// cf. spikes/mac-equation-paste/README.md).
//
//   swiftc -o /tmp/mathml-gate tools/mathml-gate.swift -framework WebKit -framework Cocoa
//   /tmp/mathml-gate <dossier web (katex/ + mc_mathml.js)> <reference.json>
//
// reference.json : [{"latex": "...", "mathml": "..."}]. Code retour 0 si tout
// est identique.

import Cocoa
import WebKit

let args = CommandLine.arguments
guard args.count == 3 else { print("usage: mathml-gate <web dir> <reference.json>"); exit(2) }
let webDir = URL(fileURLWithPath: args[1])
let refs = (try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: args[2])))) as! [[String: Any]]

final class Gate: NSObject, WKNavigationDelegate {
    let web: WKWebView
    override init() {
        let cfg = WKWebViewConfiguration()
        web = WKWebView(frame: .zero, configuration: cfg)
        super.init()
        web.navigationDelegate = self
        let html = """
        <!DOCTYPE html><html><head><meta charset="utf-8">
        <script src="katex/katex.min.js"></script><script src="mc_mathml.js"></script>
        </head><body></body></html>
        """
        web.loadHTMLString(html, baseURL: webDir.appendingPathComponent("/"))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        let latex = refs.map { $0["latex"] as! String }
        let json = String(data: try! JSONSerialization.data(withJSONObject: latex), encoding: .utf8)!
        let refsJSON = String(data: try! JSONSerialization.data(withJSONObject: refs.map { $0["mathml"] as! String }), encoding: .utf8)!
        // Référence normalisée par le même sérialiseur XML (<x></x> ≡ <x/>).
        // Ordre des attributs normalisé aussi (sans effet sur le sens).
        let canon = "function (s) { var d = new DOMParser().parseFromString(s, 'application/xml'); d.querySelectorAll('*').forEach(function (e) { var a = Array.prototype.slice.call(e.attributes).filter(function (x) { return x.name !== 'xmlns'; }).map(function (x) { return [x.name, x.value]; }).sort(); a.forEach(function (x) { e.removeAttribute(x[0]); }); a.forEach(function (x) { e.setAttribute(x[0], x[1]); }); }); return new XMLSerializer().serializeToString(d); }"
        web.evaluateJavaScript("(function () { var c = \(canon); var refs = \(refsJSON); return JSON.stringify(\(json).map(function (l, i) { var g = mcToMathML(l); return [g === null ? null : c(g), c(refs[i])]; })); })()") { r, err in
            if let err = err { print("erreur JS : \(err)"); exit(2) }
            let out = (try! JSONSerialization.jsonObject(with: (r as! String).data(using: .utf8)!)) as! [Any]
            var fails = 0
            for (i, ref) in refs.enumerated() {
                let pair = out[i] as! [Any]
                let got = pair[0] as? String ?? "nil"
                if got != pair[1] as! String {
                    fails += 1
                    if fails <= 10 {
                        print("✗ \(ref["latex"]!)\n  attendu : \(ref["mathml"]!)\n  obtenu  : \(got)")
                    }
                }
            }
            print("\(refs.count - fails)/\(refs.count) identiques au MathML validé dans Word")
            exit(fails == 0 ? 0 : 1)
        }
    }
}

let gate = Gate()
_ = gate
RunLoop.main.run()
