# Gradle (tools/proar_gradle.inq)

The `evlc-gradle` CI job compares proar_gradle's dependency list with Gradle's
own. It was red: 256 lines agree and 606 are missing from ours
(`../data/gradle-missing-deps.txt`, from a run of 9d0a578). Plugins add them;
no build file names them. Unit-test and instrumented-test classpaths account for 401.

Acceptance: `python3 -I tests/gradle/compare.py OURS GRADLE` prints `0 differ`.
Don't fill `ADDED_BY_PLUGINS` to silence lines. Teach proar_gradle the rule:
which plugin, under which condition, adds which artifact and version.

The step also fails for a second reason: proar_gradle reports **2 unresolved**
entries in CI and exits non-zero. So `0 differ` alone will not turn it green.
CI runs `compile.sh --init -vlc4` first; without that the 2 do not appear.
The log prints only the count, so print the output folder's unresolved lines
in CI to see them.

## Where the rules are (paths inside your evlc-ref.zip)

| Artifact or configuration | Source file |
|---|---|
| lint-gradle, androidLintTool | gradle-9.4.1/.../internal/lint/AndroidLintInputs.kt |
| kapt, annotation-processing-gradle | kotlin-gradle-plugin-2.2.10/.../internal/kapt/Kapt3KotlinGradleSubplugin.kt |
| kotlinCompilerPluginClasspath* | kotlin-gradle-plugin-2.2.10/.../plugin/AbstractKotlinPlugin.kt |
| parcelize | kotlin-gradle-plugin-2.2.10/.../targets/android/internal/ParcelizeSubplugin.kt |
| build-tools-impl | kotlin-gradle-plugin-2.2.10/.../internal/KotlinDependenciesManagement.kt |
| kspPluginClasspath*, symbol-processing | symbol-processing-gradle-plugin-2.3.6/.../KspSubplugin.kt |
| hilt-compiler, hiltAnnotationProcessor* | hilt-android-gradle-plugin-2.55/.../HiltGradlePlugin.kt |

Not found in the filtered sources: the databinding runtime libraries, the
unified test platform, and the serialization compiler plugin. The Compose and
serialization Gradle plugins were not downloaded.

## Task 2: the checksum step (done, a worked example)

It asked Maven Central for `kotlin-stdlib-VERSION.jar.sha256`, which returned
404. The first fix read the `.module` file instead and still got 404: the build
also resolves stdlib 1.7.10, which publishes neither file. Every version is now
checked against its published `.jar.sha1`, and against the `.module` SHA-256
where one exists. Lesson: print the value a URL is built from before changing
the URL.
