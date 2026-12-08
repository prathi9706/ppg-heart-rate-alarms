/*
  ============================================================
   HANGMAN LOCKBOX  -  ATmega328P (Arduino Uno)  -  Wokwi
   Simulation project
  ------------------------------------------------------------
   A lock that opens only when the player wins a game of
   Hangman.
 
   Peripherals / interfaces used:
     - 16x2 LCD (I2C, 0x27)          -> word, letter picker, lives
     - MAX7219 8x8 LED matrix (SPI)  -> hangman drawing
     - KY-040 rotary encoder (INT0)  -> scroll A-Z, press = guess
     - SG90 servo (PWM, Timer1)      -> lock latch
     - RGB LED (GPIO)                -> game status colour
     - Piezo buzzer (tone, Timer2)   -> sound feedback
     - Push button                   -> relock / new game
  ============================================================
*/
 
#include <Wire.h>
#include <SPI.h>
#include <LiquidCrystal_I2C.h>
#include <MD_MAX72xx.h>
#include <Servo.h>
 
// ---------------- Pin map ----------------
const uint8_t ENC_CLK   = 2;   // external interrupt INT0
const uint8_t ENC_DT    = 3;
const uint8_t ENC_SW    = 4;
const uint8_t LED_R     = 5;
const uint8_t LED_G     = 6;
const uint8_t LED_B     = 7;
const uint8_t BUZZER    = 8;
const uint8_t SERVO_PIN = 9;
const uint8_t MX_CS     = 10;  // DIN = D11 (MOSI), CLK = D13 (SCK)
const uint8_t BTN_NEW   = 12;
 
// ---------------- Settings ----------------
const uint8_t LOCK_ANGLE = 0;
const uint8_t OPEN_ANGLE = 90;
const uint8_t MAX_WRONG  = 6;
 
LiquidCrystal_I2C lcd(0x27, 16, 2);
MD_MAX72XX mx(MD_MAX72XX::FC16_HW, MX_CS, 1);
Servo latch;
 
// Word bank (max 8 letters so it fits the LCD as "A _ C _ ...")
const char* const WORDS[] = {
  "ATMEGA", "ARDUINO", "SERVO",   "BUZZER",  "MATRIX",
  "SENSOR", "VOLTAGE", "CIRCUIT", "RESISTOR","DIODE",
  "TIMER",  "MEMORY",  "KEYPAD",  "SIGNAL",  "BINARY",
  "ENCODER","CRYSTAL", "REGISTER","ANALOG",  "DIGITAL"
};
const uint8_t WORD_COUNT = sizeof(WORDS) / sizeof(WORDS[0]);
 
enum State { ST_IDLE, ST_PLAY, ST_WIN, ST_LOSE };
State state = ST_IDLE;
 
char    secret[9];
uint8_t wordLen = 0;
bool    revealed[8];
bool    used[26];
uint8_t cursorIdx = 0;   // 0 = 'A' ... 25 = 'Z'
uint8_t wrong = 0;
 
volatile int8_t encSteps = 0;
 
// Custom LCD characters for lives
byte heartFull[8]  = {0b00000,0b01010,0b11111,0b11111,0b11111,0b01110,0b00100,0b00000};
byte heartEmpty[8] = {0b00000,0b01010,0b10101,0b10001,0b10001,0b01010,0b00100,0b00000};
 
// ---------------- Matrix graphics ----------------
struct Px { uint8_t x, y; };   // x: 0 = left, y: 0 = top
 
const Px GALLOWS[] = {
  {0,7},{1,7},{2,7},                               // base
  {1,0},{1,1},{1,2},{1,3},{1,4},{1,5},{1,6},       // pole
  {2,0},{3,0},{4,0},{5,0}                          // beam
};
const Px P_HEAD[] = {{4,1},{5,1},{6,1},{4,2},{6,2},{4,3},{5,3},{6,3}};
const Px P_BODY[] = {{5,4},{5,5}};
const Px P_LARM[] = {{4,4},{3,4}};
const Px P_RARM[] = {{6,4},{7,4}};
const Px P_LLEG[] = {{4,6},{3,7}};
const Px P_RLEG[] = {{6,6},{7,7}};
 
const Px* const PARTS[]     = {P_HEAD, P_BODY, P_LARM, P_RARM, P_LLEG, P_RLEG};
const uint8_t   PART_LEN[]  = {8, 2, 2, 2, 2, 2};
 
