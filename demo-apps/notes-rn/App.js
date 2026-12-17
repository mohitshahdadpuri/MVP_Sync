/**
 * Notes: a small React Native demo app for MVP_Sync's AI fixes.
 *
 * Written the way many apps were before API 35: no safe-area handling, and the
 * status bar coloured from JavaScript. (Plain JavaScript on purpose: React Native
 * 0.89's TypeScript types no longer have StatusBar's backgroundColor, so in a
 * TypeScript app the same code wouldn't type-check.) Once the app targets API 35 or later it is
 * drawn edge-to-edge, so the title slides under the status bar and the Add button
 * under the navigation bar.
 */
import React, {useState} from 'react';
import {Button, FlatList, StatusBar, StyleSheet, Text, View} from 'react-native';

const BRAND = '#3949AB';

function App() {
  const [notes, setNotes] = useState(() =>
    Array.from({length: 20}, (_, i) => `Note ${i + 1}`),
  );

  return (
    <View style={styles.screen}>
      <StatusBar backgroundColor={BRAND} barStyle="light-content" />
      <Text style={styles.title}>Notes</Text>
      <FlatList
        style={styles.list}
        data={notes}
        keyExtractor={item => item}
        renderItem={({item}) => <Text style={styles.item}>{item}</Text>}
      />
      <View style={styles.footer}>
        <Button
          title="Add note"
          onPress={() => setNotes(n => [`New note ${n.length + 1}`, ...n])}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {flex: 1, backgroundColor: BRAND},
  title: {color: 'white', fontSize: 22, fontWeight: 'bold', padding: 16},
  list: {flex: 1, backgroundColor: 'white'},
  item: {fontSize: 16, paddingHorizontal: 16, paddingVertical: 12, color: '#212121'},
  footer: {backgroundColor: 'white', padding: 8},
});

export default App;
