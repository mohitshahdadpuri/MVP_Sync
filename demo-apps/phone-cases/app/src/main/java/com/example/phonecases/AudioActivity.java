package com.example.phonecases;

import android.app.Activity;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.TextView;

/**
 * AUD-001: asks for audio focus a few seconds after start (the "delayMs"
 * extra, 10 seconds by default). The E2E script presses Home first, so the
 * request comes from the background. No sound plays.
 */
public class AudioActivity extends Activity {

    private final Handler main = new Handler(Looper.getMainLooper());
    private boolean stopped;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.running);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        main.postDelayed(this::requestFocus, getIntent().getIntExtra("delayMs", 10_000));
    }

    @Override
    protected void onStop() {
        super.onStop();
        stopped = true;
    }

    private void requestFocus() {
        AudioManager audio = getSystemService(AudioManager.class);
        AudioFocusRequest request = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                        .build())
                .build();
        String result;
        String detail;
        try {
            int code = audio.requestAudioFocus(request);
            result = code == AudioManager.AUDIOFOCUS_REQUEST_GRANTED ? "granted" : "denied";
            detail = "code=" + code;
            audio.abandonAudioFocusRequest(request);
        } catch (RuntimeException e) {
            result = "denied";
            detail = e.getClass().getSimpleName() + ":" + e.getMessage();
        }
        Probe.report(this, "AUD-001", result, detail + ",inBackground=" + stopped);
    }
}
