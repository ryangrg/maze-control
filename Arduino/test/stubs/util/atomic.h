// Stand-in for the AVR atomic block: on a computer nothing interrupts the code.
#ifndef STUB_ATOMIC_H
#define STUB_ATOMIC_H

#define ATOMIC_RESTORESTATE 0
#define ATOMIC_BLOCK(mode) for (int stubOnce = (mode); stubOnce == 0; stubOnce = 1)

#endif