const uint8_t SMILEY[8] = {
  0b00111100, 0b01000010, 0b10100101, 0b10000001,
  0b10100101, 0b10011001, 0b01000010, 0b00111100
};
 
// MD_MAX72XX counts columns from the right, so mirror x here.
// If your drawing ever appears mirrored, change (7 - x) to x.
void plot(uint8_t x, uint8_t y, bool on = true) {
  mx.setPoint(y, 7 - x, on);
}
 
void drawPixels(const Px* p, uint8_t n) {
  for (uint8_t i = 0; i < n; i++) plot(p[i].x, p[i].y);
}
 
void drawHangman() {
  mx.clear();
  drawPixels(GALLOWS, sizeof(GALLOWS) / sizeof(Px));
  for (uint8_t i = 0; i < wrong && i < MAX_WRONG; i++) drawPixels(PARTS[i], PART_LEN[i]);
}
 
void drawBitmap(const uint8_t rows[8]) {
  mx.clear();
  for (uint8_t y = 0; y < 8; y++)
    for (uint8_t x = 0; x < 8; x++)
      plot(x, y, rows[y] & (0x80 >> x));
}
 
// ---------------- Helpers ----------------
void setRGB(bool r, bool g, bool b) {
  digitalWrite(LED_R, r);
  digitalWrite(LED_G, g);
  digitalWrite(LED_B, b);
}
 
void beep(int freq, int ms) {
  tone(BUZZER, freq, ms);
  delay(ms + 20);
}
 
void moveLatch(int from, int to) {           // slow sweep looks nicer
  int step = (from < to) ? 1 : -1;
  for (int a = from; a != to + step; a += step) {
    latch.write(a);
    delay(10);
  }
}
 
void encoderISR() {                         // runs on CLK falling edge
  if (digitalRead(ENC_DT) == HIGH) encSteps++;   // clockwise
  else                             encSteps--;   // counter-clockwise
}
 
// Edge-detecting, debounced button read (active LOW)
bool pressed(uint8_t pin, bool &last, unsigned long &t) {
  bool now = digitalRead(pin);
  if (now != last && millis() - t > 40) {
    t = millis();
    last = now;
    return now == LOW;
  }
  return false;
}
 
// ---------------- LCD screens ----------------
void showWord() {
  lcd.setCursor(0, 0);
  lcd.print("                ");
  uint8_t width = wordLen * 2 - 1;
  lcd.setCursor((16 - width) / 2, 0);
  for (uint8_t i = 0; i < wordLen; i++) {
    lcd.print(revealed[i] ? secret[i] : '_');
    if (i < wordLen - 1) lcd.print(' ');
  }
}
 
void showStatus() {
  lcd.setCursor(0, 1);
  lcd.print("Pick:");
  lcd.print((char)('A' + cursorIdx));
  lcd.print(used[cursorIdx] ? '*' : ' ');   // * = already tried
  lcd.print("   ");
  lcd.setCursor(10, 1);
  uint8_t lives = MAX_WRONG - wrong;
  for (uint8_t i = 0; i < MAX_WRONG; i++) lcd.write(i < lives ? 0 : 1);
}
 
void showIdle() {
  state = ST_IDLE;
  lcd.clear();
  lcd.print("HANGMAN LOCKBOX");
  lcd.setCursor(0, 1);
  lcd.print("Press knob->play");
  setRGB(1, 0, 1);                           // purple = waiting
  mx.clear();
  drawPixels(GALLOWS, sizeof(GALLOWS) / sizeof(Px));
  latch.write(LOCK_ANGLE);
}
 
// ---------------- Game logic ----------------
void newGame() {
  const char* w = WORDS[random(WORD_COUNT)];
  wordLen = strlen(w);
  strcpy(secret, w);
  for (uint8_t i = 0; i < 8; i++)  revealed[i] = false;
  for (uint8_t i = 0; i < 26; i++) used[i] = false;
  cursorIdx = 0;
  wrong = 0;
 
  lcd.clear();
  showWord();
  showStatus();
  drawHangman();
  setRGB(0, 0, 1);                           // blue = playing
  state = ST_PLAY;
 
  Serial.print(F("New game, word length = "));
  Serial.println(wordLen);
}
 
bool allRevealed() {
  for (uint8_t i = 0; i < wordLen; i++) if (!revealed[i]) return false;
  return true;
}
 
