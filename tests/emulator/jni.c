// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
#include <jni.h>

JNIEXPORT jint JNICALL Java_org_proar_demo_Main_add(JNIEnv *env, jclass cls, jint a, jint b) {
    (void)env;
    (void)cls;
    return a + b;
}
