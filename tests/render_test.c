// Test MIDI scheduling, stereo routing, silence and WAV encoding without a GUI.
#include "../collector/render.h"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

static int output, on, sustained, released, invalid;
static intptr_t receive(Effect *fx,int32_t op,int32_t index,intptr_t value,void *ptr,float opt){
    (void)fx;(void)index;(void)value;(void)opt;
    if(op==MIDI_EVENTS){
        Events *e=ptr;
        assert(e->count==1);
        Midi *m=e->list[0];
        assert(m->type==1 && m->size==32 && m->offset==0);
        assert((m->data[0]&15)==9);
        if(m->data[0]==0x99){
            assert(m->data[1]==36 && m->data[2]==112);
            on=1;
        }
        if(m->data[0]==0x89){
            assert(m->data[1]==36 && on);
            released++;on=0;
        }
    }
    return 0;
}
static void process(Effect *fx,float **in,float **out,int32_t frames){
    (void)fx;(void)in;
    assert(frames==BLOCK);
    if(on || sustained){
        out[output][0]=.5f;
        out[output+1][0]=-.5f;
    }
    if(invalid)out[0][1]=NAN;
}
static int cancel_after;
static int tick(int blocks){return blocks==cancel_after;}
static float audio[RATE*2];
static unsigned char wav[44+RATE*4];
static int hit(void){return render(audio,1,20,36,112,tick);}
int main(void){
    Effect fx={.magic=MAGIC,.dispatch=receive,.flags=REPLACES,.outputs=4,.replace=process};
    configure(&fx);
    host.channel=9;
    power(1);
    assert(valid_io());
    int frames=hit();
    assert(frames==6*BLOCK && released==1 && !on);
    assert(encode_wave(wav,audio,frames)==44+frames*4);
    assert(!memcmp(wav,"RIFF",4) && !memcmp(wav+8,"WAVE",4));
    assert(wav[44]==255 && wav[45]==63 && wav[46]==1 && wav[47]==192);
    output=2;
    assert(hit()==0);
    host.mix=1;
    assert(hit()==frames && !on);
    cancel_after=7;
    assert(hit()==-2 && !on);
    cancel_after=0;
    sustained=1;
    assert(hit()==-3 && !on);
    sustained=0;invalid=1;
    assert(hit()==-1 && !on);
    fx.outputs=MAX_CHANNELS+1;
    assert(!valid_io());
    power(0);
    printf("Render tests OK (%d-bit)\n",(int)(8*sizeof(void *)));
}
