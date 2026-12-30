; KH Control setup. Built by build.sh. Installs for this Windows user only, so it needs no administrator.
Unicode true
!include MUI2.nsh
!include x64.nsh
Name "KH Control"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\KH Control"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ManifestDPIAware true
VIProductVersion "${VERSION}.0.0"
VIAddVersionKey ProductName "KH Control"
VIAddVersionKey FileDescription "KH Control setup"
VIAddVersionKey CompanyName "tryptz"
VIAddVersionKey LegalCopyright "tryptz"
VIAddVersionKey FileVersion "${VERSION}"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\KH Control"
!define MINE "$LOCALAPPDATA\KH80 Control"      ; the same folder the app has always used
!define MUI_ICON "../icon.ico"
!define MUI_UNICON "../icon.ico"
!define MUI_WELCOMEPAGE_TEXT "Volume, EQ, measuring and room layout for Neumann KH 80 DSP speakers.$\r$\n$\r$\nUnofficial. Not made or supported by Neumann. Use at your own risk.$\r$\n$\r$\nIf KH Control is open, close it first."
!define MUI_FINISHPAGE_RUN "$INSTDIR\KH Control.exe"
!define MUI_FINISHPAGE_TEXT "KH Control is ready.$\r$\n$\r$\nTurn your music down before you connect to the speakers for the first time. $\"KH Control practice$\" in the Start menu lets you try everything with pretend speakers."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro Closed un
Function ${un}Closed
  again:
  FindWindow $0 "" "KH 80 Control"
  ${If} $0 = 0
    FindWindow $0 "" "KH 80 Control (practice)"
  ${EndIf}
  ${If} $0 <> 0
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Close KH Control, then press Retry." /SD IDCANCEL IDRETRY again
    Abort
  ${EndIf}
FunctionEnd
!macroend
!insertmacro Closed ""
!insertmacro Closed "un."

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "KH Control needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Section
  Call Closed
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR"
  File /r "${FROM}/*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\KH Control"
  CreateShortcut "$SMPROGRAMS\KH Control\KH Control.lnk" "$INSTDIR\KH Control.exe"
  CreateShortcut "$SMPROGRAMS\KH Control\KH Control practice.lnk" "$INSTDIR\KH Control.exe" "--practice"
  CreateShortcut "$DESKTOP\KH Control.lnk" "$INSTDIR\KH Control.exe"
  WriteRegStr HKCU "${KEY}" DisplayName "KH Control"
  WriteRegStr HKCU "${KEY}" DisplayVersion "${VERSION}"
  WriteRegStr HKCU "${KEY}" Publisher "tryptz"
  WriteRegStr HKCU "${KEY}" DisplayIcon "$INSTDIR\KH Control.exe"
  WriteRegStr HKCU "${KEY}" InstallLocation "$INSTDIR"
  WriteRegStr HKCU "${KEY}" UninstallString '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" QuietUninstallString '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" NoModify 1
  WriteRegDWORD HKCU "${KEY}" NoRepair 1
  Call Bring
  Call WebView
SectionEnd

; The zip version could keep its measurements beside itself. Copy them over once; the old folder stays as it is.
Function Bring
  IfSilent done
  IfFileExists "${MINE}\settings.json" done
  MessageBox MB_YESNO|MB_ICONQUESTION "Did you use KH80 Control before, from a folder?$\r$\n$\r$\nChoose Yes to bring your measurements, presets and room along. Then pick the folder that has KH80 Control.exe in it." IDNO done
  pick:
  nsDialogs::SelectFolderDialog "The folder with KH80 Control.exe" ""
  Pop $0
  StrCmp $0 error done
  IfFileExists "$0\data\settings.json" copy
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "There is no KH80 Control data in that folder. It should have a folder named $\"data$\" in it." IDRETRY pick
  Goto done
  copy:
  CreateDirectory "${MINE}"
  ClearErrors
  CopyFiles /SILENT "$0\data\*.*" "${MINE}"
  IfErrors 0 done
  MessageBox MB_ICONEXCLAMATION "Some of your data couldn't be copied. The old folder is unchanged."
  done:
FunctionEnd

; Windows 11 and up-to-date Windows 10 have this already. It draws the app's window.
Function WebView
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $0 == ""
    MessageBox MB_YESNO|MB_ICONQUESTION "KH Control also needs Microsoft Edge WebView2, which isn't on this PC. Open Microsoft's download page?" /SD IDNO IDNO skip
    ExecShell open "https://developer.microsoft.com/microsoft-edge/webview2/#download"
    skip:
  ${EndIf}
FunctionEnd

Section Uninstall
  Call un.Closed
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\KH Control.exe"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  RMDir /r "$SMPROGRAMS\KH Control"
  Delete "$DESKTOP\KH Control.lnk"
  DeleteRegKey HKCU "${KEY}"
  MessageBox MB_ICONINFORMATION "KH Control is removed. Your measurements and presets are still in:$\r$\n${MINE}" /SD IDOK
SectionEnd