void winGame() {
  state = ST_WIN;
  Serial.println(F("RESULT: WIN -> latch opened"));
  lcd.clear();
  lcd.print("  YOU WIN! :)");
  lcd.setCursor(0, 1);
  lcd.print("  Box unlocked");
  setRGB(0, 1, 0);
  drawBitmap(SMILEY);
  const int melody[] = {523, 659, 784, 1047, 784, 1047};
  for (int f : melody) beep(f, 120);
  moveLatch(LOCK_ANGLE, OPEN_ANGLE);
}
 
void loseGame() {
  state = ST_LOSE;
  Serial.print(F("RESULT: LOSE, word was "));
  Serial.println(secret);
  lcd.clear();
  lcd.print("   GAME OVER");
  lcd.setCursor(0, 1);
  lcd.print("Word:");
  lcd.print(secret);
  setRGB(1, 0, 0);
  const int melody[] = {392, 330, 262, 196};
  for (uint8_t k = 0; k < 4; k++) {          // flash the full hangman
    mx.clear();
    beep(melody[k], 200);
    drawHangman();
    delay(150);
  }
}
 
void makeGuess() {
  if (used[cursorIdx]) {                     // letter already tried
    beep(150, 80); beep(150, 80);
    return;
  }
  used[cursorIdx] = true;
  char letter = 'A' + cursorIdx;
  bool hit = false;
  for (uint8_t i = 0; i < wordLen; i++) {
    if (secret[i] == letter) { revealed[i] = true; hit = true; }
  }
 
  Serial.print(F("Guess "));
  Serial.print(letter);
  Serial.println(hit ? F(" -> correct") : F(" -> wrong"));
 
  if (hit) {
    setRGB(0, 1, 0); beep(1200, 100); beep(1600, 100);
  } else {
    wrong++;
    drawHangman();
    setRGB(1, 0, 0); beep(220, 250);
  }
  setRGB(0, 0, 1);
  showWord();
  showStatus();
 
  if (allRevealed())          winGame();
  else if (wrong >= MAX_WRONG) loseGame();
}
 
// ---------------- Arduino setup / loop ----------------
bool knobLast = HIGH, btnLast = HIGH;
unsigned long knobT = 0, btnT = 0;
 
void setup() {
  Serial.begin(9600);
  pinMode(ENC_CLK, INPUT_PULLUP);
  pinMode(ENC_DT,  INPUT_PULLUP);
  pinMode(ENC_SW,  INPUT_PULLUP);
  pinMode(BTN_NEW, INPUT_PULLUP);
  pinMode(LED_R, OUTPUT);
  pinMode(LED_G, OUTPUT);
  pinMode(LED_B, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  attachInterrupt(digitalPinToInterrupt(ENC_CLK), encoderISR, FALLING);
 
  lcd.init();
  lcd.backlight();
  lcd.createChar(0, heartFull);
  lcd.createChar(1, heartEmpty);
 
  mx.begin();
  mx.control(MD_MAX72XX::INTENSITY, 4);
 
  latch.attach(SERVO_PIN);
  showIdle();
  Serial.println(F("Hangman Lockbox ready"));
}
 
void loop() {
  // ---- rotary encoder: scroll letters ----
  noInterrupts();
  int8_t steps = encSteps;
  encSteps = 0;
  interrupts();
 
  if (steps != 0 && state == ST_PLAY) {
    int c = (int)cursorIdx + steps;
    while (c < 0) c += 26;
    cursorIdx = c % 26;
    showStatus();
    tone(BUZZER, 2000, 5);                    // tiny click
  }
 
  bool knob = pressed(ENC_SW, knobLast, knobT);
  bool btn  = pressed(BTN_NEW, btnLast, btnT);
 
  switch (state) {
    case ST_IDLE:
      if (knob || btn) {
        randomSeed(micros());                 // human timing = random seed
        newGame();
      }
      break;
 
    case ST_PLAY:
      if (knob) makeGuess();
      if (btn)  { beep(600, 80); newGame(); }  // skip word
      break;
 
    case ST_WIN:
      if (knob || btn) {                      // close lid, relock
        moveLatch(OPEN_ANGLE, LOCK_ANGLE);
        beep(900, 80);
        showIdle();
      }
      break;
 
    case ST_LOSE:
      if (knob || btn) showIdle();
      break;
  }
}
