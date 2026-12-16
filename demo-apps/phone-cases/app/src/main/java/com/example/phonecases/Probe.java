package com.example.phonecases;

import android.app.Activity;
import android.util.Log;

/**
 * Writes one logcat line per check, which scripts/e2e/run-phone-e2e.ps1 reads:
 *   token=<run token> case=<recipe id> result=<outcome> detail=<extra>
 * The token comes from the intent, so the script only reads lines from its own run.
 */
final class Probe {
    static final String TAG = "MvpSyncE2E";

    private Probe() {
    }

    static void report(Activity activity, String id, String result, String detail) {
        String token = activity.getIntent().getStringExtra("token");
        String clean = detail == null ? "" : detail.replaceAll("\\s+", "_");
        Log.i(TAG, "token=" + token + " case=" + id + " result=" + result + " detail=" + clean);
    }

    static int dimen(Activity activity, String name) {
        int id = activity.getResources().getIdentifier(name, "dimen", "android");
        return id == 0 ? 0 : activity.getResources().getDimensionPixelSize(id);
    }
}
