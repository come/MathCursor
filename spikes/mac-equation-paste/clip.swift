// Spike : une équation collée depuis le presse-papiers devient-elle une vraie
// équation dans Word Mac / Pages ? Outil jetable, sans dépendance.
//
//   swift clip.swift types                 liste les types du presse-papiers actuel
//   swift clip.swift dump <dossier>        enregistre chaque type dans un fichier
//   swift clip.swift replay <dossier>      remet un dump dans le presse-papiers
//   swift clip.swift put <variante>        met la formule de test, une seule variante
//   swift clip.swift list                  liste les variantes
//
// Formule de test : 1/2 + x^2 + sqrt(x+1)

import AppKit
import Foundation

let mathml = """
<math xmlns="http://www.w3.org/1998/Math/MathML"><mfrac><mn>1</mn><mn>2</mn></mfrac><mo>+</mo><msup><mi>x</mi><mn>2</mn></msup><mo>+</mo><msqrt><mi>x</mi><mo>+</mo><mn>1</mn></msqrt></math>
"""

func omml(_ ns: String) -> String {
    """
    <m:oMath\(ns)><m:f><m:num><m:r><m:t>1</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f><m:r><m:t>+</m:t></m:r><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup><m:r><m:t>+</m:t></m:r><m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e><m:r><m:t>x+1</m:t></m:r></m:e></m:rad></m:oMath>
    """
}

let ommlDocx = omml(" xmlns:m=\"http://schemas.openxmlformats.org/officeDocument/2006/math\"")

// HTML au format qu'émet Word lui-même (« Enregistrer en page Web ») : OMML dans
// un commentaire conditionnel msEquation, repli texte pour les autres lecteurs.
let ommlHtml = """
<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns:m="http://schemas.microsoft.com/office/2004/12/omml" xmlns="http://www.w3.org/TR/REC-html40"><head><meta charset="utf-8"></head><body><p class="MsoNormal"><!--[if gte msEquation 12]><m:oMathPara>\(omml(""))</m:oMathPara><![endif]--><![if !msEquation]>1/2+x²+√(x+1)<![endif]></p></body></html>
"""

// RTF avec groupe math (mots de contrôle \mmath / \moMath de la spec RTF 1.9.1).
let rtfOmml = """
{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Cambria Math;}}{\\mmathPr\\mmathFont0}\\pard {\\mmath{\\*\\moMath{\\mf{\\mnum{\\mr 1}}{\\mden{\\mr 2}}}{\\mr +}{\\msSup{\\me{\\mr x}}{\\msup{\\mr 2}}}{\\mr +}{\\mrad{\\mradPr{\\mdegHide on}}{\\mdeg}{\\me{\\mr x+1}}}}}\\par}
"""

let flatOpc = """
<?xml version="1.0" encoding="UTF-8" standalone="yes"?><?mso-application progid="Word.Document"?><pkg:package xmlns:pkg="http://schemas.microsoft.com/office/2006/xmlPackage"><pkg:part pkg:name="/_rels/.rels" pkg:contentType="application/vnd.openxmlformats-package.relationships+xml"><pkg:xmlData><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships></pkg:xmlData></pkg:part><pkg:part pkg:name="/word/document.xml" pkg:contentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"><pkg:xmlData><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body><w:p>\(omml(""))</w:p></w:body></w:document></pkg:xmlData></pkg:part></pkg:package>
"""

let latex = "\\frac{1}{2}+x^{2}+\\sqrt{x+1}"

typealias Variant = (name: String, desc: String, items: [(String, Data)])
func s(_ t: String) -> Data { t.data(using: .utf8)! }
let txt = NSPasteboard.PasteboardType.string.rawValue
let html = NSPasteboard.PasteboardType.html.rawValue
let rtf = NSPasteboard.PasteboardType.rtf.rawValue

let variants: [Variant] = [
    ("mathml-text", "MathML en texte brut (Word Windows le convertit)", [(txt, s(mathml))]),
    ("mathml-html", "MathML dans du HTML", [(html, s("<html><body>\(mathml)</body></html>"))]),
    ("mathml-type", "MathML sous ses types dédiés (public.mathml / MathML)", [
        ("public.mathml", s(mathml)), ("MathML", s(mathml)), ("MathML Presentation", s(mathml)), (txt, s(mathml))]),
    ("omml-html", "OMML dans le HTML façon Word (msEquation)", [(html, s(ommlHtml))]),
    ("omml-text", "OMML brut en texte", [(txt, s(ommlDocx))]),
    ("rtf-omml", "RTF avec groupe \\mmath", [(rtf, s(rtfOmml))]),
    ("flatopc", "Paquet Word Flat OPC (XML) sous plusieurs noms de type", [
        ("com.microsoft.word.flat-opc", s(flatOpc)), ("Microsoft Word XML", s(flatOpc)),
        ("Word XML Document", s(flatOpc)), (txt, s(flatOpc))]),
    ("latex-text", "LaTeX en texte (à coller DANS une zone d'équation Word)", [(txt, s(latex))]),
]

let pb = NSPasteboard.general
let args = CommandLine.arguments.dropFirst()

func fileName(_ type: String) -> String {
    type.map { $0.isLetter || $0.isNumber || $0 == "." || $0 == "-" ? $0 : "_" }.map(String.init).joined()
}

switch args.first {
case "types":
    for item in pb.pasteboardItems ?? [] {
        for t in item.types { print(t.rawValue, "\t", item.data(forType: t)?.count ?? 0, "octets") }
    }
case "dump":
    guard let dir = args.dropFirst().first else { print("dossier manquant"); exit(1) }
    let url = URL(fileURLWithPath: dir)
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    var index = ""
    for (i, item) in (pb.pasteboardItems ?? []).enumerated() {
        for t in item.types {
            guard let d = item.data(forType: t) else { continue }
            let f = "\(i)-\(fileName(t.rawValue))"
            try d.write(to: url.appendingPathComponent(f))
            index += "\(i)\t\(t.rawValue)\t\(f)\n"
        }
    }
    try index.write(to: url.appendingPathComponent("index.tsv"), atomically: true, encoding: .utf8)
    print(index, terminator: "")
case "replay":
    guard let dir = args.dropFirst().first else { print("dossier manquant"); exit(1) }
    let url = URL(fileURLWithPath: dir)
    let index = try String(contentsOf: url.appendingPathComponent("index.tsv"), encoding: .utf8)
    var items: [Int: NSPasteboardItem] = [:]
    for line in index.split(separator: "\n") {
        let c = line.split(separator: "\t").map(String.init)
        let d = try Data(contentsOf: url.appendingPathComponent(c[2]))
        let it = items[Int(c[0])!] ?? NSPasteboardItem()
        it.setData(d, forType: NSPasteboard.PasteboardType(c[1]))
        items[Int(c[0])!] = it
    }
    pb.clearContents()
    pb.writeObjects(items.keys.sorted().map { items[$0]! })
    print("rejoué :", items.count, "élément(s)")
case "put":
    guard let name = args.dropFirst().first, let v = variants.first(where: { $0.name == name }) else {
        print("variante inconnue (swift clip.swift list)"); exit(1)
    }
    pb.clearContents()
    let item = NSPasteboardItem()
    for (t, d) in v.items { item.setData(d, forType: NSPasteboard.PasteboardType(t)) }
    pb.writeObjects([item])
    print("presse-papiers :", v.name, "—", v.desc)
default:
    for v in variants { print(v.name.padding(toLength: 13, withPad: " ", startingAt: 0), v.desc) }
}
