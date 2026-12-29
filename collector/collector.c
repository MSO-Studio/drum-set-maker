// Standalone Windows instrument host. Run one instance per loaded kit.
#ifndef UNICODE
#define UNICODE
#endif
#define _UNICODE
#define COBJMACROS
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <commctrl.h>
#include <commdlg.h>
#include <shobjidl.h>
#include <mmsystem.h>
#include <wchar.h>
#include <stdio.h>
#include <process.h>
#include "render.h"

enum { LOAD=10, EDITOR, INSTRUMENT, KIT, FOLDER, PICK, FIRST, LAST, VELS, CHANNEL,
       GATE, LIMIT, MULTI, REALTIME, GM, ALL_KEYS, PROBE, SAVE, CANCEL, BAR, STATUS, PROGRESS,
       DONE=WM_APP+1, RESIZE_EDITOR, CAPTURE_PROGRESS };
static HWND mainWindow, editor;
static HFONT font, bold;
static HMODULE module;
static int powered, editing, busy, requestedIdle;
static volatile LONG cancelled;
static char pluginDir[MAX_PATH*4];
static DWORD startTime;
static unsigned char *preview;
static struct {
    int probe, first, last, velocities[127], count, gate, seconds, gm;
    WCHAR folder[MAX_PATH],prefix[100],message[512];
} job;
static HWND item(int id){return GetDlgItem(mainWindow,id);}
static void label(int id,const WCHAR *text){SetWindowTextW(item(id),text);}
static void status(const WCHAR *text){label(STATUS,text);}
static intptr_t hostCall(Effect *fx,int32_t op,int32_t index,intptr_t value,void *ptr,float opt){
    (void)fx;(void)opt;
    switch(op){
    case 1:return 2400; // audioMasterVersion
    case 4:return 0; // All output pins have buffers, even if not mixed.
    case 6:return 1;
    case 7:return (intptr_t)&host.time;
    case 13:return 1;
    case 14:requestedIdle=1;return 1;
    case 15:
        if(!editor||index<=0||value<=0||index>8192||value>8192)return 0;
        PostMessageW(mainWindow,RESIZE_EDITOR,index,value);
        return 1;
    case 16:return RATE;
    case 17:return BLOCK;
    case 23:return busy?(host.realtime?2:4):1;
    case 32:if(ptr)strcpy(ptr,"Drum Set Maker");return 1;
    case 33:if(ptr)strcpy(ptr,"Drum Collector");return 1;
    case 34:return 1000;
    case 37:
        return ptr&&(!strcmp(ptr,"sendVstEvents")||!strcmp(ptr,"sendVstMidiEvent")||
                     !strcmp(ptr,"sendVstTimeInfo")||!strcmp(ptr,"sizeWindow"));
    case 38:return 1;
    case 41:return (intptr_t)pluginDir;
    default:return 0;
    }
}
static void hideEditor(void){
    if(editing){
        editing=0;KillTimer(mainWindow,1);
        dispatch(EDIT_CLOSE,0,NULL,0);
    }
    if(editor){DestroyWindow(editor);editor=NULL;}
}
static void unload(void){
    hideEditor();
    if(host.fx){
        if(powered)power(0);
        dispatch(CLOSE,0,NULL,0);
    }
    powered=0;host.fx=NULL;
    if(module)FreeLibrary(module);
    module=NULL;requestedIdle=0;
}
static void sizeEditor(int w,int h){
    RECT r={0,0,w,h};
    AdjustWindowRect(&r,WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU,FALSE);
    SetWindowPos(editor,NULL,0,0,r.right-r.left,r.bottom-r.top,SWP_NOMOVE|SWP_NOZORDER);
}
static void showEditor(void){
    if(editor){SetForegroundWindow(editor);return;}
    if(!host.fx||!(host.fx->flags&HAS_EDITOR)){status(L"専用画面がない音源です。");return;}
    editor=CreateWindowW(L"DSMEditor",L"Drum Collector   /   Instrument",
        WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_CLIPCHILDREN,30,30,900,650,
        mainWindow,NULL,GetModuleHandle(NULL),NULL);
    if(!editor){status(L"音源の画面を開けませんでした。");return;}
    EditorSize *r=NULL;
    dispatch(EDIT_SIZE,0,&r,0);
    if(r)sizeEditor(r->right-r->left,r->bottom-r->top);
    dispatch(EDIT_OPEN,0,editor,0);
    editing=1;
    r=NULL;dispatch(EDIT_SIZE,0,&r,0);
    if(r)sizeEditor(r->right-r->left,r->bottom-r->top);
    ShowWindow(editor,SW_SHOW);
    SetTimer(mainWindow,1,30,NULL);
}
static int loadPlugin(const WCHAR *path){
    unload();
    WCHAR dir[MAX_PATH];
    lstrcpynW(dir,path,MAX_PATH);
    WCHAR *slash=wcsrchr(dir,L'\\');
    if(slash)*slash=0;
    WideCharToMultiByte(CP_ACP,0,dir,-1,pluginDir,sizeof(pluginDir),NULL,NULL);
    module=LoadLibraryExW(path,NULL,LOAD_WITH_ALTERED_SEARCH_PATH);
    if(!module){
        status(GetLastError()==ERROR_BAD_EXE_FORMAT?
               L"DLL のビット数または形式を確認してください。x86 は32ビット、x64 は64ビットです。":
               L"DLL を開けません。音源本体と必要なランタイムのインストールを確認してください。");
        return 0;
    }
    Entry entry=(Entry)(void*)GetProcAddress(module,"VSTPluginMain");
    if(!entry)entry=(Entry)(void*)GetProcAddress(module,"main");
    Effect *fx=entry?entry(hostCall):NULL;
    if(!fx||fx->magic!=MAGIC||!fx->dispatch){
        status(L"VST2 インストゥルメントを認識できません。");unload();return 0;
    }
    configure(fx);
    if(!valid_io()){
        status(L"出力形式に対応していません。");unload();return 0;
    }
    power(1);powered=1;
    char name[256]={0};WCHAR display[256]={0};
    dispatch(GET_NAME,0,name,0);
    if(name[0])MultiByteToWideChar(CP_ACP,0,name,-1,display,256);
    if(!display[0]){
        const WCHAR *base=wcsrchr(path,L'\\');
        lstrcpynW(display,base?base+1:path,256);
        WCHAR *ext=wcsrchr(display,L'.');if(ext)*ext=0;
    }
    label(INSTRUMENT,display);label(KIT,L"");
    return 1;
}
static void choosePlugin(void){
    WCHAR file[MAX_PATH]={0};
    OPENFILENAMEW f={.lStructSize=sizeof(f),.hwndOwner=mainWindow,.lpstrFile=file,
        .nMaxFile=MAX_PATH,.lpstrFilter=L"VST 2 Instrument (*.dll)\0*.dll\0",
        .lpstrTitle=L"信頼できるインストール済み VST2 音源を選択",
        .Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST};
    if(!GetOpenFileNameW(&f))return;
    if(loadPlugin(file)){
        status(L"音源の画面でキットを読み込み、ロード完了後にキット名を入力してください。");
        showEditor();
    }
}
static void chooseFolder(void){
    IFileOpenDialog *dlg=NULL;
    if(FAILED(CoCreateInstance(&CLSID_FileOpenDialog,NULL,CLSCTX_INPROC_SERVER,
                               &IID_IFileOpenDialog,(void**)&dlg)))return;
    IFileOpenDialog_SetOptions(dlg,FOS_PICKFOLDERS|FOS_FORCEFILESYSTEM|FOS_PATHMUSTEXIST);
    IFileOpenDialog_SetTitle(dlg,L"単音ライブラリの保存先");
    IShellItem *folder=NULL;
    if(SUCCEEDED(IFileOpenDialog_Show(dlg,mainWindow))&&
       SUCCEEDED(IFileOpenDialog_GetResult(dlg,&folder))){
        PWSTR path=NULL;
        if(SUCCEEDED(IShellItem_GetDisplayName(folder,SIGDN_FILESYSPATH,&path))){
            label(FOLDER,path);CoTaskMemFree(path);
        }
        IShellItem_Release(folder);
    }
    IFileOpenDialog_Release(dlg);
}
static int tick(int blocks){
    if(host.realtime){
        int ms=MulDiv(blocks,BLOCK*1000,RATE)-(int)(GetTickCount()-startTime);
        if(ms>0)Sleep(ms);
    }
    return InterlockedCompareExchange(&cancelled,0,0)!=0;
}
static int saveFile(const unsigned char *data,int bytes,int note,int velocity){
    WCHAR path[MAX_PATH];
    int n=swprintf(path,MAX_PATH,L"%ls\\DSM_N%03d_V%03d_C%02d_%lc__%ls.wav",
        job.folder,note,velocity,host.channel+1,job.gm?L'G':L'A',job.prefix);
    if(n<=0||n>=MAX_PATH)return 0;
    HANDLE f=CreateFileW(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE)return 0;
    DWORD written=0;
    int ok=WriteFile(f,data,bytes,&written,NULL)&&written==(DWORD)bytes;
    if(!CloseHandle(f))ok=0;
    if(!ok)DeleteFileW(path);
    return ok;
}
static unsigned __stdcall collect(void *unused){
    (void)unused;
    int saved=0,silent=0,total=0,cut=0;
    int frames=job.seconds*RATE;
    float *audio=malloc(frames*2*sizeof(float));
    unsigned char *wav=malloc(44+frames*4);
    const WCHAR *reason=L"完了";
    if(!audio||!wav){reason=L"メモリが足りません";goto finish;}
    host.time.flags|=2;
    for(int note=job.first;note<=job.last;note++){
        for(int i=0;i<job.count;i++){
            int v=job.velocities[i];
            PostMessageW(mainWindow,CAPTURE_PROGRESS,++total,MAKELPARAM(note,v));
            startTime=GetTickCount();
            int count=render(audio,job.seconds,job.gate,note,v,tick);
            if(count<0){
                reason=count==-2?L"中断":count==-3?L"前の音が残っています。残響を短くするか収録秒数を増やしてください":L"音源の出力エラー";
                goto finish;
            }
            if(!count){silent++;continue;}
            int bytes=encode_wave(wav,audio,count);
            if(job.probe){
                preview=wav;wav=NULL;
                reason=L"試聴";goto finish;
            }
            if(!saveFile(wav,bytes,note,v)){
                reason=L"保存できません。空き容量・権限・パスの長さを確認してください";goto finish;
            }
            if(count>=frames-BLOCK)cut++;
            saved++;
        }
    }
finish:
    host.time.flags&=~2;
    free(audio);free(wav);
    if(job.probe && silent)reason=L"無音です。開始ノート・チャンネル・キットを確認してください";
    if(job.probe)swprintf(job.message,512,L"%ls",reason);
    else swprintf(job.message,512,L"%ls　保存 %d 件　無音 %d 件　上限到達 %d 件\r\n%ls",reason,saved,silent,cut,job.folder);
    PostMessageW(mainWindow,DONE,0,0);
    return 0;
}

