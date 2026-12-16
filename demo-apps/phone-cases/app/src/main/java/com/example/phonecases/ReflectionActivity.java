package com.example.phonecases;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.MessageQueue;
import android.widget.TextView;

import java.lang.reflect.Field;

/** MQ-001 and REF-001: two reflection hacks that API 37 breaks. */
public class ReflectionActivity extends Activity {

    /** Set at run time, so the compiler can't inline it. */
    static final class Holder {
        static final String VALUE = String.valueOf(System.nanoTime() > 0 ? "original" : "unused");

        private Holder() {
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.running);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);
        checkMessageQueue();
        checkStaticFinal();
    }

    private void checkMessageQueue() {
        // Park a message in the queue first, so the old queue's list can't be empty.
        Handler handler = new Handler(Looper.getMainLooper());
        Runnable parked = () -> { };
        handler.postDelayed(parked, 60_000);
        try {
            Field messages = MessageQueue.class.getDeclaredField("mMessages");
            messages.setAccessible(true);
            Object head = messages.get(Looper.getMainLooper().getQueue());
            // The new queue keeps the field but no longer uses it, so the hack reads null.
            Probe.report(this, "MQ-001", head == null ? "empty" : "ok", "mMessages=" + (head == null ? "null" : "set"));
        } catch (Throwable t) {
            Probe.report(this, "MQ-001", "blocked", t.getClass().getSimpleName() + ":" + t.getMessage());
        } finally {
            handler.removeCallbacks(parked);
        }
    }

    private void checkStaticFinal() {
        String hack;
        try {
            // The usual hack strips the final flag first. Older ART has no such field.
            Field.class.getDeclaredField("accessFlags");
            hack = "accessFlags-found";
        } catch (Throwable t) {
            hack = "accessFlags-missing";
        }
        try {
            Field value = Holder.class.getDeclaredField("VALUE");
            value.setAccessible(true);
            value.set(null, "patched");
            Object now = value.get(null);
            Probe.report(this, "REF-001", "patched".equals(now) ? "ok" : "blocked", hack + ",value=" + now);
        } catch (Throwable t) {
            Probe.report(this, "REF-001", "blocked", hack + "," + t.getClass().getSimpleName() + ":" + t.getMessage());
        }
    }
}
