package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/** PB-001: custom back handling in onBackPressed(). */
public class BackActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.press_back);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        Probe.report(this, "PB-001", "ready", "");
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        // Stays on screen, like an "unsaved changes" prompt would.
        Probe.report(this, "PB-001", "handled", "onBackPressed");
    }
}
