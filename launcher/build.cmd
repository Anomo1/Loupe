@echo off
rem Makes Loupe.exe in the Loupe folder. Run again after moving the folder.
setlocal
pushd "%~dp0.."
> "%TEMP%\loupe-home.cs" echo static class Home { public const string Folder = @"%CD%"; }
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /win32icon:loupe\ui\loupe.ico /out:Loupe.exe launcher\Loupe.cs "%TEMP%\loupe-home.cs"
set RESULT=%ERRORLEVEL%
del "%TEMP%\loupe-home.cs"
popd
exit /b %RESULT%
