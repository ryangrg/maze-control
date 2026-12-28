
// Non-blocking version of ActuatorControl_Modbus_Maze.ino
//
// Same Modbus registers and the same motion profile (constant speed -> PWM ramp down
// -> slow finish), but nothing in loop() waits, so ModbusRTUServer.poll() keeps
// running while the barrier moves.
//
// The motion itself is timed by a 1 kHz Timer2 interrupt, not by loop(). poll() blocks
// while a frame is arriving and being answered (~15-30 ms at 9600 baud, up to 500 ms on a
// truncated frame), and the interrupt keeps running through that, so a busy bus can never
// delay the deceleration or the stop. loop() only hands commands to the interrupt and
// does the slow bookkeeping (EEPROM, registers) afterwards.
//
// Timer2 is otherwise unused here; taking it disables PWM on pins 3 and 11 and tone().
//
// Holding registers (unchanged unless marked NEW):
//   0: command. 0 nothing, 1 up, 2 down, 3 stop now (NEW), 5 set cycle count from reg 6,
//      6 simulate up (LED on), 7 simulate down (LED off).
//      Cleared to 0 as soon as a command is accepted. A command written while a move is
//      running waits in reg 0 and starts when the move ends (3 = stop acts at once).
//   1: maxPWM   2: midMoveTime (ms)   3: decelStep (ms per PWM step)   4: endMoveTime (ms)
//   5: actuator cycle count           6: temp value for command 5
//   7: state (NEW, read only): 0 idle, 1 raising, 2 lowering, 6/7 simulating

#include <EEPROMex.h>
#include <ArduinoRS485.h>
#include <ArduinoModbus.h>

//Modbus network ID number
const int ID = 15;
const int BAUD = 9600;

//eepromex address for long
int addressLong;

//Motor control inputs
int RPWM = 10; //Forward Level/PWM
int LPWM = 9; //Reverse Level/PWM
int Ren = 8; //Forward High
int Len = 7; //Reverse High

//PWM the deceleration ramp stops above (same values as the blocking sketch)
const int UP_FLOOR_PWM = 100;
const int DOWN_FLOOR_PWM = 70;

enum Phase { IDLE, MID, DECEL, END, SIMULATE };

//Shared with the interrupt. loop() only writes these while phase == IDLE (or with
//interrupts off), the interrupt only while phase != IDLE.
volatile uint8_t phase = IDLE;
volatile uint8_t finishedCmd = 0;  //set by the interrupt when a stroke runs to the end
uint8_t activeCmd = 0;             //1 up, 2 down, 6/7 simulate
int pwmPin;                        //pin carrying the PWM for this direction
int floorPWM;
int currentPWM;
unsigned long midMoveTime, decelStep, endMoveTime;
unsigned long ticks;               //ms spent in the current phase (or decel step)

void setup() {
  //Modbus Setup
  Serial.begin(BAUD);
  ModbusRTUServer.begin(ID, BAUD);

  //EEPROMEx setup
  EEPROM.setMemPool(0, EEPROMSizeNano);
  addressLong = EEPROM.getAddress(sizeof(long));

  //Modbus Address
  ModbusRTUServer.configureHoldingRegisters(0x00,8);
  ModbusRTUServer.holdingRegisterWrite(0,0); //command
  ModbusRTUServer.holdingRegisterWrite(1,0); //maxPWM
  ModbusRTUServer.holdingRegisterWrite(2,0); //midMoveTime
  ModbusRTUServer.holdingRegisterWrite(3,0); //decelStep
  ModbusRTUServer.holdingRegisterWrite(4,0); //endMoveTime
  ModbusRTUServer.holdingRegisterWrite(5,EEPROM.readLong(addressLong)); //Number of actuator cycles
  ModbusRTUServer.holdingRegisterWrite(6,0); //Temp reg to hold eeprom update value
  ModbusRTUServer.holdingRegisterWrite(7,0); //state

  //Motor control pinout
  pinMode(Ren, OUTPUT);
  pinMode(Len, OUTPUT);
  pinMode(RPWM, OUTPUT);//PWM 0 (stop) to 255 (allways on)
  pinMode(LPWM, OUTPUT);
  //test pinout
  pinMode(LED_BUILTIN, OUTPUT);

  doNothing();

  //Timer2: CTC mode, 16 MHz / 64 / 250 = 1 kHz interrupt
  noInterrupts();
  TCCR2A = _BV(WGM21);
  TCCR2B = _BV(CS22);
  OCR2A = 249;
  TCNT2 = 0;
  TIMSK2 = _BV(OCIE2A);
  interrupts();
}

