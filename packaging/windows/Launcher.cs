// VCFScope.exe: the program people click. It carries the VCFScope icon and starts VCFScope with the private
// Python runtime next to it, without a console window (python\pythonw.exe -m vcfscope app). VCFScope opens in
// the browser and stops when its tab is closed. Arguments given to VCFScope.exe are passed on to "vcfscope app"
// (for example --no-browser). Built by build.ps1 with the C# compiler of the .NET Framework.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("VCFScope")]
[assembly: AssemblyProduct("VCFScope")]
[assembly: AssemblyDescription("Clinical review of human VCF files")]
[assembly: AssemblyCompany("Rafay Khan")]
[assembly: AssemblyCopyright("Copyright 2026. Rafay Khan. All rights reserved.")]
[assembly: AssemblyVersion(VersionInfo.Version)]
[assembly: AssemblyFileVersion(VersionInfo.Version)]

static class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = Path.Combine(Path.Combine(folder, "python"), "pythonw.exe");
        if (!File.Exists(pythonw))
        {
            MessageBox.Show("VCFScope is incomplete: " + pythonw + " is missing.\n\nPlease install VCFScope again.",
                            "VCFScope", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        string arguments = "-m vcfscope app";
        foreach (string a in args)
        {
            arguments += " \"" + a.Replace("\"", "\\\"") + "\"";
        }
        ProcessStartInfo start = new ProcessStartInfo(pythonw, arguments);
        start.WorkingDirectory = folder;
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        try
        {
            Process.Start(start);
        }
        catch (Exception e)
        {
            MessageBox.Show("VCFScope could not start: " + e.Message, "VCFScope", MessageBoxButtons.OK,
                            MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }
}
