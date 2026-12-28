# AIDL (tools/proar_aidl.inq)

Today: a lexer, keyword classifier, method counter and transaction ids. It does
not generate Java.

EVLC needs three files:

- application/donations/src/main/aidl/com/android/vending/billing/IInAppBillingService.aidl
- application/vlc-android/src/org/videolan/vlc/IDebugLogService.aidl
- application/vlc-android/src/org/videolan/vlc/IDebugLogServiceCallback.aidl

Not in your zip: the compiler's C++ sources and any expected Java output (the
download script skipped `.java` and `.cpp`). Get the whole repository:

    git -C ~/aosp-ref/aidl sparse-checkout disable

Then take expected output from a real `aidl` run (the Android SDK build-tools
on a CI runner include it) and match the Parcel writes and reads, transaction
codes and descriptor string. Test by compiling ours and theirs with javac, and
have a client from one call a server from the other.

`aidl_interface` in Android.bp is a separate job: see `aidl/build/*.go` in
aosp-ref and [soong.md](soong.md).
