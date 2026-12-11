// swift select.swift <inputSourceID> : sélectionne la source de saisie.
import Carbon
let id = CommandLine.arguments[1]
let list = (TISCreateInputSourceList([kTISPropertyInputSourceID as String: id] as CFDictionary, true)?.takeRetainedValue() as? [TISInputSource]) ?? []
for s in list { print(id, "select:", TISSelectInputSource(s)) }
let cur = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
print("courant:", Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(cur, kTISPropertyInputSourceID)).takeUnretainedValue())
