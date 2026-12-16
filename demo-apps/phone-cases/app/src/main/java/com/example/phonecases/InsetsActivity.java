package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.ListView;

import java.util.ArrayList;

/**
 * E2E-010 / E2E-020: checks whether the title sits under the status bar or the
 * button under the navigation bar. E2E-011 / E2E-012: the bar colour calls,
 * which the script screenshots for a manual look.
 */
public class InsetsActivity extends Activity {

    private boolean reported;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_insets);
        getWindow().setStatusBarColor(getColor(R.color.brand));

        ArrayList<String> items = new ArrayList<>();
        for (int i = 1; i <= 20; i++) {
            items.add(getString(R.string.item, i));
        }
        ListView list = findViewById(R.id.items);
        list.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, items));
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus || reported) {
            return;
        }
        reported = true;
        View title = findViewById(R.id.title);
        View add = findViewById(R.id.add);
        int[] t = new int[2];
        int[] b = new int[2];
        title.getLocationOnScreen(t);
        add.getLocationOnScreen(b);
        int buttonBottom = b[1] + add.getHeight();
        int screenHeight = getWindowManager().getCurrentWindowMetrics().getBounds().height();
        int statusBar = Probe.dimen(this, "status_bar_height");
        boolean underStatus = t[1] < statusBar;
        boolean underNav = buttonBottom >= screenHeight;
        String detail = "titleTop=" + t[1] + ",statusBar=" + statusBar
                + ",buttonBottom=" + buttonBottom + ",screen=" + screenHeight;
        Probe.report(this, "E2E-010", underStatus || underNav ? "overlap" : "clear", detail);
    }
}
