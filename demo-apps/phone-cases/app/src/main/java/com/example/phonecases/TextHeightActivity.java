package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/**
 * TXT-001: two lines of Burmese text, one with elegantTextHeight off and one
 * with it on. If both get the same height, the setting is being ignored.
 */
public class TextHeightActivity extends Activity {

    private boolean reported;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_text);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus || reported) {
            return;
        }
        reported = true;
        TextView compact = findViewById(R.id.compact);
        TextView elegant = findViewById(R.id.elegant);
        int c = compact.getHeight();
        int e = elegant.getHeight();
        Probe.report(this, "TXT-001", c == e ? "ignored" : "applied",
                "compactHeight=" + c + ",elegantHeight=" + e
                        + ",compactFlag=" + compact.getPaint().isElegantTextHeight());
    }
}
