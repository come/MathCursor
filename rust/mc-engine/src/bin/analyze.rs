//! Service moteur PERSISTANT piloté par les hôtes à processus (VSCode, LibreOffice).
//! Le registre (vocab/cultures) est bâti une fois au démarrage, puis chaque requête
//! répond en ~µs. Protocole stdio (parité ner-helper) :
//!
//!   stdin  : une requête par ligne  |  QUIT
//!   stdout : READY  puis 1 ligne JSON par requête
//!
//! Les verbes et le format des réponses sont décrits (et traités) dans
//! `mc_engine::service`, partagé avec l'export WASM (`mc-wasm`).

use mc_engine::reg;
use mc_engine::service::handle_line;
use std::io::{self, BufRead, Write};

fn main() {
    let _ = reg(); // bâtit le registre maintenant (warm-up déterministe)
    let stdin = io::stdin();
    let mut reader = stdin.lock(); // verrou unique (buffer conservé entre requêtes)
    let mut out = io::stdout();
    let _ = writeln!(out, "READY");
    let _ = out.flush();

    let mut line = String::new();
    loop {
        line.clear();
        match reader.read_line(&mut line) {
            Ok(0) => break, // EOF
            Ok(_) => {}
            Err(_) => break,
        }
        let trimmed = line.trim_end_matches(['\r', '\n']);
        if trimmed == "QUIT" {
            break;
        }
        let _ = writeln!(out, "{}", handle_line(trimmed));
        let _ = out.flush();
    }
}
