// Integration test: run in a temporary directory containing TestInstrument.dll.
#define TEST_COLLECTOR
#include "../collector/collector.c"
#undef NDEBUG
#include <assert.h>
int main(void){
    OleInitialize(NULL);
    assert(createUI(GetModuleHandle(NULL)));
    ShowWindow(mainWindow,SW_SHOW);
    WCHAR path[MAX_PATH];
    assert(GetFullPathNameW(L"TestInstrument.dll",MAX_PATH,path,NULL));
    assert(loadPlugin(path));
    showEditor();
    assert(editing && GetWindow(editor,GW_CHILD));
    assert(GetCurrentDirectoryW(MAX_PATH,path));
    label(FOLDER,path);label(KIT,L"テスト Kit");
    label(LAST,L"38");label(VELS,L"64,112,64");
    CheckDlgButton(mainWindow,GM,BST_CHECKED);
    startJob(0);
    assert(busy);
    MSG msg;
    while(busy && GetMessageW(&msg,NULL,0,0)>0){
        TranslateMessage(&msg);DispatchMessageW(&msg);
    }
    assert(job.count==2 && !editing);
    assert(wcsstr(job.message,L"保存 4 件") && wcsstr(job.message,L"無音 2 件"));
    SendMessageW(mainWindow,WM_CLOSE,0,0);
    OleUninitialize();
    puts("Collector OK: 4 WAV files, 2 silent pads skipped");
    return 0;
}
