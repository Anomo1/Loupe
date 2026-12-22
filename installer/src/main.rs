#![windows_subsystem = "windows"]
//! One file that installs Loupe for the current user, without an administrator. The program is packed behind this program's own code.
//! LoupeSetup.exe            asks once, installs, opens Loupe
//! LoupeSetup.exe --quiet    no questions, no window, does not open Loupe
//! The same program without a pack behind it is uninstall.exe.
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::io::{Read, Seek, SeekFrom};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Duration;
use windows::core::{w, Interface, BOOL, HRESULT, HSTRING, PCWSTR};
use windows::Win32::Foundation::*;
use windows::Win32::Storage::Compression::*;
use windows::Win32::System::Com::*;
use windows::Win32::System::Registry::*;
use windows::Win32::UI::Controls::*;
use windows::Win32::UI::Shell::*;
use windows::Win32::UI::WindowsAndMessaging::*;

const MAGIC: &[u8; 8] = b"LOUPEPK1";
const UNINSTALL: &str = r"Microsoft\Windows\CurrentVersion\Uninstall\Loupe";
const DAMAGED: &str = "This setup file is damaged. Please download it again.";

/// English, then es fr de nl pt zh ja ru.
const TEXTS: &[[&str; 9]] = &[
    ["Install", "Instalar", "Installer", "Installieren", "Installeren", "Instalar", "安装", "インストール", "Установить"],
    ["Install Loupe", "Instalar Loupe", "Installer Loupe", "Loupe installieren", "Loupe installeren", "Instalar o Loupe", "安装 Loupe", "Loupe をインストール", "Установить Loupe"],
    ["Finds and saves the images you want. Needs no administrator and 200 MB. On the first start Loupe downloads the part that looks at images, 820 MB, once. You can remove it in Windows' list of apps.",
     "Busca y guarda las imágenes que quieres. No necesita administrador y ocupa 200 MB. La primera vez, Loupe descarga una sola vez la parte que mira las imágenes, 820 MB. Puedes quitarlo en la lista de aplicaciones de Windows.",
     "Trouve et enregistre les images que vous voulez. Sans administrateur, 200 Mo. Au premier démarrage, Loupe télécharge une seule fois la partie qui regarde les images, 820 Mo. Vous pouvez le supprimer dans la liste des applications de Windows.",
     "Findet und speichert die Bilder, die du suchst. Braucht keinen Administrator und 200 MB. Beim ersten Start lädt Loupe einmal den Teil herunter, der die Bilder ansieht, 820 MB. Entfernen geht in der App-Liste von Windows.",
     "Vindt en bewaart de afbeeldingen die je zoekt. Heeft geen beheerder nodig en 200 MB ruimte. Bij de eerste start downloadt Loupe eenmalig het deel dat naar afbeeldingen kijkt, 820 MB. Verwijderen kan in de lijst met apps van Windows.",
     "Encontra e guarda as imagens que você quer. Não precisa de administrador e ocupa 200 MB. Na primeira vez, o Loupe baixa uma única vez a parte que olha as imagens, 820 MB. Você pode removê-lo na lista de aplicativos do Windows.",
     "查找并保存你想要的图片。无需管理员权限，占用 200 MB。首次启动时，Loupe 会下载一次识别图片的部分（820 MB）。可在 Windows 的应用列表中卸载。",
     "欲しい画像を見つけて保存します。管理者権限は不要、200 MB 使います。初回起動時に、画像を見分ける部分（820 MB）を一度だけダウンロードします。Windows のアプリ一覧から削除できます。",
     "Находит и сохраняет нужные вам картинки. Не требует прав администратора, занимает 200 МБ. При первом запуске Loupe один раз скачает часть, которая смотрит на картинки, 820 МБ. Удалить можно в списке приложений Windows."],
    ["Installing", "Instalando", "Installation en cours", "Wird installiert", "Bezig met installeren", "Instalando", "正在安装", "インストール中", "Идёт установка"],
    ["Loupe could not be installed", "No se pudo instalar Loupe", "Loupe n'a pas pu être installé", "Loupe konnte nicht installiert werden", "Loupe kon niet worden geïnstalleerd", "Não foi possível instalar o Loupe", "无法安装 Loupe", "Loupe をインストールできませんでした", "Не удалось установить Loupe"],
    [DAMAGED, "Este instalador está dañado. Descárgalo de nuevo.", "Ce programme d'installation est endommagé. Téléchargez-le à nouveau.", "Diese Setup-Datei ist beschädigt. Bitte lade sie erneut herunter.", "Dit installatiebestand is beschadigd. Download het opnieuw.", "Este instalador está danificado. Baixe-o novamente.", "安装文件已损坏，请重新下载。", "セットアップファイルが壊れています。もう一度ダウンロードしてください。", "Файл установки повреждён. Скачайте его ещё раз."],
    ["Loupe is still open. Close it and try again.", "Loupe sigue abierto. Ciérralo e inténtalo de nuevo.", "Loupe est encore ouvert. Fermez-le et réessayez.", "Loupe ist noch offen. Schließe es und versuche es erneut.", "Loupe is nog open. Sluit het en probeer het opnieuw.", "O Loupe ainda está aberto. Feche-o e tente de novo.", "Loupe 仍在运行。请关闭后重试。", "Loupe がまだ開いています。閉じてからもう一度お試しください。", "Loupe ещё открыт. Закройте его и попробуйте снова."],
    ["Remove", "Quitar", "Supprimer", "Entfernen", "Verwijderen", "Remover", "卸载", "削除", "Удалить"],
    ["Remove Loupe from this PC?", "¿Quitar Loupe de este PC?", "Supprimer Loupe de ce PC ?", "Loupe von diesem PC entfernen?", "Loupe van deze pc verwijderen?", "Remover o Loupe deste PC?", "要从这台电脑卸载 Loupe 吗？", "この PC から Loupe を削除しますか？", "Удалить Loupe с этого компьютера?"],
    ["The images you saved stay where they are.", "Las imágenes que guardaste se quedan donde están.", "Les images enregistrées restent où elles sont.", "Deine gespeicherten Bilder bleiben, wo sie sind.", "De afbeeldingen die je hebt bewaard blijven staan.", "As imagens que você salvou ficam onde estão.", "你保存的图片会保留在原处。", "保存した画像はそのまま残ります。", "Сохранённые картинки останутся на месте."],
    ["Also delete my list of searches and my settings", "Borrar también mis búsquedas y ajustes", "Supprimer aussi mes recherches et mes réglages", "Auch meine Suchen und Einstellungen löschen", "Ook mijn zoekopdrachten en instellingen verwijderen", "Apagar também minhas buscas e configurações", "同时删除我的搜索记录和设置", "検索の一覧と設定も削除する", "Удалить также мои поиски и настройки"],
];
fn tr(s: &str) -> String {
    use windows::Win32::Globalization::GetUserDefaultUILanguage;
    let k = match unsafe { GetUserDefaultUILanguage() } & 0x3ff { 0x0a => 1, 0x0c => 2, 0x07 => 3, 0x13 => 4, 0x16 => 5, 0x04 => 6, 0x11 => 7, 0x19 => 8, _ => 0 };
    TEXTS.iter().find(|r| r[0] == s).map_or(s, |r| r[k]).to_string()
}