static int number(int id,int lo,int hi){
    BOOL ok=FALSE;
    UINT n=GetDlgItemInt(mainWindow,id,&ok,FALSE);
    return ok && (int)n>=lo && (int)n<=hi?(int)n:-1;
}
static int velocityList(WCHAR *s){
    int seen[128]={0};
    while(*s){
        while(*s==L' '||*s==L','||*s==L'、')s++;
        if(!*s)break;
        WCHAR *end=NULL;long v=wcstol(s,&end,10);
        if(v<1||v>127||(*end && *end!=L',' && *end!=L' ' && *end!=L'、'))return 0;
        if(!seen[v])job.velocities[job.count++]=(int)v;
        seen[v]=1;s=end;
    }
    return job.count>0;
}
static int readName(int id,WCHAR *dst){
    WCHAR text[41];GetWindowTextW(item(id),text,41);
    int p=0;
    for(int i=0;text[i];i++){
        WCHAR c=text[i];
        if(c<L' '||wcschr(L"<>:\"/\\|?*",c))c=L'-';
        if(c==L'_'&&p && dst[p-1]==L'_')c=L'-';
        if((c==L' '||c==L'_')&&!p)continue;
        dst[p++]=c;
    }
    while(p && (dst[p-1]==L' '||dst[p-1]==L'.'||dst[p-1]==L'_'))p--;
    dst[p]=0;return p>0;
}
static int outputDir(void){
    WCHAR synth[41],kit[41],parent[MAX_PATH];
    if(!readName(INSTRUMENT,synth)||!readName(KIT,kit)){
        status(L"音源名とキット名を入力してください。");return 0;
    }
    swprintf(job.prefix,100,L"%ls__%ls",synth,kit);
    GetWindowTextW(item(FOLDER),parent,MAX_PATH);
    if(!parent[0]||wcslen(parent)+wcslen(job.prefix)+60>=MAX_PATH){
        status(L"短い保存先パスを選択してください。");return 0;
    }
    SYSTEMTIME t;GetLocalTime(&t);
    swprintf(job.folder,MAX_PATH,L"%ls\\DSM_%04d%02d%02d_%02d%02d%02d_%03d",parent,
             t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,t.wMilliseconds);
    if(!CreateDirectoryW(job.folder,NULL)){status(L"出力フォルダを作れません。書き込み権限を確認してください。");return 0;}
    return 1;
}
static void unlock(int locked){
    busy=locked;
    for(int i=LOAD;i<=SAVE;i++)EnableWindow(item(i),!locked);
    EnableWindow(item(CANCEL),locked);
}
static void releasePreview(void){
    if(preview){
        PlaySoundW(NULL,NULL,0);free(preview);preview=NULL;
    }
}
static void startJob(int probe){
    if(!host.fx){status(L"最初に VST2 音源の DLL を選択してください。");return;}
    if(!valid_io()){status(L"この音源の入出力数には対応していません。");return;}
    memset(&job,0,sizeof(job));
    job.probe=probe;
    job.first=number(FIRST,0,127);job.last=number(LAST,0,127);
    int ch=number(CHANNEL,1,16);
    job.seconds=number(LIMIT,1,15);job.gate=number(GATE,10,14000);
    WCHAR velocities[512];GetWindowTextW(item(VELS),velocities,512);
    if(job.first<0||job.last<job.first||ch<1||!velocityList(velocities)){
        status(L"ノート 0～127、チャンネル 1～16、ベロシティ 1～127 を指定してください。");return;
    }
    if(job.gate<0||job.seconds<1||job.gate>=job.seconds*1000){
        status(L"上限は 1～15 秒、ゲートは 10～14000 ms で上限より短くしてください。");return;
    }
    host.realtime=IsDlgButtonChecked(mainWindow,REALTIME)==BST_CHECKED;
    host.mix=IsDlgButtonChecked(mainWindow,MULTI)==BST_CHECKED;
    host.channel=ch-1;
    job.gm=IsDlgButtonChecked(mainWindow,GM)==BST_CHECKED;
    if(probe){job.last=job.first;job.count=1;}
    else if(!outputDir())return;
    releasePreview();hideEditor();unlock(1);
    SendMessageW(item(BAR),PBM_SETRANGE32,0,(job.last-job.first+1)*job.count);
    SendMessageW(item(BAR),PBM_SETPOS,0,0);
    InterlockedExchange(&cancelled,0);
    uintptr_t thread=_beginthreadex(NULL,0,collect,NULL,0,NULL);
    if(!thread){unlock(0);status(L"収録を開始できませんでした。");return;}
    CloseHandle((HANDLE)thread);
}

