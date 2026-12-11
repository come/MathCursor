import Carbon
let list = (TISCreateInputSourceList([kTISPropertyBundleID as String: "com.mathcursor.inputmethod.MathCursor"] as CFDictionary, true)?.takeRetainedValue() as? [TISInputSource]) ?? []
func b(_ s: TISInputSource, _ k: CFString) -> Bool { guard let p = TISGetInputSourceProperty(s, k) else { return false }; return CFBooleanGetValue(Unmanaged<CFBoolean>.fromOpaque(p).takeUnretainedValue()) }
for s in list {
  let id = Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(s, kTISPropertyInputSourceID)).takeUnretainedValue()
  let cat = Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(s, kTISPropertyInputSourceCategory)).takeUnretainedValue()
  print(id, cat, "enabled", b(s,kTISPropertyInputSourceIsEnabled), "selectCapable", b(s,kTISPropertyInputSourceIsSelectCapable), "enableCapable", b(s,kTISPropertyInputSourceIsEnableCapable))
  if b(s,kTISPropertyInputSourceIsSelectCapable) { print(" select:", TISSelectInputSource(s)) }
}
