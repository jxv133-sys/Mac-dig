// Mac test payload: proves the flash worked.
// Open TextEdit (or Notes), click into a blank document, then plug the board in.
// - Onboard LED turns SOLID ON once this payload starts (a blinking LED means
//   the board is still in its bootloader, i.e. no payload is on it).
// - About 10 s after plugging in (6 s bootloader + 4 s delay) it types a line.
#include "DigiKeyboard.h"

void setup() {
  pinMode(1, OUTPUT);       // onboard LED is on P1 on most Digisparks (P0 on Model B)
  digitalWrite(1, HIGH);    // solid on = payload is running

  DigiKeyboard.delay(4000); // let macOS enumerate the keyboard
  DigiKeyboard.sendKeyStroke(0);
  DigiKeyboard.println("hello from digispark");
}

void loop() {
  DigiKeyboard.delay(1000); // keep USB serviced
}