static HWND control(LPCWSTR type,int id,LPCWSTR text,int x,int y,int w,int h,DWORD style,int strong){
    HWND child=CreateWindowExW(!wcscmp(type,L"EDIT")?WS_EX_CLIENTEDGE:0,type,text,
        WS_CHILD|WS_VISIBLE|style,x,y,w,h,mainWindow,(HMENU)(INT_PTR)id,GetModuleHandle(NULL),NULL);
    SendMessageW(child,WM_SETFONT,(WPARAM)(strong?bold:font),TRUE);
    return child;
}
static void field(int id,LPCWSTR caption,LPCWSTR initial,int x,int y,int w,int length,DWORD style){
    control(L"STATIC",0,caption,x,y,w,23,SS_LEFT,0);
    HWND e=control(L"EDIT",id,initial,x,y+24,w,29,ES_AUTOHSCROLL|WS_TABSTOP|style,0);
    SendMessageW(e,EM_SETLIMITTEXT,length,0);
}
static void ui(void){
    font=CreateFontW(-15,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Meiryo UI");
    bold=CreateFontW(-17,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Meiryo UI");
    control(L"STATIC",0,L"01   インストゥルメント",20,18,250,28,0,1);
    control(L"BUTTON",LOAD,L"VST2 DLL を選択…",297,12,174,35,WS_TABSTOP,0);
    control(L"BUTTON",EDITOR,L"音源画面を開く",480,12,160,35,WS_TABSTOP,0);
    field(INSTRUMENT,L"音源名",L"",20,60,260,40,0);
    field(KIT,L"キット名（音源側で選択した名前を入力）",L"",295,60,345,40,0);
    field(FOLDER,L"保存先（検索フォルダの中を推奨）",L"",20,127,516,MAX_PATH-1,ES_READONLY);
    control(L"BUTTON",PICK,L"参照…",544,150,96,31,WS_TABSTOP,0);
    control(L"STATIC",0,L"02   自動収録",20,204,210,27,0,1);
    control(L"BUTTON",ALL_KEYS,L"全鍵盤  0 – 127",156,200,143,30,WS_TABSTOP,0);
    control(L"STATIC",0,L"44.1 kHz   /   16 bit   /   Stereo WAV",300,206,340,24,SS_RIGHT,0);
    field(FIRST,L"開始ノート",L"36",20,243,90,3,ES_NUMBER);
    field(LAST,L"終了ノート",L"81",120,243,90,3,ES_NUMBER);
    field(CHANNEL,L"MIDI Ch",L"1",220,243,75,2,ES_NUMBER);
    field(VELS,L"ベロシティ（複数はカンマ区切り）",L"64,100,127",305,243,335,511,0);
    field(GATE,L"ゲート (ms)",L"250",20,310,105,5,ES_NUMBER);
    field(LIMIT,L"上限 (秒)",L"5",136,310,92,2,ES_NUMBER);
    control(L"BUTTON",MULTI,L"全出力をミックス",248,308,172,28,WS_TABSTOP|BS_AUTOCHECKBOX,0);
    control(L"BUTTON",REALTIME,L"実時間で収録",438,308,192,28,WS_TABSTOP|BS_AUTOCHECKBOX,0);
    control(L"BUTTON",GM,L"GM ドラム配列を分類に使う",248,339,336,28,WS_TABSTOP|BS_AUTOCHECKBOX,0);
    control(L"BUTTON",PROBE,L"開始ノートを試聴",20,391,195,43,WS_TABSTOP,0);
    control(L"BUTTON",SAVE,L"収録開始",225,391,255,43,WS_TABSTOP,1);
    control(L"BUTTON",CANCEL,L"中断",490,391,150,43,WS_TABSTOP,0);
    control(PROGRESS_CLASSW,BAR,L"",20,455,620,14,PBS_SMOOTH,0);
    control(L"STATIC",STATUS,L"信頼できる音源の DLL を選択してください。\r\nキットごとに収録します。試聴前に音量を下げてください。",20,485,620,86,SS_LEFT|SS_NOPREFIX,0);
    unlock(0);
}
static LRESULT CALLBACK windowProc(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_CREATE && !mainWindow){
        mainWindow=hwnd;ui();return 0;
    }
    if(hwnd!=mainWindow){
        if(msg==WM_CLOSE && hwnd==editor){hideEditor();return 0;}
        return DefWindowProcW(hwnd,msg,wp,lp);
    }
    switch(msg){
    case WM_COMMAND:
        if(HIWORD(wp)!=BN_CLICKED)return 0;
        if(busy){if(LOWORD(wp)==CANCEL)InterlockedExchange(&cancelled,1);return 0;}
        switch(LOWORD(wp)){
        case LOAD:choosePlugin();break;
        case ALL_KEYS:label(FIRST,L"0");label(LAST,L"127");break;
        case EDITOR:showEditor();break;
        case PICK:chooseFolder();break;
        case PROBE:case SAVE:startJob(LOWORD(wp)==PROBE);break;
        }
        return 0;
    case RESIZE_EDITOR:if(editor)sizeEditor((int)wp,(int)lp);return 0;
    case WM_TIMER:
        if(editing&&!busy){
            dispatch(EDIT_IDLE,0,NULL,0);
            if(requestedIdle && editing)dispatch(53,0,NULL,0);
        }
        return 0;
    case CAPTURE_PROGRESS:{
        WCHAR s[128];
        swprintf(s,128,L"Note %d   /   Velocity %d   ·   %d / %d",LOWORD(lp),HIWORD(lp),(int)wp,(job.last-job.first+1)*job.count);
        status(s);SendMessageW(item(BAR),PBM_SETPOS,wp,0);return 0;
    }
    case DONE:
        unlock(0);status(job.message);
        if(preview&&!PlaySoundW((LPCWSTR)preview,NULL,SND_MEMORY|SND_ASYNC|SND_NODEFAULT))
            status(L"試聴出力を開けませんでした。Windows のオーディオ設定を確認してください。");
        return 0;
    case WM_CLOSE:
        if(busy){InterlockedExchange(&cancelled,1);return 0;}
        releasePreview();unload();DestroyWindow(hwnd);return 0;
    case WM_DESTROY:PostQuitMessage(0);return 0;
    }
    return DefWindowProcW(hwnd,msg,wp,lp);
}
static int createUI(HINSTANCE instance){
    INITCOMMONCONTROLSEX controls={sizeof(controls),ICC_PROGRESS_CLASS};
    InitCommonControlsEx(&controls);
    WNDCLASSW cls={.lpfnWndProc=windowProc,.hInstance=instance,.hCursor=LoadCursorW(NULL,IDC_ARROW),
                   .hbrBackground=(HBRUSH)(COLOR_BTNFACE+1),.lpszClassName=L"DSMCollector"};
    if(!RegisterClassW(&cls))return 0;
    cls.lpszClassName=L"DSMEditor";
    if(!RegisterClassW(&cls))return 0;
    DWORD style=WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX;
    RECT size={0,0,660,575};
    AdjustWindowRect(&size,style,FALSE);
    return CreateWindowW(L"DSMCollector",sizeof(void*)==8?L"Drum Collector   ·   VST2 x64":L"Drum Collector   ·   VST2 x86",
            style,CW_USEDEFAULT,CW_USEDEFAULT,size.right-size.left,size.bottom-size.top,NULL,NULL,instance,NULL)!=NULL;
}
#ifndef TEST_COLLECTOR
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE prev,PWSTR args,int show){
    (void)prev;(void)args;
    OleInitialize(NULL);
    if(!createUI(instance))return 1;
    ShowWindow(mainWindow,show);
    MSG msg;
    while(GetMessageW(&msg,NULL,0,0)>0){
        if(!IsDialogMessageW(mainWindow,&msg)){TranslateMessage(&msg);DispatchMessageW(&msg);}
    }
    OleUninitialize();return 0;
}
#endif
