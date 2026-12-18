#define AppExe "ft-battery-bridge.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId=FTBatteryBridge
AppName=FT Battery Bridge
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\FT Battery Bridge
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
AppMutex=FTBatteryBridge.SingleInstance
SetupIconFile=..\src\ft_battery_bridge\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputBaseFilename=FT-Battery-Bridge-Setup
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "{#Payload}\..\license.en.txt"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"; LicenseFile: "{#Payload}\..\license.ja.txt"

[CustomMessages]
en.Options=Shortcuts and startup
ja.Options=ショートカットと自動起動
en.Prompt=Choose options for your Windows account.
ja.Prompt=現在のWindowsユーザー向けの設定を選択してください。
en.StartMenu=Add to the Start menu
ja.StartMenu=スタートメニューに追加する
en.Desktop=Create a desktop shortcut
ja.Desktop=デスクトップにショートカットを作成する
en.Startup=Start FT Battery Bridge at sign-in
ja.Startup=Windowsへのサインイン時にFT Battery Bridgeを起動する
en.RemoveData=Delete settings and the remembered device address? Portable copies share this data.
ja.RemoveData=設定と記憶した機器のアドレスも削除しますか？ ポータブル版でも同じデータを使用します。
en.RemoveError=Some user data could not be removed.
ja.RemoveError=一部のユーザーデータを削除できませんでした。
en.StartupRemoveError=Could not remove the FT Battery Bridge auto-start entry.
ja.StartupRemoveError=FT Battery Bridge の自動起動登録を解除できませんでした。
en.OptionOn=On
ja.OptionOn=オン
en.OptionOff=Off
ja.OptionOff=オフ

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[InstallDelete]
Type: files; Name: "{userprograms}\FT Battery Bridge.lnk"; Check: RemoveMenu
Type: files; Name: "{userdesktop}\FT Battery Bridge.lnk"; Check: RemoveDesktop

[Icons]
Name: "{userprograms}\FT Battery Bridge"; Filename: "{app}\{#AppExe}"; Check: AddMenu
Name: "{userdesktop}\FT Battery Bridge"; Filename: "{app}\{#AppExe}"; Check: AddDesktop

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "FTBatteryBridge"; ValueData: """{app}\{#AppExe}"""; Check: StartAtLoginNormal
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "FTBatteryBridge"; ValueData: """{app}\{#AppExe}"" --minimized"; Check: StartAtLoginMinimized
Root: HKCU; Subkey: "{#RunKey}"; ValueType: none; ValueName: "FTBatteryBridge"; Flags: deletevalue; Check: RemoveStartup

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,FT Battery Bridge}"; Flags: postinstall nowait skipifsilent

[Code]
var
  OptionsPage: TInputOptionWizardPage;
  LastOptionsDir: String;

function RegisteredMinimizedForDir(Dir: String): Boolean;
var
  Command: String;
begin
  Result := RegQueryStringValue(HKCU, '{#RunKey}', 'FTBatteryBridge', Command) and
    (CompareText(Command, '"' + AddBackslash(Dir) + '{#AppExe}" --minimized') = 0);
end;

function RegisteredForDir(Dir: String): Boolean;
var
  Command: String;
begin
  Result := RegQueryStringValue(HKCU, '{#RunKey}', 'FTBatteryBridge', Command) and
    ((CompareText(Command, '"' + AddBackslash(Dir) + '{#AppExe}"') = 0) or
     RegisteredMinimizedForDir(Dir));
end;

procedure InitializeWizard;
begin
  OptionsPage := CreateInputOptionPage(wpSelectDir, CustomMessage('Options'),
    CustomMessage('Prompt'), '', False, False);
  OptionsPage.Add(CustomMessage('StartMenu'));
  OptionsPage.Add(CustomMessage('Desktop'));
  OptionsPage.Add(CustomMessage('Startup'));
  OptionsPage.Values[0] := GetPreviousData('Menu', '1') = '1';
  OptionsPage.Values[1] := GetPreviousData('Desktop', '0') = '1';
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpLicense then
    Log('FTBatteryBridge: license page ready');
  { 初期化時は保存先が未確定。同じ保存先で前後した場合は手動選択を維持する }
  if CurPageID = OptionsPage.ID then
  begin
    if CompareText(LastOptionsDir, WizardDirValue) <> 0 then
    begin
      LastOptionsDir := WizardDirValue;
      OptionsPage.Values[2] := RegisteredForDir(LastOptionsDir);
    end;
  end;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'Menu', IntToStr(Ord(OptionsPage.Values[0])));
  SetPreviousData(PreviousDataKey, 'Desktop', IntToStr(Ord(OptionsPage.Values[1])));
end;

function AddMenu: Boolean;
begin
  Result := OptionsPage.Values[0];
end;

function AddDesktop: Boolean;
begin
  Result := OptionsPage.Values[1];
end;

function RemoveMenu: Boolean;
begin
  Result := (GetPreviousData('Menu', '0') = '1') and not AddMenu;
end;

function RemoveDesktop: Boolean;
begin
  Result := (GetPreviousData('Desktop', '0') = '1') and not AddDesktop;
end;

function StartAtLogin: Boolean;
begin
  if LastOptionsDir = '' then
    Result := RegisteredForDir(WizardDirValue)
  else
    Result := OptionsPage.Values[2];
end;

function StartAtLoginMinimized: Boolean;
begin
  Result := StartAtLogin and RegisteredMinimizedForDir(WizardDirValue);
end;

function StartAtLoginNormal: Boolean;
begin
  Result := StartAtLogin and not StartAtLoginMinimized;
end;

function OptionLine(Key: String; Enabled: Boolean): String;
begin
  Result := CustomMessage(Key) + ' - ';
  if Enabled then
    Result := Result + CustomMessage('OptionOn')
  else
    Result := Result + CustomMessage('OptionOff');
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  { 標準の保存先表示に、独自ページでの選択を追加する }
  Result := MemoDirInfo + NewLine + NewLine + CustomMessage('Options') +
    NewLine + Space + OptionLine('StartMenu', AddMenu) +
    NewLine + Space + OptionLine('Desktop', AddDesktop) +
    NewLine + Space + OptionLine('Startup', StartAtLogin);
end;

function RemoveStartup: Boolean;
begin
  Result := not StartAtLogin and RegisteredForDir(WizardDirValue);
end;

procedure RemoveDataFile(Name: String);
begin
  if FileExists(Name) and not DeleteFile(Name) then
    MsgBox(CustomMessage('RemoveError'), mbError, MB_OK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep <> usPostUninstall then Exit;
  { 別の場所に登録されたポータブル版には触れない }
  if RegisteredForDir(ExpandConstant('{app}')) then
    if not RegDeleteValue(HKCU, '{#RunKey}', 'FTBatteryBridge') then
      SuppressibleMsgBox(CustomMessage('StartupRemoveError'), mbError, MB_OK, IDOK);
  if UninstallSilent then Exit;
  DataDir := ExpandConstant('{userappdata}\FTBatteryBridge');
  if not (FileExists(DataDir + '\settings.json') or FileExists(DataDir + '\state.json')) then Exit;
  if MsgBox(CustomMessage('RemoveData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
  begin
    RemoveDataFile(DataDir + '\settings.json');
    RemoveDataFile(DataDir + '\state.json');
    RemoveDir(DataDir);
  end;
end;