void loop() {
  ModbusRTUServer.poll();   //may block for a whole frame; the motion runs on regardless
  handleCommand();
  handleFinishedMove();
  ModbusRTUServer.holdingRegisterWrite(7, phase == IDLE ? 0 : activeCmd);
}

//Start a new command from register 0 if we are free to take it
void handleCommand(){
  int cmd = ModbusRTUServer.holdingRegisterRead(0);
  if(cmd == 0) return;

  if(cmd == 3){ //stop: honoured even mid-move
    noInterrupts();
    doNothing();
    phase = IDLE;
    interrupts();
    ModbusRTUServer.holdingRegisterWrite(0,0);
    return;
  }

  if(phase != IDLE) return; //leave it in reg 0 until the current move ends

  switch(cmd){
    case 1: //Raise Up
      startMove(1, LPWM, RPWM, UP_FLOOR_PWM);
      break;
    case 2: //Lower Down
      startMove(2, RPWM, LPWM, DOWN_FLOOR_PWM);
      break;
    case 5: //Set cycle count
      EEPROM.writeLong(addressLong, ModbusRTUServer.holdingRegisterRead(6));
      ModbusRTUServer.holdingRegisterWrite(5, ModbusRTUServer.holdingRegisterRead(6));
      break;
    case 6: //Simulate up
    case 7: //Simulate down
      activeCmd = cmd;
      midMoveTime = ModbusRTUServer.holdingRegisterRead(2);
      endMoveTime = ModbusRTUServer.holdingRegisterRead(4);
      ticks = 0;
      phase = SIMULATE;
      break;
    default:
      break; //unknown command: just clear it
  }
  ModbusRTUServer.holdingRegisterWrite(0,0);
}

//maxPWM: maximum speed of acctuator
//midMoveTime: how long to move at constant speed
//decelStep: time between deceleration steps (miliseconds)
//endMoveTime: time at floor speed to reach end of stroke
void startMove(uint8_t cmd, int drivePin, int idlePin, int floor){
  //phase is IDLE, so the interrupt is not touching any of this
  activeCmd = cmd;
  pwmPin = drivePin;
  floorPWM = floor;
  currentPWM = ModbusRTUServer.holdingRegisterRead(1);
  midMoveTime = ModbusRTUServer.holdingRegisterRead(2);
  decelStep = ModbusRTUServer.holdingRegisterRead(3);
  endMoveTime = ModbusRTUServer.holdingRegisterRead(4);

  digitalWrite(Ren, HIGH);
  digitalWrite(Len, HIGH);
  analogWrite(idlePin, 0);
  analogWrite(pwmPin, currentPWM);
  ticks = 0;
  phase = MID; //hand over to the interrupt
}

//Slow bookkeeping after a stroke, kept out of the interrupt (an EEPROM long write is ~13 ms)
void handleFinishedMove(){
  noInterrupts();
  uint8_t cmd = finishedCmd;
  finishedCmd = 0;
  interrupts();

  if(cmd == 2){
    EEPROM.writeLong(addressLong, EEPROM.readLong(addressLong)+1); //Update cycle count to EEPROM
    ModbusRTUServer.holdingRegisterWrite(5, EEPROM.readLong(addressLong)); //Update value on holding register
  }
}

//Runs every 1 ms whatever loop() is doing, including inside poll()
ISR(TIMER2_COMPA_vect){
  if(phase == IDLE) return;
  ticks++;

  switch(phase){
    case MID: //constant speed
      if(ticks >= midMoveTime){
        ticks = 0;
        if(currentPWM > floorPWM){
          phase = DECEL;
        } else {
          finishStroke(); //blocking sketch skipped the ramp and end time here too
        }
      }
      break;

    case DECEL: //one PWM step down every decelStep ms, last value written is floorPWM+1
      while(ticks >= decelStep){ //decelStep 0 runs the whole ramp at once, like delay(0) did
        ticks -= decelStep;      //keeps the step spacing exact
        currentPWM--;
        if(currentPWM > floorPWM){
          analogWrite(pwmPin, currentPWM);
        } else {
          ticks = 0;
          phase = END;
          break;
        }
      }
      break;

    case END: //slow finish to end of stroke
      if(ticks >= endMoveTime){
        finishStroke();
      }
      break;

    case SIMULATE:
      if(ticks >= midMoveTime + endMoveTime){
        digitalWrite(LED_BUILTIN, activeCmd == 6 ? HIGH : LOW);
        phase = IDLE;
      }
      break;
  }
}

//Called from the interrupt when a stroke runs to the end
void finishStroke(){
  doNothing();
  finishedCmd = activeCmd;
  phase = IDLE;
}

void doNothing(){
  digitalWrite(Len, LOW);
  digitalWrite(Ren, LOW);
  analogWrite(LPWM, 0);
  analogWrite(RPWM, 0);
}
