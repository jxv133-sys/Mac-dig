// Mac test payload: proves the flash worked and that macOS accepts the keystrokes.
// Plug the board in, then click into a blank TextEdit (or Notes) document.
// - Onboard LED turns SOLID ON once this payload starts (a blinking LED means
//   the board is still in its bootloader, i.e. no payload is on it).
// - It types "hello from digispark N" every 3 seconds until you unplug it,
//   so it doesn't matter when you click into the document.
#include "DigiKeyboard.h"

unsigned int n = 0;

void setup() {
  pinMode(1, OUTPUT);       // onboard LED is on P1 on most Digisparks (P0 on Model B)
  digitalWrite(1, HIGH);    // solid on = payload is running

  DigiKeyboard.delay(4000); // let macOS enumerate the keyboard
  DigiKeyboard.sendKeyStroke(0);
}

void loop() {
  DigiKeyboard.print("hello from digispark ");
  DigiKeyboard.println(++n);
  DigiKeyboard.delay(3000); // also keeps USB serviced
}
