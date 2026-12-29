// Minimal declarations for the legacy VST 2.x binary interface.
// All calls use the C calling convention, including 32-bit Windows.
#pragma once
#include <stdint.h>
#include <stddef.h>
typedef struct Effect Effect;
typedef intptr_t (*Dispatch)(Effect *, int32_t, int32_t, intptr_t, void *, float);
typedef void (*Process)(Effect *, float **, float **, int32_t);
typedef Effect *(*Entry)(Dispatch);
struct Effect {
    int32_t magic;
    Dispatch dispatch;
    Process process;
    void (*setParam)(Effect *, int32_t, float);
    float (*getParam)(Effect *, int32_t);
    int32_t programs, parameters, inputs, outputs, flags;
    intptr_t private1, private2;
    int32_t latency, quality1, quality2;
    float ratio;
    void *object, *user;
    int32_t uid, version;
    Process replace;
    void (*replaceDouble)(Effect *, double **, double **, int32_t);
    char reserved[56];
};
typedef struct {
    int32_t type, size, offset, flags, length, position;
    uint8_t data[4], fineTune, offVelocity, reserved[2];
} Midi;
typedef struct {
    int32_t count;
    intptr_t reserved;
    Midi *list[2];
} Events;
typedef struct {
    double frame, rate, nanos, beats, tempo, bar, loopStart, loopEnd;
    int32_t numerator, denominator, smpte, fps, nextClock, flags;
} Time;
typedef struct { int16_t top, left, bottom, right; } EditorSize;
enum {
    OPEN=0, CLOSE=1, SET_RATE=10, SET_SIZE=11, POWER=12, EDIT_SIZE=13,
    EDIT_OPEN=14, EDIT_CLOSE=15, EDIT_IDLE=19, MIDI_EVENTS=25, GET_NAME=45,
    GET_API=58, START=71, STOP=72, MAGIC=0x56737450, HAS_EDITOR=1, REPLACES=16
};
_Static_assert(sizeof(Effect)==(sizeof(void*)==8?192:144),"Invalid VST effect layout");
_Static_assert(sizeof(Midi)==32 && offsetof(Events,list)==2*sizeof(void*),"Invalid MIDI layout");
