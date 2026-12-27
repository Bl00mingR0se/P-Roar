// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
package org.proar.demo;

import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.widget.TextView;
import java.util.Arrays;

/** Uses a resource, a record, a lambda, Kotlin with its library, and native code. */
public class Main extends Activity {
    static {
        System.loadLibrary("proardemo");
    }

    static native int add(int a, int b);

    record Sum(int a, int b) {
        int total() {
            return add(a, b);
        }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        TextView view = new TextView(this);
        Runnable report = () -> {
            String line = "PROAR_OK sum=" + new Sum(2, 3).total()
                    + " text=" + getString(R.string.greeting)
                    + " kt=" + GreetingKt.join(Arrays.asList("a", "b"));
            view.setText(line);
            Log.i("PROAR", line);
        };
        report.run();
        setContentView(view);
    }
}
