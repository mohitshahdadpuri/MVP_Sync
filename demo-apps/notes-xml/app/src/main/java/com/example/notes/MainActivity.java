package com.example.notes;

import android.app.Activity;
import android.os.Bundle;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.ListView;

import java.util.ArrayList;

public class MainActivity extends Activity {

    private final ArrayList<String> notes = new ArrayList<>();
    private ArrayAdapter<String> adapter;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        getWindow().setStatusBarColor(getColor(R.color.brand));

        for (int i = 1; i <= 20; i++) {
            notes.add(getString(R.string.sample_note, i));
        }
        adapter = new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, notes);
        ListView list = findViewById(R.id.notes);
        list.setAdapter(adapter);

        Button add = findViewById(R.id.add);
        add.setOnClickListener(v -> {
            notes.add(0, getString(R.string.new_note, notes.size() + 1));
            adapter.notifyDataSetChanged();
        });
    }
}
