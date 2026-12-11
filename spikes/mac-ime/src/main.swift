// Spike S1/S2 (ADR 2026-12-11-Feat-macos-input-method-host) : méthode de saisie
// minimale, sans moteur.
//   S1 : frappes laissées à l'app et mémorisées ; Ctrl+Espace → panneau au caret
//        (position donnée par IMK) avec la fin du tampon. Tout est journalisé.
//   S2 : Entrée quand le panneau est ouvert → efface la sténo (retours arrière
//        simulés), colle une équation MathML de test (Cmd+V simulé), restaure le
//        presse-papiers.
// Journal : ~/Library/Logs/MathCursorSpike.log

import Cocoa
import InputMethodKit
import Carbon

let magic: Int64 = 0x4D43_5350  // marque nos événements simulés (« MCSP »)

func log(_ s: String) {
    let url = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Logs/MathCursorSpike.log")
    let line = "\(ISO8601DateFormatter().string(from: Date())) \(s)\n"
    if let h = try? FileHandle(forWritingTo: url) {
        h.seekToEndOfFile(); h.write(line.data(using: .utf8)!); try? h.close()
    } else {
        try? line.write(to: url, atomically: true, encoding: .utf8)
    }
}

let testMathML = """
<math xmlns="http://www.w3.org/1998/Math/MathML"><mfrac><mn>1</mn><mn>2</mn></mfrac><mo>+</mo><msup><mi>x</mi><mn>2</mn></msup></math>
"""

final class Panel {
    static let shared = Panel()
    private var panel: NSPanel?
    private var label: NSTextField?

    func show(text: String, at caret: NSRect) {
        if panel == nil {
            let p = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 320, height: 60),
                            styleMask: [.nonactivatingPanel, .borderless],
                            backing: .buffered, defer: false)
            p.level = .popUpMenu
            p.isOpaque = false
            p.backgroundColor = NSColor.windowBackgroundColor
            p.hasShadow = true
            p.hidesOnDeactivate = false
            let l = NSTextField(labelWithString: "")
            l.frame = NSRect(x: 10, y: 8, width: 300, height: 44)
            l.font = NSFont.systemFont(ofSize: 13)
            l.maximumNumberOfLines = 3
            p.contentView?.addSubview(l)
            panel = p; label = l
        }
        label?.stringValue = "MathCursor spike\nzone : « \(text) »  (Entrée = coller, Échap = fermer)"
        // Sous la ligne du caret (coordonnées écran, origine en bas à gauche).
        panel?.setFrameOrigin(NSPoint(x: caret.minX, y: caret.minY - 64))
        panel?.orderFrontRegardless()
    }

    func hide() { panel?.orderOut(nil) }
    var isVisible: Bool { panel?.isVisible ?? false }
}

func post(keyCode: CGKeyCode, flags: CGEventFlags = []) {
    let src = CGEventSource(stateID: .hidSystemState)
    for down in [true, false] {
        guard let e = CGEvent(keyboardEventSource: src, virtualKey: keyCode, keyDown: down) else { continue }
        e.flags = flags
        e.setIntegerValueField(.eventSourceUserData, value: magic)
        e.post(tap: .cghidEventTap)
    }
}

/// Copie complète du presse-papiers (tous les types de tous les éléments).
func snapshotPasteboard() -> [[(NSPasteboard.PasteboardType, Data)]] {
    (NSPasteboard.general.pasteboardItems ?? []).map { item in
        item.types.compactMap { t in item.data(forType: t).map { (t, $0) } }
    }
}

func restorePasteboard(_ snap: [[(NSPasteboard.PasteboardType, Data)]]) {
    let pb = NSPasteboard.general
    pb.clearContents()
    let items = snap.map { pairs -> NSPasteboardItem in
        let it = NSPasteboardItem()
        for (t, d) in pairs { it.setData(d, forType: t) }
        return it
    }
    if !items.isEmpty { pb.writeObjects(items) }
}

@objc(MathCursorInputController)
final class MathCursorInputController: IMKInputController {
    private var buffer = ""          // fin du texte tapé, telle que vue par l'IME
    private var zoneLength = 0       // longueur de la zone proposée au panneau

    override func recognizedEvents(_ sender: Any!) -> Int {
        Int(NSEvent.EventTypeMask([.keyDown, .flagsChanged]).rawValue)
    }

    override func activateServer(_ sender: Any!) {
        log("activateServer client=\(clientBundleId(sender))")
        buffer = ""
        activeController = self; activeClient = sender
    }

