#include "DigiKeyboard.h"

void setup() {
  DigiKeyboard.delay(4000);                             // enumerate + audience ready
  DigiKeyboard.sendKeyStroke(0);

  DigiKeyboard.sendKeyStroke(KEY_T, MOD_CONTROL_LEFT);  // new tab
  DigiKeyboard.delay(800);

  DigiKeyboard.print("google.com/search?q=do+a+barrel+roll");
  DigiKeyboard.sendKeyStroke(KEY_ENTER);                // loads results → page spins
}

void loop() { }