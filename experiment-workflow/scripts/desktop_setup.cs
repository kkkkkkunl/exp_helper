using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Text;

class ExperimentDesk {
    static string Here = AppDomain.CurrentDomain.BaseDirectory;
    static string Link = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"实验工作台.lnk");
    static string Hash(Stream stream) {
        using (var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    static void Shortcut(string dest, bool remove) {
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(Link);
        if (File.Exists(Link)) {
            if (link.TargetPath==dest && remove) File.Delete(Link);
            return;
        }
        if (!remove) {
            link.TargetPath=dest;
            link.WorkingDirectory=Path.GetDirectoryName(dest);
            link.Save();
        }
    }
    static string SafeFile(string root,string relative) {
        string start=Path.GetFullPath(root).TrimEnd('\\')+"\\";
        string file=Path.GetFullPath(Path.Combine(root,relative));
        if (!file.StartsWith(start,StringComparison.OrdinalIgnoreCase)) throw new Exception("非法程序路径");
        for (var dir=new FileInfo(file).Directory; dir!=null; dir=dir.Parent) {
            if(dir.Exists && (dir.Attributes & FileAttributes.ReparsePoint)!=0) throw new Exception("不允许目录重定向");
        }
        return file;
    }
    [STAThread] static int Main(string[] args) {
        bool silent=args.Length==2 && args[0]=="--install-to";
        try {
#if INSTALLER
            string dest;
            if (silent) dest=Path.GetFullPath(args[1]);
            else {
                var browse=new FolderBrowserDialog();
                browse.Description="选择安装位置，将新建 ExperimentDesk 子目录";
                browse.SelectedPath=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                if (browse.ShowDialog()!=DialogResult.OK) return 0;
                dest=Path.Combine(browse.SelectedPath,"ExperimentDesk-App");
            }
            if (Directory.Exists(dest)) throw new Exception("安装目录已存在，请选择其他位置。");
            using(var resource=Assembly.GetExecutingAssembly().GetManifestResourceStream("bundle"))
            using(var zip=new ZipArchive(resource,ZipArchiveMode.Read)) {
                foreach(var entry in zip.Entries) {
                    string file=SafeFile(dest,entry.FullName);
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    entry.ExtractToFile(file);
                    using(var a=entry.Open()) using(var b=File.OpenRead(file))
                        if(Hash(a)!=Hash(b)) throw new Exception("安装校验失败");
                }
            }
            if(silent) Link=Path.Combine(dest,"实验工作台.lnk");
            Shortcut(Path.Combine(dest,"ExperimentDesk.exe"),false);
            if(!silent) {
                MessageBox.Show("安装完成。卸载时运行安装目录中的 Uninstall.exe。");
            }
#elif UNINSTALL
            silent=args.Length==1 && args[0]=="--remove-local" && File.Exists(Path.Combine(Here,"实验工作台.lnk"));
            if(silent) Link=Path.Combine(Here,"实验工作台.lnk");
            if(!silent && MessageBox.Show("移除程序文件？项目、个人设置、备份与修改过的文件将保留。","实验工作台",MessageBoxButtons.YesNo)!=DialogResult.Yes) return 0;
            string catalog=Path.Combine(Here,"program.sha256");
            foreach(string line in File.ReadAllLines(catalog)) {
                if(line.Length<67) continue;
                string rel=line.Substring(66);
                if(!(rel.StartsWith("runtime/") || rel.StartsWith("app/") || rel=="ExperimentDesk.exe")) continue;
                string file=SafeFile(Here,rel);
                if(!File.Exists(file)) continue;
                string hash;
                using(var stream=File.OpenRead(file)) hash=Hash(stream);
                if(line.Substring(0,64)==hash) File.Delete(file);
            }
            Shortcut(Path.Combine(Here,"ExperimentDesk.exe"),true);
            if(!silent) MessageBox.Show("程序已移除，保留卸载器、校验表及用户文件。");
#else
            string runtime=Path.Combine(Here,"runtime");
            string app=Path.Combine(Here,"app");
            var info=new ProcessStartInfo(Path.Combine(runtime,"pythonw.exe"),"-E -s -B scripts\\desktop.py");
            info.WorkingDirectory=app;
            info.UseShellExecute=false;
            info.EnvironmentVariables["TCL_LIBRARY"]=Path.Combine(runtime,@"tcl\tcl8.6");
            info.EnvironmentVariables["TK_LIBRARY"]=Path.Combine(runtime,@"tcl\tk8.6");
            Process.Start(info);
#endif
            return 0;
        } catch(Exception e) {
            if (!silent) MessageBox.Show(e.Message,"实验工作台");
            return 1;
        }
    }
}
