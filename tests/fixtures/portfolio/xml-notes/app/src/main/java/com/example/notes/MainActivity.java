package com.example.notes;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;

public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        getWindow().setStatusBarColor(Color.BLUE);
    }

    @Override
    public void onBackPressed() {
        // Ask before leaving.
        super.onBackPressed();
    }
}
