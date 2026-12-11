// Détecteur de zone math (rust/mc-ner) en processus séparé, comme LibreOffice
// et VS Code : protocole ligne sur stdin/stdout.
//   DETECT\t<caret u16>\t<texte>  →  ZONE\t<début>\t<fin>  |  NONE
// Binaire et modèle embarqués dans l'app (Resources/bin/mc-ner,
// Resources/models/latest). Absents ou en échec : autodétection indisponible,
// Ctrl+Espace marche sans.

import Foundation

final class Ner {
    static let shared = Ner()

    private var proc: Process?
    private var input: FileHandle?
    private var output: FileHandle?
    private var buffer = Data()
    private let queue = DispatchQueue(label: "mathcursor.ner")
    private(set) var available = false

    private init() {
        queue.async { self.start() }
    }

    private func start() {
        guard let res = Bundle.main.resourceURL else { return }
        let exe = res.appendingPathComponent("bin/mc-ner")
        let model = res.appendingPathComponent("models/latest")
        guard FileManager.default.isExecutableFile(atPath: exe.path),
              FileManager.default.fileExists(atPath: model.appendingPathComponent("model_quantized.onnx").path) else {
            log("NER: binaire ou modèle absent, autodétection indisponible")
            return
        }
        let p = Process()
        p.executableURL = exe
        p.arguments = [model.path]
        let inPipe = Pipe(), outPipe = Pipe()
        p.standardInput = inPipe
        p.standardOutput = outPipe
        p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { log("NER: lancement impossible \(error)"); return }
        proc = p; input = inPipe.fileHandleForWriting; output = outPipe.fileHandleForReading
        if readLine(timeout: 15) == "READY" {
            available = true
            log("NER: prêt")
        } else {
            log("NER: pas de READY")
            p.terminate()
        }
    }

    /// Ligne suivante du processus (bloquant, sur `queue`).
    private func readLine(timeout: TimeInterval) -> String? {
        guard let out = output else { return nil }
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if let nl = buffer.firstIndex(of: 0x0A) {
                let line = String(data: buffer[buffer.startIndex..<nl], encoding: .utf8)
                buffer.removeSubrange(buffer.startIndex...nl)
                return line
            }
            let chunk = out.availableData  // bloque jusqu'à des données ou EOF
            if chunk.isEmpty { return nil }
            buffer.append(chunk)
        }
        return nil
    }

    /// Zone [début, fin) en unités UTF-16 de `text`, ou nil. Rappel sur le fil principal.
    func detect(_ text: String, caret: Int, _ done: @escaping ((Int, Int)?) -> Void) {
        queue.async {
            var zone: (Int, Int)?
            if self.available, let input = self.input {
                // Une ligne par requête : pas de tabulation ni de saut de ligne dans le texte.
                let clean = text.replacingOccurrences(of: "\t", with: " ")
                    .replacingOccurrences(of: "\n", with: " ").replacingOccurrences(of: "\r", with: " ")
                input.write("DETECT\t\(caret)\t\(clean)\n".data(using: .utf8)!)
                if let r = self.readLine(timeout: 2) {
                    let f = r.split(separator: "\t")
                    if f.count == 3, f[0] == "ZONE", let s = Int(f[1]), let e = Int(f[2]) { zone = (s, e) }
                } else {
                    self.available = false
                    log("NER: pas de réponse, autodétection coupée")
                }
            }
            DispatchQueue.main.async { done(zone) }
        }
    }
}
