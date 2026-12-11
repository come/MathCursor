// Enregistre la source de saisie et l'active (sans la sélectionner).
import Carbon
import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL
print("register:", TISRegisterInputSource(url))
let props = [kTISPropertyBundleID as String: "com.mathcursor.inputmethod.MathCursorSpike"] as CFDictionary
let list = (TISCreateInputSourceList(props, true)?.takeRetainedValue() as? [TISInputSource]) ?? []
for s in list {
    let id = Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(s, kTISPropertyInputSourceID)).takeUnretainedValue()
    print("source:", id, "enable:", TISEnableInputSource(s))
}
