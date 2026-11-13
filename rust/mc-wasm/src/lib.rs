// MathCursor: capturing mathematical intent from linear keyboard input.
// Copyright (C) 2026  Côme de Percin
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

//! Export WASM du moteur : le protocole ligne de `mc_engine::service`, appelé
//! depuis JS sans wasm-bindgen.
//!
//!   ptr = mc_alloc(len)     réserve `len` octets ; JS y écrit la requête UTF-8
//!   mc_handle(ptr, len)     traite la requête (et libère son tampon) ; renvoie un
//!                           pointeur sur [u32 longueur, petit-boutiste][octets UTF-8]
//!   mc_free(ptr, len)       libère la réponse (len = 4 + longueur lue)
//!
//! Un panic du moteur est un trap côté WASM : le chargeur JS le rattrape et
//! ré-instancie le module (la mémoire d'une instance piégée n'est plus fiable).

use std::alloc::{alloc, dealloc, Layout};

fn layout(len: usize) -> Layout {
    Layout::from_size_align(len.max(1), 4).expect("layout")
}

#[no_mangle]
pub extern "C" fn mc_alloc(len: usize) -> *mut u8 {
    unsafe { alloc(layout(len)) }
}

/// # Safety
/// `ptr` doit venir de `mc_alloc(len)` ou de `mc_handle` (avec len = 4 + longueur).
#[no_mangle]
pub unsafe extern "C" fn mc_free(ptr: *mut u8, len: usize) {
    if !ptr.is_null() {
        dealloc(ptr, layout(len));
    }
}

/// # Safety
/// `ptr` doit venir de `mc_alloc(len)` et contenir `len` octets initialisés.
#[no_mangle]
pub unsafe extern "C" fn mc_handle(ptr: *mut u8, len: usize) -> *mut u8 {
    let request = String::from_utf8_lossy(std::slice::from_raw_parts(ptr, len)).into_owned();
    dealloc(ptr, layout(len));
    let line = request.trim_end_matches(['\r', '\n']);
    let response = mc_engine::service::handle_line(line);
    let bytes = response.as_bytes();
    let out = alloc(layout(4 + bytes.len()));
    std::ptr::copy_nonoverlapping((bytes.len() as u32).to_le_bytes().as_ptr(), out, 4);
    std::ptr::copy_nonoverlapping(bytes.as_ptr(), out.add(4), bytes.len());
    out
}
