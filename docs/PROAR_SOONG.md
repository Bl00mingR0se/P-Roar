# `proar_soong` v3.2 — Pure Inquisition Android.bp → `build.ninja` Frontend

Pure Inquisition (`.inq`) 64-bit ARM replacement for Soong's Blueprint front-end, emitting deterministic `build.ninja` manifests for `proar_ninja`.

## Supported Module Types
- **C / C++:** `cc_binary`, `cc_test` (`gtest: false`), `cc_library`, `cc_library_static`, `cc_library_shared` (`out_soong/lib/lib<stem>.so`), `cc_library_headers`.
  - Sources: `.c` (`rule cc` via `proar_cc1`), `.cpp` / `.cc` / `.cxx` (`rule cxx` via `proar_cxx`), `.h` / `.hpp` headers.
  - Flags & deps: `cflags`, `conlyflags`, `cppflags`, `ldflags`, `static_libs`, `whole_static_libs`, `shared_libs`, `header_libs`, `generated_headers`, `generated_sources`.
- **Java / Kotlin / Android:** `java_library`, `android_library` (`out_soong/java/<name>.dex`), `android_app` (`out_soong/apk/<name>.apk`).
  - Emits `rule proar_dex` and `rule proar_apk` invoking sibling tools `proar_jc`, `proar_dex`, `proar_aapt`, and `proar_sign` in the same folder as `proar_soong`.
- **Build & Install Helpers:** `genrule`, `cc_genrule`, `filegroup`, `prebuilt_etc`, `sh_binary`, plus `*_defaults`, `package`, `license`, `license_kind`, `soong_namespace`.
- **Language Features:** defaults inheritance, variables, globs, subdirs, `arm64`/`android` variants, strict 64-bit enforcement (rejects `compile_multilib: "32"`).

## Known Remaining Gaps
- `select(...)` / `soong_config_module_type` conditionals are not implemented yet.
- Static libraries link all object files directly (no `.a` archive member selection yet).
- `gtest: true` requires a C++ gtest dependency.
- `system_shared_libs` is explicitly rejected until sysroot shared linking lands.
- Companion tool CLI flags in `rule cxx`, `rule link_shared`, `rule proar_dex`, and `rule proar_apk` should be verified against your installed `proar_cxx`, `proar_cc1`, `proar_jc`, `proar_dex`, `proar_aapt`, and `proar_sign` binaries.
