package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.view.KeyEvent;
import android.widget.TextView;

/** PB-002: custom back handling through KEYCODE_BACK key events. */
public class KeyBackActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.press_back);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        Probe.report(this, "PB-002", "ready", "");
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            Probe.report(this, "PB-002", "handled", "onKeyDown");
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }
}
