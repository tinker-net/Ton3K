using System.Diagnostics;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        bool smoke = args.Length == 2 && args[0] == "--smoke-test";
        var data = smoke ? Path.GetFullPath(args[1]) : Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ton3k-standalone");
        FileStream instance;
        try
        {
            Directory.CreateDirectory(data);
            instance = new FileStream(Path.Combine(data, "windows-host.lock"), FileMode.OpenOrCreate,
                FileAccess.ReadWrite, FileShare.None);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            if (!smoke)
                MessageBox.Show("Ton3K is already open or its data folder is unavailable.", "Ton3K");
            return 1;
        }
        using (instance)
        using (var window = new Ton3kWindow(data, smoke))
        {
            Application.Run(window);
            return window.ExitCode;
        }
    }
}

internal sealed class Ton3kWindow : Form
{
    private readonly string data;
    private readonly bool smoke;
    private readonly CancellationTokenSource closing = new();
    private readonly HttpClient api = new(new HttpClientHandler { UseProxy = false })
    {
        Timeout = TimeSpan.FromSeconds(15)
    };
    private readonly WebView2 view = new() { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(21, 21, 23) };
    private readonly Label status = new()
    {
        Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter,
        Text = "Starting Ton3K…", ForeColor = Color.White
    };
    private readonly MenuStrip menu = new();
    private Process? backend;
    private Uri? origin;
    private string username = "", password = "";
    private bool initialized;
    public int ExitCode { get; private set; } = 1;

    public Ton3kWindow(string data, bool smoke)
    {
        this.data = data;
        this.smoke = smoke;
        Text = "Ton3K Standalone";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ClientSize = new Size(1280, 820);
        MinimumSize = new Size(640, 480);
        BackColor = view.DefaultBackgroundColor;
        Controls.Add(view);
        Controls.Add(status);
        Controls.Add(menu);
        MainMenuStrip = menu;
        var library = new ToolStripMenuItem("Library");
        library.DropDownItems.Add("Choose folder…", null, (_, _) => _ = RunAction(ChooseLibrary));
        library.DropDownItems.Add("Open folder", null, (_, _) => _ = RunAction(RevealLibrary));
        var audio = new ToolStripMenuItem("Audio");
        audio.DropDownItems.Add("Audio devices…", null, (_, _) => _ = RunAction(ChooseDevices));
        var help = new ToolStripMenuItem("Help");
        help.DropDownItems.Add("Ton3K releases", null, (_, _) => OpenExternal(new Uri("https://github.com/tinker-net/Ton3K/releases")));
        menu.Items.AddRange([library, audio, help]);
        menu.Enabled = false;
        Shown += async (_, _) => await Start();
    }

