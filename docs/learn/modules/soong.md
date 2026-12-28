# Soong and APEX

`proar_soong` / `proar --aosp` build: cc_binary, cc_test (gtest: false),
cc_library (static), cc_library_static, cc_library_headers, genrule,
cc_genrule, filegroup, prebuilt_etc, sh_binary. Others halt.

Where the missing ones are defined (in aosp-ref):

| Module types | File |
|---|---|
| java_library, java_binary, java_defaults | soong/java/java.go |
| android_app | soong/java/app.go |
| android_library | soong/java/aar.go |
| rust_binary | soong/rust/binary.go |
| rust_library | soong/rust/library.go |
| rust_defaults | soong/rust/rust.go |
| aidl_library | soong/aidl_library/aidl_library.go |
| aidl_interface | aidl/build/aidl_interface.go |
| apex, apex_defaults | soong/apex/apex.go |
| apex_key | soong/apex/key.go |

All registered names: `../data/soong-module-types.txt`. `proar_apex` only
frames a container; `apex/apexer` shows how a real one is assembled.

Add one type at a time: properties it reads, commands it runs, outputs. Compare
with what Soong builds from the same small Android.bp. The `*_test.go` files
are good small examples.
