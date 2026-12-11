// MathCursor pour macOS : méthode de saisie (Input Method Kit).
// ADR 2026-12-11-Feat-macos-input-method-host.
//
// Infrastructure : journal, frappes simulées, presse-papiers, raccourcis
// globaux, démarrage. Le comportement est dans Controller.swift (portage de
// l'add-in Word Windows), le pont Word dans WordBridge.swift.

import Carbon
import Cocoa
import InputMethodKit

let magic: Int64 = 0x4D43_4D43  // marque nos événements simulés

func log(_ s: String) {
    #if DEBUG
    let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/MathCursor.log")
    let line = "\(ISO8601DateFormatter().string(from: Date())) \(s)\n"
    if let h = try? FileHandle(forWritingTo: url) {
        h.seekToEndOfFile(); h.write(line.data(using: .utf8)!); try? h.close()
    } else {
        try? line.write(to: url, atomically: true, encoding: .utf8)
    }
    #endif
}

// MARK: - Événements simulés et presse-papiers

func post(keyCode: CGKeyCode, flags: CGEventFlags = []) {
    let src = CGEventSource(stateID: .hidSystemState)
    for down in [true, false] {
        guard let e = CGEvent(keyboardEventSource: src, virtualKey: keyCode, keyDown: down) else { continue }
        e.flags = flags
        e.setIntegerValueField(.eventSourceUserData, value: magic)
        e.post(tap: .cghidEventTap)
    }
}

typealias PasteboardSnapshot = [[(NSPasteboard.PasteboardType, Data)]]

func snapshotPasteboard() -> PasteboardSnapshot {
    (NSPasteboard.general.pasteboardItems ?? []).map { item in
        item.types.compactMap { t in item.data(forType: t).map { (t, $0) } }
    }
}

func restorePasteboard(_ snap: PasteboardSnapshot) {
    let pb = NSPasteboard.general
    pb.clearContents()
    let items = snap.map { pairs -> NSPasteboardItem in
        let it = NSPasteboardItem()
        for (t, d) in pairs { it.setData(d, forType: t) }
        return it
    }
    if !items.isEmpty { pb.writeObjects(items) }
}

// MARK: - Raccourci global Ctrl+Espace

weak var activeController: MathCursorInputController?
var activeClient: Any?
var hotKeyRef: EventHotKeyRef?

enum NavKey: UInt32 { case down = 2, up = 3 }
private let undoHotKeyId: UInt32 = 4
private var undoKeyRef: EventHotKeyRef?

/// Code de la touche qui tape `ch` dans la disposition courante (Cmd+Z doit
/// suivre la lettre Z de l'AZERTY, pas la position QWERTY).
func keyCode(for ch: Character) -> Int? {
    guard let src = TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue(),
          let ptr = TISGetInputSourceProperty(src, kTISPropertyUnicodeKeyLayoutData) else { return nil }
    let data = Unmanaged<CFData>.fromOpaque(ptr).takeUnretainedValue() as Data
    return data.withUnsafeBytes { raw -> Int? in
        guard let layout = raw.baseAddress?.assumingMemoryBound(to: UCKeyboardLayout.self) else { return nil }
        for code in 0..<128 {
            var dead: UInt32 = 0, len = 0
            var chars = [UniChar](repeating: 0, count: 4)
            if UCKeyTranslate(layout, UInt16(code), UInt16(kUCKeyActionDown), 0, UInt32(LMGetKbdType()),
                              OptionBits(kUCKeyTranslateNoDeadKeysBit), &dead, 4, &len, &chars) == noErr,
               len == 1, Character(UnicodeScalar(chars[0])!) == ch { return code }
        }
        return nil
    }
}

/// Cmd+Z pris par MathCursor juste après une conversion (Ctrl+Z en un temps).
func setUndoHotKey(_ on: Bool) {
    if on, undoKeyRef == nil, let code = keyCode(for: "z") {
        let id = EventHotKeyID(signature: OSType(0x4D434D43), id: undoHotKeyId)
        RegisterEventHotKey(UInt32(code), UInt32(cmdKey), id, GetApplicationEventTarget(), 0, &undoKeyRef)
    } else if !on, let ref = undoKeyRef {
        UnregisterEventHotKey(ref)
        undoKeyRef = nil
    }
}
private var navKeyRefs: [UInt32: EventHotKeyRef] = [:]

