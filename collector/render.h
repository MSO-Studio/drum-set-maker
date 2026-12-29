#pragma once
#include "interface.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>

enum { RATE=44100, BLOCK=512, MAX_CHANNELS=128 };
typedef struct {
    Effect *fx;
    float *in[MAX_CHANNELS], *out[MAX_CHANNELS];
    float samples[MAX_CHANNELS*2][BLOCK];
    Time time;
    int channel, mix, realtime;
} Host;
static Host host;

static intptr_t dispatch(int op, intptr_t value, void *ptr, float opt){
    return host.fx->dispatch(host.fx,op,0,value,ptr,opt);
}
static void configure(Effect *fx){
    host.fx=fx;
    host.time=(Time){.rate=RATE,.tempo=120,.numerator=4,.denominator=4,
                     .flags=0x200|0x400|0x800|0x2000};
    for(int c=0;c<MAX_CHANNELS;c++){
        host.in[c]=host.samples[c];
        host.out[c]=host.samples[c+MAX_CHANNELS];
    }
    dispatch(OPEN,0,NULL,0);
    dispatch(SET_RATE,0,NULL,RATE);
    dispatch(SET_SIZE,BLOCK,NULL,0);
}
static int valid_io(void){
    Effect *fx=host.fx;
    return fx->inputs>=0 && fx->inputs<=MAX_CHANNELS &&
           fx->outputs>0 && fx->outputs<=MAX_CHANNELS &&
           ((fx->replace && (fx->flags&REPLACES)) || fx->process);
}
static void power(int on){
    if(!on) dispatch(STOP,0,NULL,0);
    dispatch(POWER,on,NULL,0);
    if(on) dispatch(START,0,NULL,0);
}
static void midi(int type,int a,int b){
    Midi m={.type=1,.size=sizeof(Midi),.flags=1,.data={type|host.channel,a,b,0}};
    Events e={.count=1,.list={&m,NULL}};
    dispatch(MIDI_EVENTS,0,&e,0);
}
static int process_block(float *stereo){
    Effect *fx=host.fx;
    if(!valid_io())return 0;
    int n=fx->outputs;
    for(int i=0;i<fx->inputs;i++)memset(host.in[i],0,sizeof(float)*BLOCK);
    for(int i=0;i<n;i++)memset(host.out[i],0,sizeof(float)*BLOCK);
    Time *t=&host.time;
    t->beats=t->frame*2/RATE;
    t->bar=floor(t->beats/4)*4;
    Process process=fx->replace && (fx->flags&REPLACES)?fx->replace:fx->process;
    process(fx,host.in,host.out,BLOCK);
    t->frame+=BLOCK;
    for(int i=0;i<BLOCK;i++){
        float l=0,r=0;
        for(int c=0;c<n;c+=2){
            l+=host.out[c][i];
            r+=host.out[c+1<n?c+1:c][i];
            if(!host.mix)break;
        }
        if(!isfinite(l)||!isfinite(r))return 0;
        stereo[2*i]=l;
        stereo[2*i+1]=r;
    }
    return 1;
}
// -1 = bad output, -2 = cancelled. Fixed-size blocks allow instruments
// that require the declared block size. Drain old voices before each note.
typedef int (*Tick)(int blocks);
static int render(float *audio,int seconds,int gateMs,int note,int velocity,Tick tick){
    int blocks=0,quiet=0,off=0,last=0;
    int limit=seconds*RATE/BLOCK;
    int gate=(gateMs*RATE/1000+BLOCK-1)/BLOCK;
    float frame[2*BLOCK];
    midi(0xb0,120,0);
    for(int k=0;k<2*RATE/BLOCK;k++){
        if(!process_block(frame))return -1;
        if(tick(++blocks))return -2;
        quiet++;
        for(int s=0;s<BLOCK*2;s++){
            if(fabsf(frame[s])>.0001f){quiet=0;break;}
        }
        if(quiet>=6)break;
    }
    // Do not label a previous note's ringing tail as a new hit.
    if(quiet<6)return -3;
    midi(0x90,note,velocity);
    int result=0;
    for(int k=0;k<limit;k++){
        if(k>=gate && !off){ midi(0x80,note,0); off=1; }
        float *p=audio+k*BLOCK*2;
        if(!process_block(p)){result=-1;break;}
        if(tick(++blocks)){result=-2;break;}
        for(int s=0;s<2*BLOCK;s++)if(fabsf(p[s])>.0002f)last=k+1;
        if(off && k-last>RATE/3/BLOCK)break;
    }
    if(!off)midi(0x80,note,0);
    midi(0xb0,123,0);
    if(result<0||!last)return result;
    // Include up to 50 ms of silence, never unwritten data.
    int kept=last+4<limit?last+4:limit;
    return kept*BLOCK;
}
static void u32(unsigned char *p,uint32_t n){
    p[0]=n;p[1]=n>>8;p[2]=n>>16;p[3]=n>>24;
}
static int encode_wave(unsigned char *wav,const float *audio,int frames){
    memcpy(wav,"RIFF....WAVEfmt ....\1\0\2\0........\4\0\20\0data....",44);
    u32(wav+4,36+4*frames);u32(wav+16,16);u32(wav+24,RATE);
    u32(wav+28,RATE*4);u32(wav+40,frames*4);
    float peak=1;
    for(int i=0;i<frames*2;i++)if(fabsf(audio[i])>peak)peak=fabsf(audio[i]);
    int fade=RATE/200;
    for(int i=0;i<frames*2;i++){
        int left=frames-1-i/2;
        float scale=left<fade?(float)left/fade:1;
        int16_t sample=(int16_t)(audio[i]/peak*32767*scale);
        wav[44+i*2]=(uint8_t)sample;wav[45+i*2]=(uint16_t)sample>>8;
    }
    return 44+frames*4;
}
