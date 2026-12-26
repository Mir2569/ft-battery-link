#define AppExe "ft-battery-link.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId=FTBatteryLink
AppName=FT Battery Link
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\FT Battery Link
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
AppMutex=FTBatteryLink.SingleInstance,FTBatteryBridge.SingleInstance
SetupIconFile=..\src\ft_battery_link\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputBaseFilename=FT-Battery-Link-Setup
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "{#Payload}\..\license.en.txt"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"; LicenseFile: "{#Payload}\..\license.ja.txt"

[CustomMessages]
ja.LegacyInstalled=FT Battery Bridge をトレイから終了し、Windows の設定からアンインストールしてください。データ削除は「いいえ」を選び、このセットアップを再実行してください。初回起動時に設定を引き継ぎます。
en.LegacyInstalled=Quit FT Battery Bridge from the tray and uninstall it in Windows Settings. Choose No when asked to delete data, then run this setup again. Settings will transfer on first launch.
en.Options=Shortcuts and startup
ja.Options=ショートカットと自動起動
en.Prompt=Choose options for your Windows account.
ja.Prompt=現在のWindowsユーザー向けの設定を選択してください。
en.StartMenu=Add to the Start menu
ja.StartMenu=スタートメニューに追加する
en.Desktop=Create a desktop shortcut
ja.Desktop=デスクトップにショートカットを作成する
en.Startup=Start FT Battery Link at sign-in
ja.Startup=Windowsへのサインイン時にFT Battery Linkを起動する
en.SteamVRDriver=Register SteamVR virtual battery driver (show FT in XSOverlay wrist battery list)
ja.SteamVRDriver=SteamVR 仮想バッテリードライバーを登録する（XSOverlay 手首電池一覧に FT を表示）
en.RemoveData=Delete settings and the remembered device address? Portable copies share this data.
ja.RemoveData=設定と記憶した機器のアドレスも削除しますか？ ポータブル版でも同じデータを使用します。
en.RemoveError=Some user data could not be removed.
ja.RemoveError=一部のユーザーデータを削除できませんでした。
en.StartupRemoveError=Could not remove the FT Battery Link auto-start entry.
ja.StartupRemoveError=FT Battery Link の自動起動登録を解除できませんでした。
en.SteamVRRegisterFailed=Could not register the SteamVR virtual battery driver automatically (vrpathreg.exe was not found or returned an error). After installing SteamVR, you can register it manually with:%nvrpathreg.exe adddriver "%1"
ja.SteamVRRegisterFailed=SteamVR 仮想バッテリードライバーを自動登録できませんでした（vrpathreg.exe が見つからないか、実行に失敗しました）。SteamVR 導入後、必要に応じて次のコマンドで手動登録してください:%nvrpathreg.exe adddriver "%1"
en.SteamVRUnregisterFailed=Could not unregister the SteamVR virtual battery driver automatically. Run the following command manually to remove the remaining entry:%nvrpathreg.exe removedriver "%1"
ja.SteamVRUnregisterFailed=SteamVR 仮想バッテリードライバーの登録を自動解除できませんでした。登録が残っている場合は次のコマンドで手動解除してください:%nvrpathreg.exe removedriver "%1"
en.OptionOn=On
ja.OptionOn=オン
en.OptionOff=Off
ja.OptionOff=オフ

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[InstallDelete]
Type: files; Name: "{userprograms}\FT Battery Link.lnk"; Check: RemoveMenu
Type: files; Name: "{userdesktop}\FT Battery Link.lnk"; Check: RemoveDesktop

[UninstallDelete]
Type: filesandordirs; Name: "{app}\lib\pystray\__pycache__"
Type: filesandordirs; Name: "{app}\lib\pystray\_util\__pycache__"

[Icons]
Name: "{userprograms}\FT Battery Link"; Filename: "{app}\{#AppExe}"; Check: AddMenu
Name: "{userdesktop}\FT Battery Link"; Filename: "{app}\{#AppExe}"; Check: AddDesktop

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "FTBatteryLink"; ValueData: """{app}\{#AppExe}"""; Check: StartAtLoginNormal
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "FTBatteryLink"; ValueData: """{app}\{#AppExe}"" --minimized"; Check: StartAtLoginMinimized
Root: HKCU; Subkey: "{#RunKey}"; ValueType: none; ValueName: "FTBatteryLink"; Flags: deletevalue; Check: RemoveStartup

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,FT Battery Link}"; Flags: postinstall nowait skipifsilent

[Code]
var
  OptionsPage: TInputOptionWizardPage;
  LastOptionsDir: String;

function InitializeSetup: Boolean;
begin
  Result := not RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\FTBatteryBridge_is1');
  if not Result then
    SuppressibleMsgBox(CustomMessage('LegacyInstalled'), mbError, MB_OK, IDOK);
end;

function RegisteredMinimizedForDir(Dir: String): Boolean;
var
  Command: String;
begin
  Result := RegQueryStringValue(HKCU, '{#RunKey}', 'FTBatteryLink', Command) and
    (CompareText(Command, '"' + AddBackslash(Dir) + '{#AppExe}" --minimized') = 0);
end;

function RegisteredForDir(Dir: String): Boolean;
var
  Command: String;
begin
  Result := RegQueryStringValue(HKCU, '{#RunKey}', 'FTBatteryLink', Command) and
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
  OptionsPage.Add(CustomMessage('SteamVRDriver'));
  OptionsPage.Values[0] := GetPreviousData('Menu', '1') = '1';
  OptionsPage.Values[1] := GetPreviousData('Desktop', '0') = '1';
  OptionsPage.Values[3] := GetPreviousData('SteamVRDriver', '1') = '1';
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpLicense then
    Log('FTBatteryLink: license page ready');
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
  SetPreviousData(PreviousDataKey, 'SteamVRDriver', IntToStr(Ord(OptionsPage.Values[3])));
end;

function RegisterSteamVRDriver: Boolean;
begin
  Result := OptionsPage.Values[3];
end;

function IsJsonWs(Ch: Char): Boolean;
begin
  Result := (Ch = ' ') or (Ch = #9) or (Ch = #13) or (Ch = #10);
end;

function HexDigitValue(Ch: Char): Integer;
begin
  if (Ch >= '0') and (Ch <= '9') then
    Result := Ord(Ch) - Ord('0')
  else if (Ch >= 'a') and (Ch <= 'f') then
    Result := 10 + Ord(Ch) - Ord('a')
  else if (Ch >= 'A') and (Ch <= 'F') then
    Result := 10 + Ord(Ch) - Ord('A')
  else
    Result := -1;
end;

function ParseJsonStringAt(const Text: String; var PosIdx: Integer; var Value: String): Boolean;
var
  Len, Code, D, K: Integer;
  Ch: Char;
begin
  Result := False;
  Value := '';
  Len := Length(Text);
  if (PosIdx > Len) or (Text[PosIdx] <> '"') then Exit;
  Inc(PosIdx);
  while PosIdx <= Len do
  begin
    Ch := Text[PosIdx];
    Inc(PosIdx);
    if Ch = '"' then
    begin
      Result := True;
      Exit;
    end;
    if Ch = '\' then
    begin
      if PosIdx > Len then Exit;
      Ch := Text[PosIdx];
      Inc(PosIdx);
      case Ch of
        '"', '\', '/': Value := Value + Ch;
        'b': Value := Value + #8;
        'f': Value := Value + #12;
        'n': Value := Value + #10;
        'r': Value := Value + #13;
        't': Value := Value + #9;
        'u':
          begin
            if PosIdx + 3 > Len then Exit;
            Code := 0;
            for K := 0 to 3 do
            begin
              D := HexDigitValue(Text[PosIdx + K]);
              if D < 0 then Exit;
              Code := (Code * 16) + D;
            end;
            if Code <= 0 then Exit;
            PosIdx := PosIdx + 4;
            Value := Value + Chr(Code);
          end;
      else
        Exit;
      end;
    end
    else
      Value := Value + Ch;
  end;
end;

function ExtractJsonStringArray(const JsonText, KeyName: String; var Items: TArrayOfString): Boolean;
var
  Needle, Elem: String;
  PosIdx, Len, Count: Integer;
begin
  Result := False;
  SetArrayLength(Items, 0);
  Needle := '"' + KeyName + '"';
  PosIdx := Pos(Needle, JsonText);
  if PosIdx = 0 then Exit;
  PosIdx := PosIdx + Length(Needle);
  Len := Length(JsonText);
  while (PosIdx <= Len) and IsJsonWs(JsonText[PosIdx]) do Inc(PosIdx);
  if (PosIdx > Len) or (JsonText[PosIdx] <> ':') then Exit;
  Inc(PosIdx);
  while (PosIdx <= Len) and IsJsonWs(JsonText[PosIdx]) do Inc(PosIdx);
  if (PosIdx > Len) or (JsonText[PosIdx] <> '[') then Exit;
  Inc(PosIdx);
  Count := 0;
  while PosIdx <= Len do
  begin
    while (PosIdx <= Len) and IsJsonWs(JsonText[PosIdx]) do Inc(PosIdx);
    if PosIdx > Len then Exit;
    if JsonText[PosIdx] = ']' then
    begin
      Result := True;
      Exit;
    end;
    if not ParseJsonStringAt(JsonText, PosIdx, Elem) then Exit;
    SetArrayLength(Items, Count + 1);
    Items[Count] := Elem;
    Inc(Count);
    while (PosIdx <= Len) and IsJsonWs(JsonText[PosIdx]) do Inc(PosIdx);
    if (PosIdx <= Len) and (JsonText[PosIdx] = ',') then
      Inc(PosIdx)
    else if (PosIdx <= Len) and (JsonText[PosIdx] = ']') then
    begin
      Result := True;
      Exit;
    end
    else
      Exit;
  end;
end;

function ReadOpenVRPathsText(var JsonText: String): Boolean;
var
  VrPathsFile: String;
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := False;
  JsonText := '';
  VrPathsFile := ExpandConstant('{localappdata}\openvr\openvrpaths.vrpath');
  if not FileExists(VrPathsFile) then Exit;
  if not LoadStringsFromFile(VrPathsFile, Lines) then Exit;
  for I := 0 to GetArrayLength(Lines) - 1 do
    JsonText := JsonText + Lines[I] + #10;
  if (Length(JsonText) > 0) and (Ord(JsonText[1]) = $FEFF) then
    Delete(JsonText, 1, 1);
  Result := True;
end;

function NormalizeWinPath(PathStr: String): String;
begin
  Result := Trim(PathStr);
  StringChangeEx(Result, '/', '\', True);
  Result := RemoveBackslashUnlessRoot(Result);
end;

function DriverRegisteredInVrPaths(DriverDir: String): Boolean;
var
  VrPathsFile, JsonText, NormTarget, NormEntry: String;
  Drivers: TArrayOfString;
  I: Integer;
begin
  Result := False;
  VrPathsFile := ExpandConstant('{localappdata}\openvr\openvrpaths.vrpath');
  if not FileExists(VrPathsFile) then Exit;
  if not ReadOpenVRPathsText(JsonText) then
  begin
    { ファイルが存在するのに読めない場合は安全側（登録残存の可能性あり）として扱う }
    Result := True;
    Exit;
  end;
  if not ExtractJsonStringArray(JsonText, 'external_drivers', Drivers) then
  begin
    Result := Pos('ftbatterylink', Lowercase(JsonText)) > 0;
    Exit;
  end;
  NormTarget := NormalizeWinPath(DriverDir);
  for I := 0 to GetArrayLength(Drivers) - 1 do
  begin
    NormEntry := NormalizeWinPath(Drivers[I]);
    { 別の場所に登録されたポータブル版は対象外 }
    if CompareText(NormEntry, NormTarget) = 0 then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function FindVRPathReg: String;
var
  JsonText, RuntimeDir, Cand, Cand1, Cand2: String;
  Runtimes: TArrayOfString;
  I: Integer;
begin
  if ReadOpenVRPathsText(JsonText) and ExtractJsonStringArray(JsonText, 'runtime', Runtimes) then
  begin
    for I := 0 to GetArrayLength(Runtimes) - 1 do
    begin
      RuntimeDir := NormalizeWinPath(Runtimes[I]);
      { ローカルドライブの絶対パスだけを実行候補にする }
      if (Length(RuntimeDir) >= 3) and (RuntimeDir[2] = ':') and (RuntimeDir[3] = '\') then
      begin
        Cand := AddBackslash(RuntimeDir) + 'bin\win64\vrpathreg.exe';
        if FileExists(Cand) then
        begin
          Result := Cand;
          Exit;
        end;
      end;
    end;
  end;
  Cand1 := ExpandConstant('{pf32}\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe');
  if FileExists(Cand1) then
  begin
    Result := Cand1;
    Exit;
  end;
  Cand2 := ExpandConstant('{pf64}\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe');
  if FileExists(Cand2) then
  begin
    Result := Cand2;
    Exit;
  end;
  Result := '';
end;

function RunVRPathReg(Action, DriverDir: String): Boolean;
var
  Exe: String;
  ResultCode: Integer;
begin
  Result := False;
  Exe := FindVRPathReg;
  if Exe = '' then Exit;
  if (CompareText(Action, 'adddriver') = 0) and not DirExists(DriverDir) then Exit;
  if not Exec(Exe, Action + ' "' + DriverDir + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Exit;
  Result := ResultCode = 0;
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
    NewLine + Space + OptionLine('Startup', StartAtLogin) +
    NewLine + Space + OptionLine('SteamVRDriver', RegisterSteamVRDriver);
end;

procedure NotifyInstallDriverWarning(Msg: String);
begin
  Log('FTBatteryLink: ' + Msg);
  if not WizardSilent then
    SuppressibleMsgBox(Msg, mbInformation, MB_OK, IDOK);
end;

procedure NotifyUninstallDriverWarning(Msg: String);
begin
  Log('FTBatteryLink: ' + Msg);
  if not UninstallSilent then
    SuppressibleMsgBox(Msg, mbInformation, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DriverDir: String;
begin
  if CurStep <> ssPostInstall then Exit;
  DriverDir := ExpandConstant('{app}\driver\ftbatterylink');
  if FileExists(DriverDir + '\driver.vrdrivermanifest') then
  begin
    if RegisterSteamVRDriver then
    begin
      if not RunVRPathReg('adddriver', DriverDir) then
        NotifyInstallDriverWarning(FmtMessage(CustomMessage('SteamVRRegisterFailed'), [DriverDir]));
    end
    else if DriverRegisteredInVrPaths(DriverDir) then
    begin
      if not RunVRPathReg('removedriver', DriverDir) or DriverRegisteredInVrPaths(DriverDir) then
        NotifyInstallDriverWarning(FmtMessage(CustomMessage('SteamVRUnregisterFailed'), [DriverDir]));
    end;
  end;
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
  DataDir, LocalStateFile, DriverDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    DriverDir := ExpandConstant('{app}\driver\ftbatterylink');
    if DriverRegisteredInVrPaths(DriverDir) then
    begin
      if not RunVRPathReg('removedriver', DriverDir) or DriverRegisteredInVrPaths(DriverDir) then
        NotifyUninstallDriverWarning(FmtMessage(CustomMessage('SteamVRUnregisterFailed'), [DriverDir]));
    end;
    LocalStateFile := ExpandConstant('{localappdata}\FTBatteryLink\openvr_battery_state.json');
    if FileExists(LocalStateFile) then
      DeleteFile(LocalStateFile);
    RemoveDir(ExpandConstant('{localappdata}\FTBatteryLink'));
    Exit;
  end;
  if CurUninstallStep <> usPostUninstall then Exit;
  { 別の場所に登録されたポータブル版には触れない }
  if RegisteredForDir(ExpandConstant('{app}')) then
    if not RegDeleteValue(HKCU, '{#RunKey}', 'FTBatteryLink') then
      SuppressibleMsgBox(CustomMessage('StartupRemoveError'), mbError, MB_OK, IDOK);
  if UninstallSilent then Exit;
  DataDir := ExpandConstant('{userappdata}\FTBatteryLink');
  if not (FileExists(DataDir + '\settings.json') or FileExists(DataDir + '\state.json')) then Exit;
  if MsgBox(CustomMessage('RemoveData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
  begin
    RemoveDataFile(DataDir + '\settings.json');
    RemoveDataFile(DataDir + '\state.json');
    RemoveDir(DataDir);
  end;
end;