/// ↑/↓ en raccourcis système tant que la popup en a besoin : comme Ctrl+Espace,
/// Word garde les flèches pour lui et ne les passe pas à la méthode de saisie.
func setNavHotKey(_ key: NavKey, on: Bool) {
    if on {
        guard navKeyRefs[key.rawValue] == nil else { return }
        var ref: EventHotKeyRef?
        let id = EventHotKeyID(signature: OSType(0x4D434D43), id: key.rawValue)
        let code = key == .down ? kVK_DownArrow : kVK_UpArrow
        if RegisterEventHotKey(UInt32(code), 0, id, GetApplicationEventTarget(), 0, &ref) == noErr, let ref = ref {
            navKeyRefs[key.rawValue] = ref
        }
    } else if let ref = navKeyRefs.removeValue(forKey: key.rawValue) {
        UnregisterEventHotKey(ref)
    }
}

func installHotKey() {
    var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
        var hk = EventHotKeyID()
        GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
                          nil, MemoryLayout<EventHotKeyID>.size, nil, &hk)
        DispatchQueue.main.async {
            switch hk.id {
            case NavKey.down.rawValue: activeController?.arrow(1)
            case NavKey.up.rawValue: activeController?.arrow(-1)
            case undoHotKeyId: activeController?.undoLastConversion()
            default: activeController?.trigger(activeClient)
            }
        }
        return noErr
    }, 1, &spec, nil, nil)
    // Ctrl+Espace n'est pris que si Word ou Pages est au premier plan ; ailleurs
    // il reste aux autres applications.
    var autocorrectDone = false
    func sync(_ app: NSRunningApplication?) {
        setTriggerHotKey(isSupportedApp(app?.bundleIdentifier))
        if app?.bundleIdentifier != wordBundleId { setUndoHotKey(false) }
        // Comme l'add-in Windows au démarrage : options d'autocorrection qui
        // déforment la sténo coupées, une fois par session, Word au premier plan.
        if app?.bundleIdentifier == wordBundleId && !autocorrectDone {
            autocorrectDone = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { WordBridge.disableInterferingAutocorrect() }
        }
    }
    sync(NSWorkspace.shared.frontmostApplication)
    NSWorkspace.shared.notificationCenter.addObserver(
        forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { note in
        sync(note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)
    }
}

func setTriggerHotKey(_ on: Bool) {
    if on, hotKeyRef == nil {
        let id = EventHotKeyID(signature: OSType(0x4D434D43), id: 1)
        let st = RegisterEventHotKey(UInt32(kVK_Space), UInt32(controlKey), id, GetApplicationEventTarget(), 0, &hotKeyRef)
        log("ctrl+space pris (status=\(st))")
    } else if !on, let ref = hotKeyRef {
        UnregisterEventHotKey(ref)
        hotKeyRef = nil
        log("ctrl+space rendu")
        DispatchQueue.main.async { if Popup.shared.isVisible { Popup.shared.hide() } }
    }
}

let wordBundleId = "com.microsoft.Word"
let pagesBundleId = "com.apple.Pages"
func isSupportedApp(_ id: String?) -> Bool { id == wordBundleId || id == pagesBundleId }

// `MathCursor --register` (installateur .pkg) : enregistre et active la source
// de saisie pour l'utilisateur courant, puis quitte. macOS refuse de la
// sélectionner par programme : l'utilisateur l'ajoute dans Réglages > Clavier.
if CommandLine.arguments.contains("--register") {
    let st = TISRegisterInputSource(Bundle.main.bundleURL as CFURL)
    let props = [kTISPropertyBundleID as String: Bundle.main.bundleIdentifier ?? ""] as CFDictionary
    for src in (TISCreateInputSourceList(props, true)?.takeRetainedValue() as? [TISInputSource]) ?? [] {
        _ = TISEnableInputSource(src)
    }
    print("register: \(st)")
    exit(st == noErr ? 0 : 1)
}

let server = IMKServer(name: Bundle.main.infoDictionary?["InputMethodConnectionName"] as? String,
                       bundleIdentifier: Bundle.main.bundleIdentifier)
log("server started \(server != nil)")
installHotKey()
_ = Popup.shared  // charge la page (KaTeX) tout de suite
_ = Ner.shared    // démarre le détecteur (≈ 1 s) en arrière-plan
#if DEBUG
Popup.shared.mathML("\\frac{1}{2}+x^{2}\\in ]-2;3[") { log("selftest mathml: \($0 ?? "nil")") }
#endif
NSApplication.shared.run()
