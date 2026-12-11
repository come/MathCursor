// swift register.swift <bundle.app> <bundleId> : enregistre la source de saisie
// auprès de macOS. (L'activation par programme est refusée par macOS pour une
// méthode de saisie tierce : l'utilisateur l'ajoute dans Réglages > Clavier.)
import Carbon
import Foundation
let url = URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL
print("register:", TISRegisterInputSource(url))
let props = [kTISPropertyBundleID as String: CommandLine.arguments[2]] as CFDictionary
for s in (TISCreateInputSourceList(props, true)?.takeRetainedValue() as? [TISInputSource]) ?? [] {
    _ = TISEnableInputSource(s)
}