fn sum(d: &[u8]) -> u64 { d.chunks(8).fold(0xcbf29ce484222325, |h, c| { let mut b = [0; 8]; b[..c.len()].copy_from_slice(c); (h ^ u64::from_le_bytes(b)).wrapping_mul(0x100000001b3).rotate_left(5) }) }
fn text(e: std::io::Error) -> String { e.to_string() }

/// Everything behind this program: None when there is nothing (then this is uninstall.exe).
fn pack() -> Result<Option<Vec<u8>>, String> {
    let bad = || tr(DAMAGED);
    let mut f = std::fs::File::open(std::env::current_exe().map_err(text)?).map_err(text)?;
    let len = f.metadata().map_err(text)?.len();
    let mut t = [0u8; 32];
    f.seek(SeekFrom::Start(len.saturating_sub(32))).and_then(|_| f.read_exact(&mut t)).map_err(text)?;
    if &t[24..] != MAGIC { return if std::env::current_exe().is_ok_and(|e| e.file_name().is_some_and(|n| n.eq_ignore_ascii_case("uninstall.exe"))) { Ok(None) } else { Err(bad()) }; }
    let num = |i: usize| u64::from_le_bytes(t[i..i + 8].try_into().unwrap());
    let (packed, size, check) = (num(0), num(8), num(16));
    if packed > len - 32 || size > 2 << 30 { return Err(bad()); }
    let mut b = vec![0u8; packed as usize];
    f.seek(SeekFrom::Start(len - 32 - packed)).and_then(|_| f.read_exact(&mut b)).map_err(text)?;
    let mut v = vec![0u8; size as usize];
    unsafe {
        let mut h = DECOMPRESSOR_HANDLE::default();
        CreateDecompressor(COMPRESS_ALGORITHM_LZMS, None, &mut h).map_err(|e| e.message())?;
        let mut n = 0;
        let r = Decompress(h, Some(b.as_ptr() as _), b.len(), Some(v.as_mut_ptr() as _), v.len(), Some(&mut n));
        let _ = CloseDecompressor(h);
        if r.is_err() || n != v.len() || sum(&v) != check { return Err(bad()); }
    }
    Ok(Some(v))
}
/// The pack is a row of: length of the name, name, size, contents.
fn unpack(d: &[u8], to: &Path) -> Result<u64, String> {
    let mut at = 0usize;
    let mut take = |n: usize| -> Result<&[u8], String> { let r = d.get(at..at.checked_add(n).ok_or_else(|| tr(DAMAGED))?).ok_or_else(|| tr(DAMAGED))?; at += n; Ok(r) };
    let mut total = 0;
    while let Ok(l) = take(8) {
        let l = u64::from_le_bytes(l.try_into().unwrap()) as usize;
        let name = std::str::from_utf8(take(l)?).map_err(|_| tr(DAMAGED))?.to_string();
        if name.split('/').any(|p| p.is_empty() || p == ".." || p == "." || p.contains(['\\', ':'])) { return Err(tr(DAMAGED)); }
        let n = u64::from_le_bytes(take(8)?.try_into().unwrap());
        let p = to.join(name.replace('/', "\\"));
        std::fs::create_dir_all(p.parent().unwrap()).and_then(|_| std::fs::write(&p, take(n as usize).unwrap_or_default())).map_err(text)?;
        if std::fs::metadata(&p).map_err(text)?.len() != n { return Err(tr(DAMAGED)); }
        total += n;
    }
    Ok(total)
}

