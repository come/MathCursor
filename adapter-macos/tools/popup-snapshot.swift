// Capture de la popup (page web partagée + CSS hôte) en PNG, pour revoir le
// design sans passer par Word.
//   popup-snapshot <dossier web> <render-js> <out.png> [css hôte]
import Cocoa
import WebKit

let a = CommandLine.arguments
let dir = URL(fileURLWithPath: a[1])
final class Snap: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    let web: WKWebView
    override init() {
        let cfg = WKWebViewConfiguration()
        cfg.userContentController.addUserScript(WKUserScript(source: "window.ipc={postMessage:function(s){window.webkit.messageHandlers.mc.postMessage(String(s));}};", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        if a.count > 4, let css = try? String(contentsOfFile: a[4], encoding: .utf8) {
            let js = "document.addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');s.textContent=\(String(data: try! JSONSerialization.data(withJSONObject: [css]), encoding: .utf8)!)[0];document.head.appendChild(s);});"
            cfg.userContentController.addUserScript(WKUserScript(source: js, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 420, height: 400), configuration: cfg)
        super.init()
        cfg.userContentController.add(self, name: "mc")
        web.loadFileURL(dir.appendingPathComponent("index.html"), allowingReadAccessTo: dir)
    }
    func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage) {
        guard let s = m.body as? String else { return }
        if s == "loaded" {
            web.evaluateJavaScript(a[2]) { _, e in if let e = e { print(e) } }
        } else if s.hasPrefix("size:") {
            let o = try! JSONSerialization.jsonObject(with: s.dropFirst(5).data(using: .utf8)!) as! [String: Double]
            let k = NSScreen.main?.backingScaleFactor ?? 2  // la page envoie des pixels physiques
            web.setFrameSize(NSSize(width: o["w"]! / k, height: o["h"]! / k))
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                self.web.takeSnapshot(with: nil) { img, _ in
                    let rep = NSBitmapImageRep(data: img!.tiffRepresentation!)!
                    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[3]))
                    exit(0)
                }
            }
        }
    }
}
let s = Snap(); _ = s
let win = NSWindow(contentRect: s.web.frame, styleMask: [.borderless], backing: .buffered, defer: false)
win.contentView = s.web
RunLoop.main.run()
