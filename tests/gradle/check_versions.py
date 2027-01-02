#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# What a plugin adds on its own must carry the project's versions, never ones
# written into proar_gradle. A small project with versions unlike EVLC's is read;
# then one that names no version must halt.
#   check_versions.py PROAR_GRADLE        (PROAR_EMU=qemu-aarch64 off ARM64)
import os, shutil, subprocess, sys, tempfile

CATALOG = """[versions]
agp = "8.7.2"
kotlin = "2.0.21"
ksp = "2.0.21-1.0.28"
hilt = "2.52"
[plugins]
android-application = { id = "com.android.application", version.ref = "agp" }
kotlin-android = { id = "org.jetbrains.kotlin.android", version.ref = "kotlin" }
kotlin-compose = { id = "org.jetbrains.kotlin.plugin.compose", version.ref = "kotlin" }
ksp = { id = "com.google.devtools.ksp", version.ref = "ksp" }
hilt = { id = "com.google.dagger.hilt.android", version.ref = "hilt" }
"""
BUILD = """plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
    id("kotlin-parcelize")
    id("kotlin-kapt")
}
android {
    namespace = "t.versions"
    buildFeatures {
        dataBinding = true
        viewBinding = true
    }
}
"""
# artifact -> the one version every line naming it must carry
WANT = {
    "com.android.tools.lint:lint-gradle": "31.7.2",
    "com.android.tools.utp:gradle-work-action": "31.7.2",
    "androidx.databinding:databinding-compiler": "8.7.2",
    "androidx.databinding:databinding-runtime": "8.7.2",
    "androidx.databinding:viewbinding": "8.7.2",
    "com.google.devtools.ksp:symbol-processing": "2.0.21-1.0.28",
    "com.google.devtools.ksp:symbol-processing-api": "2.0.21-1.0.28",
    "com.google.dagger:hilt-compiler": "2.52",
    "org.jetbrains.kotlin:kotlin-compose-compiler-plugin-embeddable": "2.0.21",
    "org.jetbrains.kotlin:kotlin-parcelize-compiler": "2.0.21",
    "org.jetbrains.kotlin:kotlin-parcelize-runtime": "2.0.21",
    "org.jetbrains.kotlin:kotlin-annotation-processing-gradle": "2.0.21",
}

def write(root, name, text):
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)

def read(tool, root):
    out = os.path.join(root, "out")
    run = os.environ.get("PROAR_EMU", "").split() + [os.path.abspath(tool), "read", root, "-o", out]
    done = subprocess.run(run, capture_output=True, text=True, timeout=120)
    return done, out

def main():
    tool, bad = sys.argv[1], []
    root = tempfile.mkdtemp(prefix="proar-versions-")
    try:
        write(root, "settings.gradle.kts", 'include(":app")\n')
        write(root, "gradle/libs.versions.toml", CATALOG)
        write(root, "app/build.gradle.kts", BUILD)
        done, out = read(tool, root)
        seen = {}
        if done.returncode != 0:
            bad.append("read failed: " + done.stderr)
        else:
            with open(os.path.join(out, "app.pgm")) as f:
                for line in f:
                    words = line.split()
                    if len(words) == 4 and words[:1] == ["dep"] and words[2] == "maven":
                        module, _, version = words[3].rpartition(":")
                        seen.setdefault(module, set()).add(version)
            for module, version in sorted(WANT.items()):
                if seen.get(module) != {version}:
                    bad.append("%s: want %s, got %s" % (module, version, sorted(seen.get(module, []))))
        # no version anywhere: stop, do not guess one
        write(root, "gradle/libs.versions.toml", "[versions]\n")
        write(root, "app/build.gradle.kts", 'plugins {\n    id("com.android.application")\n}\n')
        done, _ = read(tool, root)
        if done.returncode == 0 or "cannot tell which version" not in done.stderr:
            bad.append("a project naming no version did not halt: %d %s" % (done.returncode, done.stderr))
    finally:
        shutil.rmtree(root)
    for b in bad:
        print("BAD", b)
    print("VERSIONS %s bad=%d (%d libraries)" % ("OK" if not bad else "FAIL", len(bad), len(WANT)))
    return 1 if bad else 0

sys.exit(main())
