// Stand-in for the Arduino core, for the unit tests on a computer: the clock, the digital
// pins and the registers of Timer1 and Timer2. A test that uses the pins or the timer defines
// stubBoard and the functions declared here. test_pump has a model of Timer1 behind them.
#ifndef STUB_ARDUINO_H
#define STUB_ARDUINO_H

#include <math.h>
#include <stdint.h>

#define SERIAL_8N1 0x06

// The time the tests set, in ms.
extern uint32_t stubMillis;
inline uint32_t millis() { return stubMillis; }

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define LED_BUILTIN 13
#define A0 14
#define A1 15
#define A2 16
#define A3 17
#define A4 18
#define _BV(bit) (1 << (bit))

// Bits of port B and of Timer1's registers, as in the ATmega328P's data sheet.
#define PB0 0
#define PB1 1
#define WGM10 0
#define WGM11 1
#define COM1A1 7
#define COM1B1 5
#define CS10 0
#define CS11 1
#define CS12 2
#define WGM12 3
#define WGM13 4
#define OCIE1A 1
#define TOIE1 0
#define OCF1A 1
// Bits of Timer2's registers.
#define WGM21 1
#define CS22 2
#define OCIE2A 1
// Bits of the analog converter's registers.
#define REFS0 6
#define ADEN 7
#define ADSC 6
#define ADIE 3
#define ADPS2 2
#define ADPS1 1
#define ADPS0 0

// A flag register: writing a 1 to a bit clears it.
struct StubFlags {
  uint8_t bits = 0;
  StubFlags& operator=(uint8_t written) {
    bits &= static_cast<uint8_t>(~written);
    return *this;
  }
  operator uint8_t() const { return bits; }
};

struct StubBoard {
  static constexpr int PIN_COUNT = 20;
  uint8_t mode[PIN_COUNT] = {};
  uint8_t level[PIN_COUNT] = {};  // what an output drives, or what an input reads
  uint8_t tccr1a = 0;
  uint8_t tccr1b = 0;
  uint8_t timsk1 = 0;
  uint16_t ocr1a = 0;
  uint16_t ocr1b = 0;
  uint16_t icr1 = 0;
  uint16_t tcnt1 = 0;
  StubFlags tifr1;
  uint8_t tccr2a = 0;
  uint8_t tccr2b = 0;
  uint8_t timsk2 = 0;
  uint8_t ocr2a = 0;
  uint8_t tcnt2 = 0;
  uint8_t admux = 0;
  uint8_t adcsra = 0;
  uint16_t adc = 0;  // the result of the last conversion, set by a test
};
extern StubBoard stubBoard;

// Called for every write to a pin, and for every read of port B's pins.
void stubPinWritten(uint8_t pin, uint8_t value);
uint8_t stubReadPinB();
void stubDelayMicroseconds(unsigned int us);

inline void pinMode(uint8_t pin, uint8_t mode) {
  stubBoard.mode[pin] = mode;
  if (mode == INPUT_PULLUP) {
    stubBoard.level[pin] = HIGH;
  }
}
inline void digitalWrite(uint8_t pin, uint8_t value) { stubPinWritten(pin, value); }
inline int digitalRead(uint8_t pin) { return stubBoard.level[pin]; }
inline void delayMicroseconds(unsigned int us) { stubDelayMicroseconds(us); }

// Port B holds D8 (bit 0) to D13. Only "PORTB &= mask" and a read of PINB are stood in for.
struct StubPortB {
  StubPortB& operator&=(uint8_t mask) {
    for (uint8_t bit = 0; bit < 6; bit++) {
      if ((mask & _BV(bit)) == 0) {
        stubPinWritten(8 + bit, LOW);
      }
    }
    return *this;
  }
};
extern StubPortB PORTB;

#define PINB stubReadPinB()
#define TCCR1A stubBoard.tccr1a
#define TCCR1B stubBoard.tccr1b
#define TIMSK1 stubBoard.timsk1
#define OCR1A stubBoard.ocr1a
#define OCR1B stubBoard.ocr1b
#define ICR1 stubBoard.icr1
#define TCNT1 stubBoard.tcnt1
#define TIFR1 stubBoard.tifr1
#define TIMER1_COMPA_vect stubTimer1CompareA
#define TCCR2A stubBoard.tccr2a
#define TCCR2B stubBoard.tccr2b
#define TIMSK2 stubBoard.timsk2
#define OCR2A stubBoard.ocr2a
#define TCNT2 stubBoard.tcnt2
#define TIMER2_COMPA_vect stubTimer2CompareA
#define ADMUX stubBoard.admux
#define ADCSRA stubBoard.adcsra
#define ADC stubBoard.adc
#define TIMER1_OVF_vect stubTimer1Overflow
#define ADC_vect stubAdcDone
#define ISR(vector) void vector()

#endif
