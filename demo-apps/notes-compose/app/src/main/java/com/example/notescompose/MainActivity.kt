// Notes: a small Jetpack Compose demo app for MVP_Sync's AI fixes.
//
// Written the way many Compose apps were before API 35 and 36: no window insets
// handling, and back handled by overriding onBackPressed(). Once the app targets
// API 35 or later it is drawn edge-to-edge, so the title slides under the status
// bar and the Add button under the navigation bar. From API 36 predictive back is
// on, onBackPressed() is no longer called, and Back leaves the app from a note.
package com.example.notescompose

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Brand = Color(0xFF3949AB)

class MainActivity : ComponentActivity() {
    private val notes = mutableStateListOf<String>().apply {
        addAll((1..20).map { "Note $it" })
    }
    private var openNote by mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                NotesScreen(
                    notes = notes,
                    openNote = openNote,
                    onOpen = { openNote = it },
                    onAdd = { notes.add(0, "New note ${notes.size + 1}") },
                )
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (openNote != null) {
            openNote = null
        } else {
            super.onBackPressed()
        }
    }
}

@Composable
fun NotesScreen(
    notes: List<String>,
    openNote: String?,
    onOpen: (String) -> Unit,
    onAdd: () -> Unit,
) {
    Column(Modifier.fillMaxSize().background(Brand)) {
        Text(
            text = openNote ?: "Notes",
            color = Color.White,
            fontSize = 22.sp,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(16.dp),
        )
        if (openNote != null) {
            Text(
                text = "$openNote: groceries, calls and ideas",
                modifier = Modifier.weight(1f).fillMaxWidth().background(Color.White).padding(16.dp),
            )
        } else {
            LazyColumn(Modifier.weight(1f).fillMaxWidth().background(Color.White)) {
                items(notes) { note ->
                    Text(
                        text = note,
                        fontSize = 16.sp,
                        modifier = Modifier.fillMaxWidth().clickable { onOpen(note) }
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                    )
                    HorizontalDivider()
                }
            }
        }
        Box(Modifier.fillMaxWidth().background(Color.White).padding(8.dp)) {
            Button(onClick = onAdd, modifier = Modifier.fillMaxWidth()) {
                Text("Add note")
            }
        }
    }
}
