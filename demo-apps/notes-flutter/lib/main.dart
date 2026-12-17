// Notes: a small Flutter demo app for MVP_Sync's AI fixes.
//
// Written the way many apps were before API 35: no SafeArea or AppBar, and the
// status bar coloured from Dart. Once the app targets API 35 or later it is drawn
// edge-to-edge, so the title slides under the status bar and the Add button under
// the navigation bar.
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

const brand = Color(0xFF3949AB);

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: brand,
      statusBarIconBrightness: Brightness.light,
    ),
  );
  runApp(const NotesApp());
}

class NotesApp extends StatelessWidget {
  const NotesApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Notes',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorScheme: .fromSeed(seedColor: brand)),
      home: const NotesScreen(),
    );
  }
}

class NotesScreen extends StatefulWidget {
  const NotesScreen({super.key});

  @override
  State<NotesScreen> createState() => _NotesScreenState();
}

class _NotesScreenState extends State<NotesScreen> {
  final List<String> _notes = List.generate(20, (i) => 'Note ${i + 1}');

  void _addNote() {
    setState(() => _notes.insert(0, 'New note ${_notes.length + 1}'));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: brand,
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Padding(
            padding: EdgeInsets.all(16),
            child: Text(
              'Notes',
              style: TextStyle(
                color: Colors.white,
                fontSize: 22,
                fontWeight: FontWeight.bold,
              ),
            ),
          ),
          Expanded(
            child: ColoredBox(
              color: Colors.white,
              child: ListView.builder(
                itemCount: _notes.length,
                itemBuilder: (context, i) => ListTile(title: Text(_notes[i])),
              ),
            ),
          ),
          ColoredBox(
            color: Colors.white,
            child: Padding(
              padding: const EdgeInsets.all(8),
              child: FilledButton(
                onPressed: _addNote,
                child: const Text('Add note'),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
