use std::path::PathBuf;
use std::process::Command;

fn main() {
    // Icon, version, and the note that this program needs no administrator.
    println!("cargo:rerun-if-changed=setup.manifest");
    println!("cargo:rerun-if-changed=../loupe/ui/loupe.ico");
    let mut v: Vec<PathBuf> = std::fs::read_dir(r"C:\Program Files (x86)\Windows Kits\10\bin").expect("Windows SDK missing").flatten().map(|e| e.path().join(r"x64\rc.exe")).filter(|p| p.exists()).collect();
    v.sort();
    let (rc, out) = (v.pop().expect("rc.exe not found in the Windows SDK"), std::env::var("OUT_DIR").unwrap());
    let here = std::env::var("CARGO_MANIFEST_DIR").unwrap().replace('\\', "/");
    let ver = std::env::var("CARGO_PKG_VERSION").unwrap();
    let n = format!("{},0", ver.replace('.', ","));
    std::fs::write(format!("{out}/app.rc"), format!("1 ICON \"{here}/../loupe/ui/loupe.ico\"\n1 24 \"{here}/setup.manifest\"\n1 VERSIONINFO\nFILEVERSION {n}\nPRODUCTVERSION {n}\nFILEOS 0x40004\nFILETYPE 1\nBEGIN\nBLOCK \"StringFileInfo\"\nBEGIN\nBLOCK \"040904b0\"\nBEGIN\nVALUE \"FileDescription\", \"Loupe Setup\"\nVALUE \"ProductName\", \"Loupe\"\nVALUE \"FileVersion\", \"{ver}\"\nVALUE \"ProductVersion\", \"{ver}\"\nEND\nEND\nBLOCK \"VarFileInfo\"\nBEGIN\nVALUE \"Translation\", 0x409, 1200\nEND\nEND\n")).unwrap();
    let r = Command::new(rc).args(["/nologo", "/fo", &format!("{out}/app.res"), &format!("{out}/app.rc")]).output().unwrap();
    assert!(r.status.success(), "{}", String::from_utf8_lossy(&r.stdout));
    println!("cargo:rustc-link-arg-bins={out}/app.res");
    println!("cargo:rustc-link-arg-bins=/MANIFEST:NO");
    println!("cargo:rustc-link-arg-bins=/DEPENDENTLOADFLAG:0x800");
}
