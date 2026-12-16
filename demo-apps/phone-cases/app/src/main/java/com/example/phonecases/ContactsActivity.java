package com.example.phonecases;

import android.app.Activity;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.ContactsContract;
import android.widget.TextView;

/**
 * CP2-001: asks the contacts Data view for an account column. Only checks
 * whether the column exists. No contact data is read or logged.
 */
public class ContactsActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView text = new TextView(this);
        text.setText(R.string.running);
        text.setPadding(48, 200, 48, 48);
        setContentView(text);

        Uri uri = ContactsContract.Data.CONTENT_URI.buildUpon().appendQueryParameter("limit", "1").build();
        String[] projection = {ContactsContract.Data._ID, ContactsContract.Data.ACCOUNT_TYPE_AND_DATA_SET};
        try (Cursor cursor = getContentResolver().query(uri, projection, null, null, null)) {
            if (cursor == null) {
                Probe.report(this, "CP2-001", "error", "null cursor");
                return;
            }
            int index = cursor.getColumnIndex(ContactsContract.Data.ACCOUNT_TYPE_AND_DATA_SET);
            Probe.report(this, "CP2-001", index >= 0 ? "present" : "missing", "columnIndex=" + index);
        } catch (SecurityException e) {
            Probe.report(this, "CP2-001", "no-permission", e.getClass().getSimpleName());
        } catch (RuntimeException e) {
            Probe.report(this, "CP2-001", "missing", e.getClass().getSimpleName() + ":" + e.getMessage());
        }
    }
}
