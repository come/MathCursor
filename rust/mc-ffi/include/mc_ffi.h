// Export C du moteur MathCursor (rust/mc-ffi). Cf. src/lib.rs.
#pragma once
#ifdef __cplusplus
extern "C" {
#endif
char *mc_handle_line(const char *request);
void mc_free_string(char *s);
#ifdef __cplusplus
}
#endif
