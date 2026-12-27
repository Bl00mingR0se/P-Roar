// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
#include <android/log.h>
#include <android/native_activity.h>

void ANativeActivity_onCreate(ANativeActivity *activity, void *saved, size_t size) {
    (void)activity;
    (void)saved;
    (void)size;
    __android_log_print(ANDROID_LOG_INFO, "PROAR", "PROAR_NATIVE_OK");
}
