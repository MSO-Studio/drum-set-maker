// Synthetic VST2-compatible test instrument. Two mapped notes, one silent key.
// No external audio, kit files or SDK required.
#include "../collector/interface.h"
#include <windows.h>
#include <math.h>
#include <string.h>

static Effect effect;
static int on, key, frame, velocity;
static HWND text;
static Dispatch host;
static intptr_t dispatch(Effect *fx,int32_t op,int32_t index,intptr_t value,void *ptr,float opt){
    (void)fx;(void)index;(void)opt;
    static EditorSize size={0,0,92,420};
    switch(op){
    case EDIT_SIZE:*(EditorSize**)ptr=&size;return 1;
    case EDIT_OPEN:
        text=CreateWindowW(L"STATIC",L"Drum Collector  /  Test Kit\r\n36  Kick    |    37  Silent    |    38  Snare",
            WS_VISIBLE|WS_CHILD|SS_CENTER,0,20,420,65,(HWND)ptr,NULL,NULL,NULL);
        return text!=NULL;
    case EDIT_CLOSE:DestroyWindow(text);text=NULL;return 1;
    case GET_NAME:strcpy(ptr,"DSM Test");return 1;
    case GET_API:return 2400;
    case POWER:on=(int)value;key=-1;return 1;
    case MIDI_EVENTS:{
        Events *events=ptr;
        const Midi *m=events->list[0];
        if(!on||m->type!=1||m->size!=32)return 0;
        if((m->data[0]&0xf0)==0x90){
            key=m->data[1];velocity=m->data[2];frame=0;
        }
        if((m->data[0]&0xf0)==0xb0 && m->data[1]==120)key=-1;
        return 1;
    }
    default:return 0;
    }
}
static void process(Effect *fx,float **inputs,float **outputs,int32_t n){
    (void)inputs;
    int rate=host(fx,16,0,0,NULL,0);
    for(int i=0;i<n;i++,frame++){
        double t=(double)frame/rate;
        double sound=0;
        if(on && key==36)sound=sin(6.283185307*64*t);
        if(on && key==38)sound=.52*sin(6.283185307*185*t)+.48*sin(6.283185307*4830*t);
        outputs[0][i]=outputs[1][i]=(float)(sound*velocity/150*exp(-14*t));
    }
}
__declspec(dllexport) Effect *VSTPluginMain(Dispatch callback){
    host=callback;
    if(host(NULL,1,0,0,NULL,0)!=2400)return NULL;
    effect=(Effect){.magic=MAGIC,.dispatch=dispatch,.flags=HAS_EDITOR|REPLACES|256,
                    .programs=1,.outputs=2,.replace=process,.uid=0x44534d54};
    return &effect;
}
