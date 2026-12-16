package com.example.phonecases;

import android.app.Activity;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.os.Bundle;
import android.view.DisplayCutout;
import android.view.View;
import android.view.WindowManager;

/**
 * E2E-013: asks for the "never" cutout mode in landscape, where the camera
 * cutout sits on a short edge, and checks whether the label runs under it.
 */
public class CutoutActivity extends Activity {

    private boolean reported;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_NEVER;
        getWindow().setAttributes(lp);
        setContentView(R.layout.activity_cutout);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus || reported
                || getResources().getConfiguration().orientation != Configuration.ORIENTATION_LANDSCAPE) {
            return;
        }
        reported = true;
        DisplayCutout cutout = getDisplay().getCutout();
        if (cutout == null || (cutout.getSafeInsetLeft() == 0 && cutout.getSafeInsetRight() == 0)) {
            Probe.report(this, "E2E-013", "no-cutout", "no cutout on a short edge in landscape");
            return;
        }
        View label = findViewById(R.id.label);
        int[] p = new int[2];
        label.getLocationOnScreen(p);
        int width = getWindowManager().getCurrentWindowMetrics().getBounds().width();
        int left = cutout.getSafeInsetLeft();
        int right = cutout.getSafeInsetRight();
        boolean under = (left > 0 && p[0] < left) || (right > 0 && p[0] + label.getWidth() > width - right);
        Probe.report(this, "E2E-013", under ? "under-cutout" : "clear",
                "labelLeft=" + p[0] + ",labelWidth=" + label.getWidth() + ",safeLeft=" + left
                        + ",safeRight=" + right + ",screen=" + width);
    }
}
