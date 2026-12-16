package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/**
 * PB-003: the same back handling as PB-001, but the manifest switches
 * predictive back off for this activity, so onBackPressed() should still run.
 */
public class OptOutBackActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.press_back);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        Probe.report(this, "PB-003", "ready", "");
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        Probe.report(this, "PB-003", "handled", "onBackPressed");
    }
}
