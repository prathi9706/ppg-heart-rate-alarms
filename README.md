# Hangman Lockbox

A lock that opens only when you win Hangman. ATmega328P (Arduino Uno), simulated in Wokwi. Solo project.

| Part | Interface |
| --- | --- |
| 16x2 LCD | I2C |
| 8x8 LED matrix (MAX7219) | SPI |
| Rotary encoder | INT0 interrupt |
| Servo latch | PWM |
| RGB LED, buzzer, button | GPIO / tone |

## Run
1. Create a new Arduino Uno project on wokwi.com.
2. Paste in `sketch.ino` and `diagram.json`.
3. Add the libraries LiquidCrystal I2C, MD_MAX72XX and Servo, then start the simulation.