/// Tests install somewhere else.
fn home() -> PathBuf { match std::env::var_os("LOUPE_DIR") { Some(d) => d.into(), None => local().join(r"Programs\Loupe") } }
fn known(id: &windows::core::GUID) -> Option<PathBuf> { unsafe { SHGetKnownFolderPath(id, KF_FLAG_DEFAULT, None).ok().and_then(|p| { let s = p.to_string().ok(); CoTaskMemFree(Some(p.0 as _)); s }).map(PathBuf::from).filter(|p| p.is_absolute()) } }
/// Asked from Windows, never from the environment: an empty answer must not turn into a folder beside us.
fn local() -> PathBuf { known(&FOLDERID_LocalAppData).unwrap_or_else(|| std::process::exit(3)) }
fn testing() -> bool { std::env::var_os("LOUPE_DIR").is_some() }
fn key() -> String { format!("{}\\{UNINSTALL}", std::env::var("LOUPE_REG").unwrap_or_else(|_| "Software".into())) }
fn shortcuts() -> Vec<PathBuf> {
    if testing() { return vec![home().join("Loupe.lnk")]; }
    let menu = known(&FOLDERID_Programs).map(|d| d.join("Loupe.lnk"));
    menu.into_iter().chain(known(&FOLDERID_Desktop).map(|d| d.join("Loupe.lnk"))).collect()
}
fn link(exe: &Path, to: &Path) -> windows::core::Result<()> {
    unsafe {
        let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        let l: IShellLinkW = CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER)?;
        l.SetPath(&HSTRING::from(exe))?;
        l.SetWorkingDirectory(&HSTRING::from(exe.parent().unwrap()))?;
        l.cast::<IPersistFile>()?.Save(&HSTRING::from(to), true)
    }
}
fn note(name: &str, v: &str) { let b: Vec<u16> = v.encode_utf16().chain([0]).collect(); unsafe { let _ = RegSetKeyValueW(HKEY_CURRENT_USER, &HSTRING::from(key()), &HSTRING::from(name), REG_SZ.0, Some(b.as_ptr() as _), (b.len() * 2) as u32); } }
fn number(name: &str, v: u32) { unsafe { let _ = RegSetKeyValueW(HKEY_CURRENT_USER, &HSTRING::from(key()), &HSTRING::from(name), REG_DWORD.0, Some(&v as *const u32 as _), 4); } }

