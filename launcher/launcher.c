#include <windows.h>
int WINAPI wWinMain(HINSTANCE h,HINSTANCE p,PWSTR a,int s){
  static wchar_t d[32768],c[65536]; DWORD n=GetModuleFileNameW(0,d,32768); while(n&&d[n-1]!=L'\\')n--; d[n?n-1:0]=0;
  wsprintfW(c,L"\"%.900s\\python\\pythonw.exe\" -I \"%.900s\\app\\app.py\" %.200s",d,d,a);
  STARTUPINFOW si={sizeof si}; PROCESS_INFORMATION pi;
  if(!CreateProcessW(0,c,0,0,FALSE,0,0,d,&si,&pi)){
    int ja=(GetUserDefaultUILanguage()&0x3FF)==0x11;
    MessageBoxW(0,ja?L"起動に必要なファイルが見つかりません。\nZIPを「すべて展開」してから、展開したフォルダの中のアプリを開いてください。":L"Files needed to start are missing.\nUse Extract All on the ZIP, then open the app inside the extracted folder.",ja?L"MCU鑑定":L"MCU Appraiser",MB_ICONERROR); return 1;}
  CloseHandle(pi.hThread); CloseHandle(pi.hProcess); return 0; }
