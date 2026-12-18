// Small starter: opens Loupe from its folder without a console window.
// Build: launcher\build.cmd (uses the C# compiler that comes with Windows).
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

[assembly: AssemblyTitle("Loupe")]
[assembly: AssemblyProduct("Loupe")]
[assembly: AssemblyVersion("0.3.0.0")]

static class Program
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int MessageBoxW(IntPtr w, string text, string title, uint kind);

    static int Main(string[] args)
    {
        // Next to this file first, so the folder can move. Otherwise where it was built, so the exe can be copied anywhere.
        string here = AppDomain.CurrentDomain.BaseDirectory;
        string home = File.Exists(Path.Combine(here, "loupe", "app.py")) ? here : Home.Folder;
        string python = Path.Combine(home, "venv", "Scripts", "pythonw.exe");
        bool check = args.Length == 1 && args[0] == "--check";
        if (!File.Exists(python) || !File.Exists(Path.Combine(home, "loupe", "app.py")))
        {
            if (!check) MessageBoxW(IntPtr.Zero, "The Loupe folder was not found here:\n" + home +
                "\n\nPut Loupe.exe back in that folder, or run launcher\\build.cmd after moving it.", "Loupe", 0x10);
            return 2;
        }
        if (check) return 0;
        try
        {
            ProcessStartInfo p = new ProcessStartInfo(python, "-m loupe.app");
            p.WorkingDirectory = home;
            p.UseShellExecute = false;
            Process.Start(p);
            return 0;
        }
        catch (Exception e)
        {
            MessageBoxW(IntPtr.Zero, "Loupe could not start.\n\n" + e.Message, "Loupe", 0x10);
            return 1;
        }
    }
}