/// Moves a folder, and waits a little for a program in it that is just closing.
fn shift(from: &Path, to: &Path) -> bool {
    for _ in 0..60 {
        if std::fs::rename(from, to).is_ok() { return true; }
        std::thread::sleep(Duration::from_millis(100));
    }
    false
}
fn install(d: &[u8]) -> Result<PathBuf, String> {
    let dir = home();
    let (app, new, old) = (dir.join("app"), dir.join("new"), dir.join("old"));
    let _ = std::fs::remove_dir_all(&new);
    let _ = std::fs::remove_dir_all(&old);
    std::fs::create_dir_all(&new).map_err(text)?;
    // Everything is unpacked and checked before the old version is touched.
    let size = match unpack(d, &new) { Ok(n) => n, Err(e) => { let _ = std::fs::remove_dir_all(&new); return Err(e); } };
    if app.exists() && !shift(&app, &old) { let _ = std::fs::remove_dir_all(&new); return Err(tr("Loupe is still open. Close it and try again.")); }
    if !shift(&new, &app) { let _ = std::fs::rename(&old, &app); return Err(tr("Loupe is still open. Close it and try again.")); }
    let _ = std::fs::remove_dir_all(&old);
    let exe = app.join("Loupe.exe");
    let un = dir.join("uninstall.exe");
    // This program without its pack.
    let me = std::fs::read(std::env::current_exe().map_err(text)?).map_err(text)?;
    let packed = u64::from_le_bytes(me[me.len() - 32..me.len() - 24].try_into().unwrap()) as usize;
    std::fs::write(&un, &me[..me.len() - 32 - packed]).map_err(text)?;
    for l in shortcuts() { let _ = link(&exe, &l); }
    let s = |p: &Path| p.display().to_string();
    for (k, v) in [("DisplayName", "Loupe".to_string()), ("DisplayVersion", env!("CARGO_PKG_VERSION").into()), ("Publisher", "Anomo".into()), ("DisplayIcon", format!("{},0", s(&exe))), ("InstallLocation", s(&dir)),
        ("UninstallString", format!("\"{}\"", s(&un))), ("QuietUninstallString", format!("\"{}\" --quiet", s(&un))), ("URLInfoAbout", "https://github.com/Anomo1/Loupe".into())] { note(k, &v); }
    number("EstimatedSize", (size >> 10) as u32);
    number("NoModify", 1);
    number("NoRepair", 1);
    Ok(exe)
}

fn uninstall(quiet: bool) -> Result<(), String> {
    let mut all = BOOL(0);
    if !quiet {
        let mut hit = 0;
        ask(["Remove", "Remove Loupe from this PC?", "The images you saved stay where they are."], Some("Also delete my list of searches and my settings"), None, &mut hit, &mut all)?;
        if hit != GO { return Ok(()); }
    }
    let dir = home();
    let (app, old) = (dir.join("app"), dir.join("old"));
    let _ = std::fs::remove_dir_all(&old);
    if app.exists() && !shift(&app, &old) { return Err(tr("Loupe is still open. Close it and try again.")); }
    for l in shortcuts() { let _ = std::fs::remove_file(l); }
    unsafe { let _ = RegDeleteTreeW(HKEY_CURRENT_USER, &HSTRING::from(key())); }
    let _ = std::fs::remove_dir_all(&old);
    if !testing() {
        let data = local().join("Loupe");
        if all.as_bool() { let _ = std::fs::remove_dir_all(&data); } else { for d in ["model", "webview", "staging"] { let _ = std::fs::remove_dir_all(data.join(d)); } }
    }
    // A running program cannot delete itself, so a hidden helper does it a moment later: this one file, and the folder when it is empty.
    let _ = std::process::Command::new("cmd").raw_arg(format!("/c ping -n 3 127.0.0.1 >nul & del /q \"{}\" & rmdir \"{}\"", dir.join("uninstall.exe").display(), dir.display())).creation_flags(0x0800_0000).current_dir(std::env::temp_dir()).spawn();
    Ok(())
}

