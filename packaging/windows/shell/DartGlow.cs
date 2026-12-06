// DartGlow.exe: the DartGlow window on Windows. It only shows DartGlow's own web app (the same one
// as on Linux and on a phone) in a window of its own, with Windows' built-in WebView2. Everything
// else (settings, setup, lights, Caller) stays in the shared Python code, so a change to DartGlow is
// made once for every platform.
//
//   DartGlow.exe                         Start menu: asks DartGlow (Python) to start and open the window
//   DartGlow.exe http://localhost:8089/... the window itself, opened by DartGlow with a sign-in link
//
// Built by scripts/build_windows.py with the C# compiler of .NET Framework 4.8 (part of Windows), so
// it is written in C# 5. Only pages on this computer open inside it; other links open in the
// standard browser.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class Program
{
    public const string AppStart = "http://localhost:8089/";
    const int WM_COPYDATA = 0x004A;

    [STAThread]
    static int Main(string[] args)
    {
        string url = args.Length > 0 ? args[0] : null;
        if (url == null)
            return StartDartGlow();
        if (!url.StartsWith(AppStart, StringComparison.Ordinal))
            return 2;
        bool first;
        using (Mutex mutex = new Mutex(true, @"Local\DartGlowWindow", out first))
        {
            if (!first && HandOver(url))
                return 0;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new AppWindow(url));
            GC.KeepAlive(mutex);
        }
        return 0;
    }

    // Started from the Start menu: DartGlow (Python) starts its parts if needed and opens this
    // window again with a fresh one-time sign-in link.
    static int StartDartGlow()
    {
        string folder = Path.GetDirectoryName(Application.ExecutablePath);
        string python = Path.Combine(folder, @"python\pythonw.exe");
        string launch = Path.Combine(folder, @"app\launch.py");
        if (!File.Exists(python) || !File.Exists(launch))
        {
            MessageBox.Show("DartGlow is not installed correctly. Please run the DartGlow setup again.",
                            "DartGlow", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        ProcessStartInfo start = new ProcessStartInfo(python, "\"" + launch + "\" open");
        start.UseShellExecute = false;
        start.WorkingDirectory = folder;
        Process.Start(start);
        return 0;
    }

    // A DartGlow window is already open: give it the new link and bring it to the front.
    static bool HandOver(string url)
    {
        Process self = Process.GetCurrentProcess();
        foreach (Process other in Process.GetProcessesByName(self.ProcessName))
        {
            if (other.Id == self.Id || other.MainWindowHandle == IntPtr.Zero)
                continue;
            AllowSetForegroundWindow(other.Id);
            COPYDATASTRUCT data = new COPYDATASTRUCT();
            data.cbData = (url.Length + 1) * 2;
            data.lpData = Marshal.StringToHGlobalUni(url);
            try
            {
                SendMessage(other.MainWindowHandle, WM_COPYDATA, IntPtr.Zero, ref data);
            }
            finally
            {
                Marshal.FreeHGlobal(data.lpData);
            }
            return true;
        }
        return false;
    }

    // Opens a web address in the standard browser (links that are not DartGlow's own pages).
    public static void OpenOutside(string url)
    {
        Uri uri;
        if (!Uri.TryCreate(url, UriKind.Absolute, out uri) || (uri.Scheme != "https" && uri.Scheme != "http"))
            return;
        try
        {
            ProcessStartInfo start = new ProcessStartInfo(uri.AbsoluteUri);
            start.UseShellExecute = true;
            Process.Start(start);
        }
        catch (Exception)
        {
        }
    }

    public static bool OnThisComputer(Uri uri)
    {
        return uri.IsLoopback && (uri.Scheme == "http" || uri.Scheme == "https");
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct COPYDATASTRUCT
    {
        public IntPtr dwData;
        public int cbData;
        public IntPtr lpData;
    }

    [DllImport("user32.dll")]
    static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, ref COPYDATASTRUCT lParam);

    [DllImport("user32.dll")]
    static extern bool AllowSetForegroundWindow(int processId);

    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
}

class AppWindow : Form
{
    const int WM_COPYDATA = 0x004A;
    readonly WebView2 view = new WebView2();
    readonly Uri start;

    public AppWindow(string url) : this(url, null)
    {
    }

    // owner: the main DartGlow window, for a page such as Darts-Caller's sign-in page, which then
    // opens as DartGlow's own window on top of it.
    AppWindow(string url, AppWindow owner)
    {
        start = new Uri(url);
        Text = "DartGlow";
        try
        {
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        }
        catch (Exception)
        {
        }
        float scale;
        using (Graphics g = CreateGraphics())
            scale = g.DpiX / 96f;
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        int width = owner == null ? 1100 : 960, height = owner == null ? 820 : 760;
        Size = new Size(Math.Min((int)(width * scale), area.Width), Math.Min((int)(height * scale), area.Height));
        MinimumSize = new Size((int)(380 * scale), (int)(500 * scale));
        StartPosition = FormStartPosition.CenterScreen;
        if (owner != null)
        {
            Owner = owner;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Rectangle over = owner.Bounds;
            Location = new Point(over.X + (over.Width - Width) / 2, over.Y + Math.Max(0, (over.Height - Height) / 2));
        }
        BackColor = Color.FromArgb(16, 20, 27);
        view.Dock = DockStyle.Fill;
        view.DefaultBackgroundColor = BackColor;
        Controls.Add(view);
        Load += delegate { Begin(); };
    }

    async void Begin()
    {
        try
        {
            string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                                       @".local\share\dartglow\webview");
            CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, data, null);
            await view.EnsureCoreWebView2Async(environment);
        }
        catch (Exception)
        {
            // No WebView2 on this computer (it is part of Windows 11 and of updated Windows 10):
            // open DartGlow in the standard browser instead.
            Program.OpenOutside(start.AbsoluteUri);
            Close();
            return;
        }
        CoreWebView2 web = view.CoreWebView2;
        web.Settings.AreDevToolsEnabled = false;
        web.Settings.IsStatusBarEnabled = false;
        web.Settings.IsGeneralAutofillEnabled = false;
        web.NewWindowRequested += OnNewWindow;
        web.NavigationStarting += OnNavigation;
        web.ServerCertificateErrorDetected += OnCertificateError;
        web.WebMessageReceived += OnMessage;
        web.DocumentTitleChanged += delegate
        {
            string title = web.DocumentTitle;
            Text = string.IsNullOrEmpty(title) || title.StartsWith("http") ? "DartGlow" : title;
        };
        web.Navigate(start.AbsoluteUri);
    }

    AppWindow Main
    {
        get { return Owner as AppWindow ?? this; }
    }

    // Links that open a new window: pages on this computer (such as Darts-Caller's sign-in page) in
    // a DartGlow window on top of the main one, reused when it is already open; everything else in
    // the standard browser.
    void OnNewWindow(object sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        e.Handled = true;
        Uri uri;
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out uri))
            return;
        if (!Program.OnThisComputer(uri))
        {
            Program.OpenOutside(uri.AbsoluteUri);
            return;
        }
        foreach (Form form in Main.OwnedForms)
        {
            AppWindow open = form as AppWindow;
            if (open != null && open.start.Port == uri.Port && open.start.Scheme == uri.Scheme)
            {
                if (open.view.CoreWebView2 != null)
                    open.view.CoreWebView2.Navigate(uri.AbsoluteUri);
                if (open.WindowState == FormWindowState.Minimized)
                    open.WindowState = FormWindowState.Normal;
                open.Activate();
                return;
            }
        }
        new AppWindow(uri.AbsoluteUri, Main).Show();
    }

    // The web app says the Caller has signed in to Autodarts: the sign-in window has done its job.
    void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (Owner != null || !e.Source.StartsWith(Program.AppStart, StringComparison.Ordinal))
            return;
        string message;
        try
        {
            message = e.TryGetWebMessageAsString();
        }
        catch (ArgumentException)
        {
            return;
        }
        if (message != "signed-in")
            return;
        foreach (Form form in OwnedForms)
            form.Close();
        Activate();
    }

    // This window stays on the page it was opened for; other addresses open in the standard browser.
    void OnNavigation(object sender, CoreWebView2NavigationStartingEventArgs e)
    {
        Uri uri;
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out uri) || uri.Scheme == "about" || uri.Scheme == "data")
            return;
        if (Program.OnThisComputer(uri) && uri.Port == start.Port && uri.Scheme == start.Scheme)
            return;
        e.Cancel = true;
        Program.OpenOutside(uri.AbsoluteUri);
    }

    // Darts-Caller's sign-in page on this computer uses its own certificate, which no browser
    // knows. Accept it only for that page (in its own window, or as the web caller inside the main
    // window), only on this computer, so there is no warning.
    const int CallerPort = 8079;

    void OnCertificateError(object sender, CoreWebView2ServerCertificateErrorDetectedEventArgs e)
    {
        Uri uri;
        if (Uri.TryCreate(e.RequestUri, UriKind.Absolute, out uri) && uri.IsLoopback && uri.Scheme == "https"
            && ((uri.Port == start.Port && start.Scheme == "https") || uri.Port == CallerPort))
            e.Action = CoreWebView2ServerCertificateErrorAction.AlwaysAllow;
        else
            e.Action = CoreWebView2ServerCertificateErrorAction.Cancel;
    }

    // Another DartGlow.exe handed over a new sign-in link (the tray icon was clicked again).
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == WM_COPYDATA)
        {
            Program.COPYDATASTRUCT data = (Program.COPYDATASTRUCT)Marshal.PtrToStructure(m.LParam, typeof(Program.COPYDATASTRUCT));
            string url = Marshal.PtrToStringUni(data.lpData);
            if (url != null && url.StartsWith(Program.AppStart, StringComparison.Ordinal) && view.CoreWebView2 != null)
                view.CoreWebView2.Navigate(url);
            if (WindowState == FormWindowState.Minimized)
                WindowState = FormWindowState.Normal;
            Activate();
            Program.SetForegroundWindow(Handle);
            m.Result = (IntPtr)1;
            return;
        }
        base.WndProc(ref m);
    }
}