    private async Task Start()
    {
        try
        {
            var start = new ProcessStartInfo(Path.Combine(AppContext.BaseDirectory, "Engine", "Ton3K.Engine.exe"))
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
            };
            start.ArgumentList.Add("--data");
            start.ArgumentList.Add(data);
            backend = Process.Start(start) ?? throw new InvalidOperationException("Could not start the audio service.");
            backend.ErrorDataReceived += (_, e) => { if (e.Data is not null) Log(e.Data); };
            backend.BeginErrorReadLine();

            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(closing.Token);
            timeout.CancelAfter(TimeSpan.FromSeconds(25));
            string line = await backend.StandardOutput.ReadLineAsync(timeout.Token)
                ?? throw new InvalidOperationException("The audio service stopped before opening the interface.");
            // Continue draining output after the single startup response.
            _ = backend.StandardOutput.BaseStream.CopyToAsync(Stream.Null, closing.Token);
            using var info = JsonDocument.Parse(line);
            origin = new Uri($"http://127.0.0.1:{info.RootElement.GetProperty("port").GetInt32()}/");
            username = info.RootElement.GetProperty("username").GetString()!;
            password = info.RootElement.GetProperty("password").GetString()!;
            api.BaseAddress = origin;
            var auth = new AuthenticationHeaderValue("Basic",
                Convert.ToBase64String(Encoding.UTF8.GetBytes($"{username}:{password}")));
            api.DefaultRequestHeaders.Authorization = auth;
            api.DefaultRequestHeaders.Add("X-RPiT3K", "1");

            Log("Audio service ready. WebView2 runtime: " + CoreWebView2Environment.GetAvailableBrowserVersionString());
            var options = new CoreWebView2EnvironmentOptions("--disable-gpu");
            var environment = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data, "webview2"), options);
            await view.EnsureCoreWebView2Async(environment);
            var core = view.CoreWebView2;
            Log("WebView2 initialized.");
            core.Settings.AreDevToolsEnabled = false;
            // Supply credentials before the request so WebView2 doesn't rely on its sign-in UI.
            core.AddWebResourceRequestedFilter(origin.AbsoluteUri + "*", CoreWebView2WebResourceContext.All,
                CoreWebView2WebResourceRequestSourceKinds.All);
            core.WebResourceRequested += (_, e) =>
            {
                if (IsLocal(e.Request.Uri))
                    e.Request.Headers.SetHeader("Authorization", auth.ToString());
            };
            core.BasicAuthenticationRequested += (_, e) =>
            {
                if (!IsLocal(e.Uri)) { e.Cancel = true; return; }
                e.Response.UserName = username;
                e.Response.Password = password;
            };
            core.NavigationStarting += OnNavigation;
            core.NewWindowRequested += (_, e) =>
            {
                e.Handled = true;
                if (e.IsUserInitiated && Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri))
                    OpenExternal(uri);
            };
            core.DownloadStarting += (_, e) =>
            {
                var deferral = e.GetDeferral();
                BeginInvoke(new Action(() => SaveDownload(e, deferral)));
            };
            core.ProcessFailed += (_, e) => Fail($"The interface process stopped ({e.ProcessFailedKind}).");
            core.NavigationCompleted += async (_, e) =>
            {
                if (initialized) return;
                Log($"Navigation completed: {e.IsSuccess} ({e.WebErrorStatus}).");
                if (!e.IsSuccess)
                {
                    Fail($"The interface could not load ({e.WebErrorStatus}).");
                    return;
                }
                await RunAction(CheckReady);
            };
            core.Navigate(origin.AbsoluteUri);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            Fail("Microsoft Edge WebView2 Runtime is missing. Run the Ton3K installer again to install it.");
        }
        catch (Exception error) when (!closing.IsCancellationRequested)
        {
            Fail(error.ToString());
        }
        catch (OperationCanceledException) when (closing.IsCancellationRequested) { }
    }

    private async Task CheckReady()
    {
        var deadline = DateTime.UtcNow.AddSeconds(20);
        while (DateTime.UtcNow < deadline)
        {
            closing.Token.ThrowIfCancellationRequested();
            if (await view.ExecuteScriptAsync(
                "Boolean(document.querySelector('#currentTitle')?.textContent.startsWith('Preset ') && " +
                "document.querySelector('#scoreLibraryPicker') && document.querySelector('#practiceTrackPicker'))") == "true")
            {
                initialized = true;
                Log("Ton3K interface initialized.");
                status.Visible = false;
                menu.Enabled = true;
                ExitCode = 0;
                if (smoke)
                {
                    using var catalog = await Get("api/status");
                    if (!catalog.RootElement.GetProperty("catalog").EnumerateArray().Any(file => file.GetString() == "Demo.nam"))
                        throw new InvalidOperationException("The shared library did not initialize.");
                    using var devices = await Get("desktop/api/devices");
                    await Update("desktop/api/devices", new { device = "default" });
                    await Update("desktop/api/library", new { folder = Path.Combine(data, "Library") });
                    Close();
                }
                return;
            }
            await Task.Delay(250, closing.Token);
        }
        Fail("Ton3K loaded the page but could not initialize the interface.");
    }

    private bool IsLocal(string url) =>
        Uri.TryCreate(url, UriKind.Absolute, out var uri) && origin is not null &&
        uri.Scheme == origin.Scheme && uri.Host == origin.Host && uri.Port == origin.Port;

    private void OnNavigation(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri)) { e.Cancel = true; return; }
        if (!IsLocal(e.Uri))
        {
            e.Cancel = true;
            if (e.IsUserInitiated) OpenExternal(uri);
            return;
        }
        if (uri.AbsolutePath is "/desktop/choose-library" or "/desktop/reveal-library")
        {
            e.Cancel = true;
            if (initialized)
            {
                Func<Task> action = uri.AbsolutePath == "/desktop/choose-library" ? ChooseLibrary : RevealLibrary;
                BeginInvoke(new Action(() => _ = RunAction(action)));
            }
        }
    }

    private void SaveDownload(CoreWebView2DownloadStartingEventArgs download, CoreWebView2Deferral deferral)
    {
        try
        {
            download.Handled = true;
            var source = download.DownloadOperation.Uri;
            if (!(IsLocal(source) || (source.StartsWith("blob:") && IsLocal(source[5..]))))
            {
                download.Cancel = true;
                return;
            }
            using var dialog = new SaveFileDialog { FileName = Path.GetFileName(download.ResultFilePath) };
            if (dialog.ShowDialog(this) == DialogResult.OK)
                download.ResultFilePath = dialog.FileName;
            else
                download.Cancel = true;
        }
        finally { deferral.Complete(); }
    }

    private static void OpenExternal(Uri uri)
    {
        if (uri.Scheme is "https" or "http")
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
    }

    private async Task RunAction(Func<Task> action)
    {
        try { await action(); }
        catch (Exception error) when (!closing.IsCancellationRequested)
        {
            if (!initialized || smoke) Fail(error.Message);
            else MessageBox.Show(this, error.Message, "Ton3K", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
        catch (OperationCanceledException) when (closing.IsCancellationRequested) { }
    }

    private async Task<JsonDocument> Get(string route)
    {
        using var response = await api.GetAsync(route, closing.Token);
        return await ReadResponse(response);
    }

    private async Task Update(string route, object value)
    {
        using var payload = new StringContent(JsonSerializer.Serialize(value), Encoding.UTF8, "application/json");
        using var response = await api.PostAsync(route, payload, closing.Token);
        using var body = await ReadResponse(response);
    }

    private static async Task<JsonDocument> ReadResponse(HttpResponseMessage response)
    {
        var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        if (response.IsSuccessStatusCode) return body;
        using (body)
            throw new InvalidOperationException(body.RootElement.GetProperty("error").GetString());
    }

    private async Task<string> LibraryFolder()
    {
        using var state = await Get("api/status");
        return state.RootElement.GetProperty("library_root").GetString()!;
    }

    private async Task ChooseLibrary()
    {
        using var dialog = new FolderBrowserDialog { InitialDirectory = await LibraryFolder(), ShowNewFolderButton = false };
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        await Update("desktop/api/library", new { folder = dialog.SelectedPath });
        view.Reload();
    }

    private async Task RevealLibrary()
    {
        var folder = await LibraryFolder();
        Process.Start(new ProcessStartInfo(folder) { UseShellExecute = true });
    }

    private async Task ChooseDevices()
    {
        using var response = await Get("desktop/api/devices");
        var selected = response.RootElement.GetProperty("current").GetString()!.Split(':');
        using var dialog = new AudioDialog(response.RootElement.GetProperty("devices"),
            selected[0], selected.Length > 1 ? selected[1] : "default");
        if (dialog.ShowDialog(this) == DialogResult.OK)
            await Update("desktop/api/devices", new { device = dialog.Device });
    }

    private void Fail(string message)
    {
        ExitCode = 1;
        Log(message);
        if (smoke) { Close(); return; }
        status.Text = $"{message}{Environment.NewLine}{Environment.NewLine}Log: {Path.Combine(data, "windows-host.log")}";
        status.Visible = true;
        status.BringToFront();
        menu.BringToFront();
    }

    private void Log(string message)
    {
        try { File.AppendAllText(Path.Combine(data, "windows-host.log"), $"{DateTimeOffset.Now:O} {message}{Environment.NewLine}"); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        closing.Cancel();
        if (backend is not null)
        {
            using (backend)
            {
                backend.StandardInput.Close();
                if (!backend.WaitForExit(5000)) backend.Kill(entireProcessTree: true);
            }
        }
        api.Dispose();
        base.OnFormClosed(e);
    }
}

internal sealed class AudioDialog : Form
{
    private sealed record DeviceChoice(string Label, string Id)
    {
        public override string ToString() => Label;
    }
    private readonly ComboBox input = new() { Dock = DockStyle.Fill, DropDownStyle = ComboBoxStyle.DropDownList };
    private readonly ComboBox output = new() { Dock = DockStyle.Fill, DropDownStyle = ComboBoxStyle.DropDownList };
    public string Device => $"{((DeviceChoice)input.SelectedItem!).Id}:{((DeviceChoice)output.SelectedItem!).Id}";

    public AudioDialog(JsonElement devices, string currentInput, string currentOutput)
    {
        Text = "Audio devices";
        StartPosition = FormStartPosition.CenterParent;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        ClientSize = new Size(470, 125);
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 3, Padding = new Padding(12) };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 72));
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        layout.Controls.Add(new Label { Text = "Input", AutoSize = true }, 0, 0);
        layout.Controls.Add(input, 1, 0);
        layout.Controls.Add(new Label { Text = "Output", AutoSize = true }, 0, 1);
        layout.Controls.Add(output, 1, 1);
        var ok = new Button { Text = "OK", DialogResult = DialogResult.OK };
        var cancel = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel };
        var buttons = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft };
        buttons.Controls.AddRange([cancel, ok]);
        layout.Controls.Add(buttons, 1, 2);
        AcceptButton = ok;
        CancelButton = cancel;
        Controls.Add(layout);
        input.Items.Add(new DeviceChoice("System default", "default"));
        output.Items.Add(new DeviceChoice("System default", "default"));
        foreach (var device in devices.EnumerateArray())
        {
            var choice = new DeviceChoice($"{device.GetProperty("name").GetString()} ({device.GetProperty("host").GetString()})",
                device.GetProperty("id").GetString()!);
            if (device.GetProperty("inputs").GetInt32() > 0) input.Items.Add(choice);
            if (device.GetProperty("outputs").GetInt32() > 0) output.Items.Add(choice);
        }
        input.SelectedIndex = Index(input, currentInput);
        output.SelectedIndex = Index(output, currentOutput);
    }

    private static int Index(ComboBox box, string id)
    {
        for (int i = 0; i < box.Items.Count; i++)
            if (box.Items[i] is DeviceChoice choice && choice.Id == id) return i;
        return 0;
    }
}