static DONE: Mutex<Option<Result<PathBuf, String>>> = Mutex::new(None);
static BUSY: AtomicBool = AtomicBool::new(false);
static PACK: Mutex<Vec<u8>> = Mutex::new(Vec::new());
const GO: i32 = 100;
extern "system" fn dialog(h: HWND, m: TASKDIALOG_NOTIFICATIONS, wp: WPARAM, _: LPARAM, _: isize) -> HRESULT {
    unsafe {
        let send = |m: TASKDIALOG_MESSAGES, w: usize, l: isize| { SendMessageW(h, m.0 as u32, Some(WPARAM(w)), Some(LPARAM(l))); };
        match m {
            // Escape and Alt+F4 also count as a button: never leave in the middle.
            TDN_BUTTON_CLICKED if BUSY.load(Relaxed) => return if DONE.lock().unwrap().is_some() { S_OK } else { S_FALSE },
            TDN_BUTTON_CLICKED if wp.0 == GO as usize => {
                BUSY.store(true, Relaxed);
                send(TDM_ENABLE_BUTTON, GO as usize, 0);
                send(TDM_ENABLE_BUTTON, IDCANCEL.0 as usize, 0);
                send(TDM_SET_PROGRESS_BAR_MARQUEE, 1, 30);
                send(TDM_SET_ELEMENT_TEXT, TDE_CONTENT.0 as usize, HSTRING::from(tr("Installing")).as_ptr() as isize);
                std::thread::spawn(|| { let r = install(&PACK.lock().unwrap()); *DONE.lock().unwrap() = Some(r); });
                return S_FALSE;
            }
            TDN_TIMER => { let d = DONE.lock().unwrap().is_some(); if d { send(TDM_ENABLE_BUTTON, GO as usize, 1); send(TDM_CLICK_BUTTON, GO as usize, 0); } }
            _ => {}
        }
        S_OK
    }
}
fn ask(texts: [&str; 3], tick: Option<&str>, call: PFTASKDIALOGCALLBACK, hit: &mut i32, ticked: &mut BOOL) -> Result<(), String> {
    let t = texts.map(|s| HSTRING::from(tr(s)));
    let v = tick.map(|s| HSTRING::from(tr(s))).unwrap_or_default();
    let b = [TASKDIALOG_BUTTON { nButtonID: GO, pszButtonText: PCWSTR(t[0].as_ptr()) }];
    let more = if call.is_some() { TDF_SHOW_MARQUEE_PROGRESS_BAR | TDF_CALLBACK_TIMER } else { TASKDIALOG_FLAGS(0) };
    let mut c = TASKDIALOGCONFIG { cbSize: size_of::<TASKDIALOGCONFIG>() as u32, dwFlags: more | TDF_ALLOW_DIALOG_CANCELLATION | TDF_POSITION_RELATIVE_TO_WINDOW, dwCommonButtons: TDCBF_CANCEL_BUTTON, pszWindowTitle: w!("Loupe"), pszMainInstruction: PCWSTR(t[1].as_ptr()), pszContent: PCWSTR(t[2].as_ptr()), cButtons: 1, pButtons: b.as_ptr(), nDefaultButton: if call.is_some() { GO } else { IDCANCEL.0 }, pfCallback: call, ..Default::default() };
    if tick.is_some() { c.pszVerificationText = PCWSTR(v.as_ptr()); }
    unsafe {
        if let Ok(i) = windows::Win32::System::LibraryLoader::GetModuleHandleW(None) { c.hInstance = i.into(); c.Anonymous1.pszMainIcon = PCWSTR(1 as _); }
        TaskDialogIndirect(&c, Some(hit), None, Some(ticked)).map_err(|e| e.message())
    }
}
fn say(t: &str) { let (h, t) = (HSTRING::from(tr("Loupe could not be installed")), HSTRING::from(t)); unsafe { let _ = TaskDialog(None, None, w!("Loupe"), &h, &t, TDCBF_CLOSE_BUTTON, TD_WARNING_ICON, None); } }

fn main() {
    // People start this from their Downloads folder, where anything can lie beside it.
    unsafe { use windows::Win32::System::LibraryLoader::*; let _ = SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32); }
    let quiet = std::env::args().any(|a| a == "--quiet");
    let r = (|| -> Result<(), String> {
        let Some(d) = pack()? else { return uninstall(quiet) };
        if quiet { return install(&d).map(|_| ()); }
        *PACK.lock().unwrap() = d;
        ask(["Install", "Install Loupe", "Finds and saves the images you want. Needs no administrator and 200 MB. On the first start Loupe downloads the part that looks at images, 820 MB, once. You can remove it in Windows' list of apps."], None, Some(dialog), &mut 0, &mut BOOL(0))?;
        match DONE.lock().unwrap().take() { Some(Ok(exe)) => { let _ = std::process::Command::new(&exe).current_dir(exe.parent().unwrap()).spawn(); Ok(()) } Some(Err(e)) => Err(e), None => Ok(()) }
    })();
    if let Err(e) = r { if quiet { eprintln!("{e}"); } else { say(&e); } std::process::exit(1); }
}
