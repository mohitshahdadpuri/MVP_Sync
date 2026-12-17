import 'package:flutter_test/flutter_test.dart';

import 'package:notes_flutter/main.dart';

void main() {
  testWidgets('Add note puts a new note at the top', (WidgetTester tester) async {
    await tester.pumpWidget(const NotesApp());

    expect(find.text('Notes'), findsOneWidget);
    expect(find.text('Note 1'), findsOneWidget);

    await tester.tap(find.text('Add note'));
    await tester.pump();

    expect(find.text('New note 21'), findsOneWidget);
  });
}
