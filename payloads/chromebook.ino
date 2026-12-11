#include "DigiKeyboard.h"

// ChromeOS demo. Digispark enumerates as a USB keyboard just like on Windows;
// only the keystrokes change (no Win+R / Notepad / cmd on ChromeOS).
// Flow: new tab -> instant editable text page -> type message -> countdown ->
//       new tab -> open the live weather (proves network reach, no theatrics).

void setup() {
  DigiKeyboard.delay(4000);          // let ChromeOS enumerate the keyboard
  DigiKeyboard.sendKeyStroke(0);     // sync the channel

  // Open a new tab; the address bar is auto-focused on a new tab.
  DigiKeyboard.sendKeyStroke(KEY_T, MOD_CONTROL_LEFT);
  DigiKeyboard.delay(1200);

  // Load a self-contained editable page (a browser "notepad"), autofocused.
  DigiKeyboard.print("data:text/html,<textarea autofocus rows=20 cols=72 style=font-size:26px>");
  DigiKeyboard.sendKeyStroke(KEY_ENTER);
  DigiKeyboard.delay(1800);

  // The message -- typed far faster than any person could.
  DigiKeyboard.println("A person is not typing this.");
  DigiKeyboard.println("");
  DigiKeyboard.println("This looks like a USB stick, but it regist