    override func deactivateServer(_ sender: Any!) {
        log("deactivateServer")
        Panel.shared.hide()
    }

    private func clientBundleId(_ sender: Any?) -> String {
        (sender as? IMKTextInput)?.bundleIdentifier() ?? "?"
    }

    override func handle(_ event: NSEvent!, client sender: Any!) -> Bool {
        guard let event = event, event.type == .keyDown else { return false }
        if event.cgEvent?.getIntegerValueField(.eventSourceUserData) == magic { return false }
        let mods = event.modifierFlags.intersection([.command, .control, .option, .shift])
        let chars = event.characters ?? ""
        if mods == .control { log("ctrl key code=\(event.keyCode) client=\(clientBundleId(sender))") }
        _ = chars
        activeController = self; activeClient = sender

        // Ctrl+Espace : déclencheur.
        if event.keyCode == 49 && mods == .control {
            trigger(sender)
            return true
        }
        if Panel.shared.isVisible {
            switch event.keyCode {
            case 53:  // Échap
                Panel.shared.hide(); return true
            case 36, 76:  // Entrée
                Panel.shared.hide(); commit(sender); return true
            default:
                Panel.shared.hide()
            }
        }
        // Tampon : caractères imprimables, retour arrière ; tout le reste le vide.
        if !mods.contains(.command) && !mods.contains(.control) {
            if event.keyCode == 51 {
                if !buffer.isEmpty { buffer.removeLast() }
            } else if let s = event.characters, !s.isEmpty,
                      s.unicodeScalars.allSatisfy({ !CharacterSet.controlCharacters.contains($0) && $0.value < 0xF700 }) {
                buffer += s
                if buffer.count > 200 { buffer.removeFirst(buffer.count - 200) }
            } else {
                buffer = ""
            }
        } else {
            buffer = ""
        }
        return false
    }

    func trigger(_ sender: Any!) {
        guard let client = sender as? IMKTextInput else { return }
        var rect = NSRect.zero
        client.attributes(forCharacterIndex: 0, lineHeightRectangle: &rect)
        let sel = client.selectedRange()
        // Zone de test : le dernier « mot » sans espace du tampon.
        let zone = String(buffer.split(separator: " ", omittingEmptySubsequences: false).last ?? "")
        zoneLength = zone.count
        log("TRIGGER client=\(clientBundleId(sender)) caretRect=\(rect) selectedRange=\(sel) buffer=\(buffer.debugDescription) zone=\(zone.debugDescription)")
        Panel.shared.show(text: zone, at: rect)
    }

    private func commit(_ sender: Any!) {
        let trusted = AXIsProcessTrustedWithOptions(
            [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
        log("COMMIT client=\(clientBundleId(sender)) zoneLength=\(zoneLength) axTrusted=\(trusted)")
        guard trusted else { return }
        let snap = snapshotPasteboard()
        let n = zoneLength
        DispatchQueue.main.async {
            for _ in 0..<n { post(keyCode: 51) }               // retour arrière
            let pb = NSPasteboard.general
            pb.clearContents()
            pb.setString(testMathML, forType: .string)
            post(keyCode: 9, flags: .maskCommand)                // Cmd+V
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
                restorePasteboard(snap)
                log("pasteboard restored (\(snap.count) item(s))")
            }
        }
        buffer = ""
    }
}

// Ctrl+Espace en raccourci global : Word traite les raccourcis Ctrl avant de
// transmettre la touche à la méthode de saisie (constaté dans le spike S1).
weak var activeController: MathCursorInputController?
var activeClient: Any?
var hotKeyRef: EventHotKeyRef?

func installHotKey() {
    var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
        DispatchQueue.main.async {
            log("HOTKEY active=\(activeController != nil)")
            activeController?.trigger(activeClient)
        }
        return noErr
    }, 1, &spec, nil, nil)
    let id = EventHotKeyID(signature: OSType(0x4D435350), id: 1)
    let st = RegisterEventHotKey(UInt32(kVK_Space), UInt32(controlKey), id, GetApplicationEventTarget(), 0, &hotKeyRef)
    log("RegisterEventHotKey ctrl+space status=\(st)")
}

let server = IMKServer(name: Bundle.main.infoDictionary?["InputMethodConnectionName"] as? String,
                       bundleIdentifier: Bundle.main.bundleIdentifier)
log("server started \(server != nil)")
installHotKey()
NSApplication.shared.run()
