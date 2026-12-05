using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
using System.Xml.Serialization;
using Microsoft.Win32;

namespace AICharacterCursors
{
    public class SavedValue
    {
        public string Name;
        public bool Exists;
        public RegistryValueKind Kind;
        public string[] Data = new string[0];

        public static SavedValue From(string name, object value, RegistryValueKind kind)
        {
            var result = new SavedValue { Name = name, Exists = value != null, Kind = kind };
            if (value is byte[]) result.Data = new[] { Convert.ToBase64String((byte[])value) };
            else if (value is string[]) result.Data = (string[])value;
            else if (value != null) result.Data = new[] { Convert.ToString(value, CultureInfo.InvariantCulture) };
            return result;
        }

        public object Decode()
        {
            if (!Exists) return null;
            if (Kind == RegistryValueKind.MultiString) return Data;
            if (Data == null || Data.Length != 1) throw new InvalidDataException("备份值不完整。");
            switch (Kind)
            {
                case RegistryValueKind.Binary:
                case RegistryValueKind.None: return Convert.FromBase64String(Data[0]);
                case RegistryValueKind.DWord: return Int32.Parse(Data[0], CultureInfo.InvariantCulture);
                case RegistryValueKind.QWord: return Int64.Parse(Data[0], CultureInfo.InvariantCulture);
                case RegistryValueKind.String:
                case RegistryValueKind.ExpandString: return Data[0] ?? "";
                default: throw new InvalidDataException("备份含无法识别的注册表类型。");
            }
        }
    }

    public class Snapshot
    {
        public int Version = 1;
        public SavedValue[] Values;
        public SavedValue Scheme;

        public void Validate()
        {
            if (Version != 1 || Values == null || Values.Length != Engine.Names.Length ||
                !Values.Select(v => v.Name).SequenceEqual(Engine.Names))
                throw new InvalidDataException("指针备份格式不正确。");
            foreach (var v in Values) v.Decode();
            if (Scheme != null)
            {
                if (!Engine.IsOurScheme(Scheme.Name)) throw new InvalidDataException("方案记录不属于本程序。");
                Scheme.Decode();
            }
        }
    }

    interface ISettings
    {
        SavedValue Read(string name, bool scheme);
        void Write(SavedValue value, bool scheme);
        void Refresh();
    }

    class WindowsSettings : ISettings
    {
        const string Current = @"Control Panel\Cursors";
        public SavedValue Read(string name, bool scheme)
        {
            using (var key = Registry.CurrentUser.OpenSubKey(scheme ? Current + @"\Schemes" : Current))
            {
                object raw = key == null ? null : key.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames);
                return SavedValue.From(name, raw, raw == null ? RegistryValueKind.Unknown : key.GetValueKind(name));
            }
        }
        public void Write(SavedValue value, bool scheme)
        {
            string path = scheme ? Current + @"\Schemes" : Current;
            if (!value.Exists)
            {
                using (var key = Registry.CurrentUser.OpenSubKey(path, true))
                    if (key != null) key.DeleteValue(value.Name, false);
                return;
            }
            using (var key = Registry.CurrentUser.CreateSubKey(path))
                key.SetValue(value.Name, value.Decode(), value.Kind);
        }
        public void Refresh()
        {
            if (!Native.SystemParametersInfo(0x0057, 0, IntPtr.Zero, 3))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Windows 无法刷新指针。");
        }
    }

    static class Native
    {
        [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
        public static extern bool SystemParametersInfo(uint action, uint param, IntPtr data, uint flags);
        [DllImport("user32.dll", EntryPoint="LoadCursorFromFileW", CharSet=CharSet.Unicode, SetLastError=true)]
        public static extern IntPtr LoadCursorFromFile(string path);
        [DllImport("user32.dll")] public static extern bool DestroyCursor(IntPtr cursor);
        [DllImport("user32.dll")] public static extern IntPtr SetCursor(IntPtr cursor);
        [DllImport("user32.dll")] public static extern bool DrawIconEx(IntPtr device, int x, int y,
            IntPtr cursor, int width, int height, uint frame, IntPtr brush, uint flags);
    }

    static class Engine
    {
        public static readonly string[] Ids = { "gpt", "claude", "deepseek", "grok", "gemini" };
        public static readonly string[] Titles = { "GPT", "Claude", "DeepSeek", "Grok", "Gemini" };
        public const int Pixels = 64;
        public static readonly string[] Roles = { "Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen", "No", "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand", "Pin", "Person" };
        public static readonly string[] Names = new[] { "", "Scheme Source" }.Concat(Roles).ToArray();
        public static readonly string[] Assets = { "normal.ani", "help.ani", "working.ani", "busy.ani", "precision.ani", "text.ani", "handwriting.ani", "unavailable.ani", "resize_v.ani", "resize_h.ani", "resize_d1.ani", "resize_d2.ani", "move.ani", "alternate.ani", "link.ani", "location.ani", "person.ani" };
        public static readonly string[] Captions = { "常规选择", "帮助选择", "后台运行", "繁忙等待", "精确选择", "文本选择", "手写", "不可用", "垂直调整", "水平调整", "沿主对角线调整", "沿副对角线调整", "移动", "候选选择", "链接选择", "位置选择", "人员选择" };
        static readonly XmlSerializer Serializer = new XmlSerializer(typeof(Snapshot));
        static string SchemeName(int role) { return "AI Character Cursors - " + Titles[role] + " " + Pixels + "px (Full)"; }
        public static bool IsOurScheme(string name)
        {
            return Enumerable.Range(0, Ids.Length).Any(i => SchemeName(i) == name)
                || Titles.Take(4).Any(title => "AI Character Cursors - " + title + " 64px" == name);
        }
        public static Snapshot Capture(ISettings store, string scheme)
        {
            return new Snapshot { Values = Names.Select(n => store.Read(n, false)).ToArray(), Scheme = scheme == null ? null : store.Read(scheme, true) };
        }
        static void Replay(ISettings store, Snapshot snapshot)
        {
            snapshot.Validate();
            if (snapshot.Scheme != null) store.Write(snapshot.Scheme, true);
            foreach (var value in snapshot.Values) store.Write(value, false);
            store.Refresh();
        }
        static void SaveNew(string path, Snapshot snapshot)
        {
            string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    Serializer.Serialize(file, snapshot);
                    file.Flush(true);
                }
                File.Move(temp, path);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }
        static Snapshot ReadSnapshot(string path)
        {
            using (var reader = System.Xml.XmlReader.Create(path, new System.Xml.XmlReaderSettings { DtdProcessing = System.Xml.DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 4 * 1024 * 1024 }))
            {
                var result = (Snapshot)Serializer.Deserialize(reader);
                result.Validate();
                return result;
            }
        }
        static string Hash(byte[] bytes)
        {
            using (var hash = SHA256.Create()) return BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "");
        }
        public static void CheckCursor(string file)
        {
            IntPtr cursor = Native.LoadCursorFromFile(file);
            if (cursor == IntPtr.Zero) throw new InvalidDataException("Windows 无法读取指针：" + Path.GetFileName(file));
            Native.DestroyCursor(cursor);
        }
        static string Deploy(string source, string root, int role, Action<string> verify)
        {
            string input = Path.Combine(source, Ids[role], Pixels.ToString());
            byte[][] files = Assets.Select(n => File.ReadAllBytes(Path.Combine(input, n))).ToArray();
            string fingerprint = Hash(Encoding.ASCII.GetBytes(String.Join("", files.Select(Hash))));
            string parent = Path.Combine(root, "themes", Ids[role], Pixels.ToString());
            string dest = Path.Combine(parent, fingerprint);
            Directory.CreateDirectory(parent);
            if (!Directory.Exists(dest))
            {
                string staging = Path.Combine(parent, ".staging-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(staging);
                try
                {
                    for (int i = 0; i < Assets.Length; i++) File.WriteAllBytes(Path.Combine(staging, Assets[i]), files[i]);
                    foreach (var name in Assets) verify(Path.Combine(staging, name));
                    Directory.Move(staging, dest);
                }
                finally { if (Directory.Exists(staging)) Directory.Delete(staging, true); }
            }
            for (int i = 0; i < Assets.Length; i++)
            {
                string file = Path.Combine(dest, Assets[i]);
                if (Hash(File.ReadAllBytes(file)) != Hash(files[i])) throw new InvalidDataException("已保存的光标文件校验失败。");
                verify(file);
            }
            return dest;
        }
        public static bool HasBackup(string root) { return File.Exists(Path.Combine(root, "original.xml")); }
        public static void Change(ISettings store, string root, string source, int role, bool restore, Action<string> verify)
        {
            if (!restore && (role < 0 || role >= Ids.Length)) throw new ArgumentOutOfRangeException("role");
            if (restore && !HasBackup(root)) throw new InvalidOperationException("还没有备份，首次应用时会自动保存。");
            Directory.CreateDirectory(root);
            using (var guard = new FileStream(Path.Combine(root, "settings.lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None))
            {
                // The simple and full editions share the initial backup and lock.
                // Finish any interrupted transition from the old edition first.
                string legacy = Path.Combine(root, "pending.xml");
                if (File.Exists(legacy)) { Replay(store, ReadSnapshot(legacy)); File.Delete(legacy); }
                string journal = Path.Combine(root, "pending-full.xml");
                if (File.Exists(journal)) { Replay(store, ReadSnapshot(journal)); File.Delete(journal); }
                string name = restore ? null : SchemeName(role);
                string dest = restore ? null : Deploy(source, root, role, verify);
                string backup = Path.Combine(root, "original.xml");
                if (!File.Exists(backup)) SaveNew(backup, Capture(store, null));
                var original = ReadSnapshot(backup);
                if (original.Scheme != null) throw new InvalidDataException("初始指针备份格式不正确。");
                Snapshot before = Capture(store, name);
                before.Validate();
                Snapshot target = original;
                if (!restore)
                {
                    var values = original.Values.ToDictionary(v => v.Name);
                    values[""] = SavedValue.From("", name, RegistryValueKind.String);
                    values["Scheme Source"] = SavedValue.From("Scheme Source", 1, RegistryValueKind.DWord);
                    var paths = new string[Roles.Length];
                    for (int i = 0; i < Roles.Length; i++)
                    {
                        paths[i] = Path.Combine(dest, Assets[i]);
                        values[Roles[i]] = SavedValue.From(Roles[i], paths[i], RegistryValueKind.ExpandString);
                    }
                    target = new Snapshot { Values = Names.Select(k => values[k]).ToArray(),
                        Scheme = SavedValue.From(name, String.Join(",", paths), RegistryValueKind.ExpandString) };
                }
                SaveNew(journal, before);
                try { Replay(store, target); File.Delete(journal); }
                catch (Exception failed)
                {
                    try { Replay(store, before); File.Delete(journal); }
                    catch (Exception undo) { throw new IOException("切换未完成。已保留恢复记录，下次应用或还原时会重试。" + Environment.NewLine + undo.Message, failed); }
                    throw;
                }
            }
        }
    }

    class Sample : Panel
    {
        IntPtr sampleCursor;
        string caption;
        public Sample(string text)
        {
            caption = text;
            AccessibleName = text;
            BackColor = Color.FromArgb(245, 246, 249);
            DoubleBuffered = true;
            Dock = DockStyle.Fill;
            Margin = new Padding(3);
        }
        public bool LoadSample(string file, string title)
        {
            IntPtr next = Native.LoadCursorFromFile(file);
            if (sampleCursor != IntPtr.Zero) Native.DestroyCursor(sampleCursor);
            sampleCursor = next;
            caption = title;
            AccessibleName = title;
            Invalidate();
            return next != IntPtr.Zero;
        }
        public bool HasVisibleThumbnail()
        {
            using (var bitmap = new Bitmap(ClientSize.Width, ClientSize.Height))
            {
                DrawToBitmap(bitmap, ClientRectangle);
                int background = BackColor.ToArgb();
                int pictureHeight = ClientSize.Height - Font.Height - 8;
                for (int y = 1; y < pictureHeight - 1; y++)
                    for (int x = 1; x < ClientSize.Width - 1; x++)
                        if (bitmap.GetPixel(x, y).ToArgb() != background) return true;
                return false;
            }
        }
        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x0020 && sampleCursor != IntPtr.Zero) { Native.SetCursor(sampleCursor); m.Result = new IntPtr(1); return; }
            base.WndProc(ref m);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            int captionHeight = Math.Min(ClientSize.Height, Font.Height + 8);
            int pictureHeight = ClientSize.Height - captionHeight;
            int pixels = Math.Min(Engine.Pixels, Math.Min(ClientSize.Width, pictureHeight) - 4);
            if (sampleCursor != IntPtr.Zero && pixels > 0)
            {
                IntPtr dc = e.Graphics.GetHdc();
                try { Native.DrawIconEx(dc, (ClientSize.Width - pixels) / 2, (pictureHeight - pixels) / 2,
                    sampleCursor, pixels, pixels, 0, IntPtr.Zero, 3); }
                finally { e.Graphics.ReleaseHdc(dc); }
            }
            var bounds = new Rectangle(0, pictureHeight, ClientSize.Width, captionHeight);
            TextRenderer.DrawText(e.Graphics, caption, Font, bounds, ForeColor, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
        }
        protected override void Dispose(bool disposing)
        {
            if (sampleCursor != IntPtr.Zero) { Native.DestroyCursor(sampleCursor); sampleCursor = IntPtr.Zero; }
            base.Dispose(disposing);
        }
    }

    class Chooser : Form
    {
        readonly ComboBox role = new ComboBox(), state = new ComboBox();
        readonly Button apply = new Button(), restore = new Button();
        readonly Label status = new Label();
        readonly Sample[] samples = { new Sample("常规指针"), new Sample("选择文字"), new Sample("繁忙等待") };
        readonly string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AICharacterCursorsSimple");
        readonly string source = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "cursors");
        bool allFilesReady;
        public Chooser()
        {
            Text = "AI 角色指针合集 · 64 像素";
            Font = new Font("Microsoft YaHei UI", 10);
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(460, 330);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 6, Padding = new Padding(16) };
            Controls.Add(layout);
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 60));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 40));
            foreach (int h in new[] { 42, 36, 104, 43, 43 }) layout.RowStyles.Add(new RowStyle(SizeType.Absolute, h));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            var selector = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Margin = Padding.Empty };
            selector.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            selector.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            selector.Controls.Add(new Label { Text = "角色", AutoSize = true, Margin = new Padding(3, 5, 9, 0) }, 0, 0);
            role.DropDownStyle = ComboBoxStyle.DropDownList;
            role.AccessibleName = "角色";
            role.Dock = DockStyle.Top;
            role.Items.AddRange(Engine.Titles);
            selector.Controls.Add(role, 1, 0);
            layout.Controls.Add(selector, 0, 0); layout.SetColumnSpan(selector, 2);
            var previewBar = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, Margin = Padding.Empty };
            previewBar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            previewBar.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            previewBar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 136));
            previewBar.Controls.Add(new Label { Text = "悬停试用", AutoSize = true, Margin = new Padding(3, 5, 3, 0) }, 0, 0);
            previewBar.Controls.Add(new Label { Text = "第三格预览", AutoSize = true, Margin = new Padding(3, 5, 3, 0) }, 1, 0);
            state.AccessibleName = "第三格预览状态";
            state.DropDownStyle = ComboBoxStyle.DropDownList;
            state.Dock = DockStyle.Top;
            state.Items.AddRange(Engine.Captions);
            previewBar.Controls.Add(state, 2, 0);
            layout.Controls.Add(previewBar, 0, 1); layout.SetColumnSpan(previewBar, 2);
            var previews = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, Margin = Padding.Empty };
            for (int i = 0; i < samples.Length; i++) { previews.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f / 3)); previews.Controls.Add(samples[i], i, 0); }
            layout.Controls.Add(previews, 0, 2); layout.SetColumnSpan(previews, 2);
            var notes = new Label { Text = "应用后将切换 Windows 的全部 17 种指针状态。", Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft };
            layout.Controls.Add(notes, 0, 3); layout.SetColumnSpan(notes, 2);
            apply.Text = "应用指针"; restore.Text = "还原原指针"; apply.Dock = restore.Dock = DockStyle.Fill;
            layout.Controls.Add(apply, 0, 4); layout.Controls.Add(restore, 1, 4);
            status.Dock = DockStyle.Fill; status.TextAlign = ContentAlignment.MiddleLeft;
            layout.Controls.Add(status, 0, 5); layout.SetColumnSpan(status, 2);
            role.SelectedIndex = 0;
            state.SelectedIndex = 3;
            role.SelectedIndexChanged += (s, e) => UpdatePreview();
            state.SelectedIndexChanged += (s, e) => UpdateThirdSample();
            apply.Click += (s, e) => Commit(false);
            restore.Click += (s, e) => Commit(true);
            UpdatePreview();
        }
        string AssetPath(int index)
        {
            return Path.Combine(source, Engine.Ids[role.SelectedIndex], Engine.Pixels.ToString(), Engine.Assets[index]);
        }
        void UpdateThirdSample()
        {
            int index = state.SelectedIndex;
            bool ready = samples[2].LoadSample(AssetPath(index), Engine.Captions[index]) && allFilesReady;
            apply.Enabled = ready;
            restore.Enabled = Engine.HasBackup(root);
            status.Text = ready ? "点击「应用指针」后生效，可随时还原。" : "此款资源缺失或无法读取，请核对 cursors 文件夹。";
        }
        void UpdatePreview()
        {
            allFilesReady = true;
            try { for (int i = 0; i < Engine.Roles.Length; i++) Engine.CheckCursor(AssetPath(i)); }
            catch (InvalidDataException) { allFilesReady = false; }
            allFilesReady &= samples[0].LoadSample(AssetPath(0), Engine.Captions[0]);
            allFilesReady &= samples[1].LoadSample(AssetPath(5), Engine.Captions[5]);
            UpdateThirdSample();
        }
        public bool CheckAllPreviews()
        {
            for (int i = 0; i < role.Items.Count; i++)
            {
                role.SelectedIndex = i;
                if (!apply.Enabled || samples.Any(sample => !sample.HasVisibleThumbnail())) return false;
                for (int j = 0; j < state.Items.Count; j++)
                {
                    state.SelectedIndex = j;
                    if (!apply.Enabled || !samples[2].HasVisibleThumbnail()) return false;
                }
            }
            return true;
        }
        void Commit(bool revert)
        {
            try
            {
                Engine.Change(new WindowsSettings(), root, source, role.SelectedIndex, revert, Engine.CheckCursor);
                status.Text = revert ? "已还原首次应用前的指针。" : "已应用 " + Engine.Titles[role.SelectedIndex] + "。";
            }
            catch (Exception e) { MessageBox.Show(this, e.Message, "切换指针", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
            restore.Enabled = Engine.HasBackup(root);
        }
    }

    class FakeSettings : ISettings
    {
        readonly Dictionary<string, SavedValue> values = new Dictionary<string, SavedValue>();
        public bool FailRefresh;
        public string FailSlot;
        public SavedValue Read(string name, bool scheme) { SavedValue val; return values.TryGetValue((scheme ? "scheme/" : "") + name, out val) ? val : SavedValue.From(name, null, RegistryValueKind.Unknown); }
        public void Write(SavedValue v, bool scheme)
        {
            if (!scheme && v.Name == FailSlot) { FailSlot = null; throw new IOException("模拟部分写入失败"); }
            string key = (scheme ? "scheme/" : "") + v.Name;
            if (v.Exists) values[key] = v; else values.Remove(key);
        }
        public void Refresh() { if (FailRefresh) { FailRefresh = false; throw new IOException("模拟刷新失败"); } }
    }

    static class Program
    {
        static void Assert(bool condition) { if (!condition) throw new InvalidOperationException("自检失败。"); }
        static string SnapshotText(Snapshot state)
        {
            using (var writer = new StringWriter(CultureInfo.InvariantCulture))
            {
                new XmlSerializer(typeof(Snapshot)).Serialize(writer, state);
                return writer.ToString();
            }
        }
        static void VerifyInstall(FakeSettings fake, int role)
        {
            string[] paths = Engine.Roles.Select(k => (string)fake.Read(k, false).Decode()).ToArray();
            for (int i = 0; i < paths.Length; i++)
                Assert(Path.GetFileName(paths[i]) == Engine.Assets[i] && File.ReadAllText(paths[i]) == Engine.Ids[role] + Engine.Assets[i]);
            string scheme = (string)fake.Read("", false).Decode();
            Assert(fake.Read(scheme, true).Decode().Equals(String.Join(",", paths)));
        }
        static void SelfTest()
        {
            string temp = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "ai-cursor-test-" + Guid.NewGuid().ToString("N"))).FullName;
            try
            {
                var fake = new FakeSettings();
                fake.Write(SavedValue.From("Help", @"%SystemRoot%\Cursors\help.cur", RegistryValueKind.ExpandString), false);
                fake.Write(SavedValue.From("Scheme Source", 2, RegistryValueKind.DWord), false);
                string source = Path.Combine(temp, "source"), userRoot = Path.Combine(temp, "settings");
                string firstSettings = SnapshotText(Engine.Capture(fake, null));
                foreach (var id in Engine.Ids)
                {
                    var dir = Directory.CreateDirectory(Path.Combine(source, id, "64"));
                    foreach (string file in Engine.Assets) File.WriteAllText(Path.Combine(dir.FullName, file), id + file);
                }
                Action<string> verifier = path => Assert(File.ReadAllBytes(path).Length > 0);
                Engine.Change(fake, userRoot, source, 0, false, verifier);
                VerifyInstall(fake, 0);
                byte[] firstBackup = File.ReadAllBytes(Path.Combine(userRoot, "original.xml"));
                string installed = SnapshotText(Engine.Capture(fake, null));
                string scheme = (string)fake.Read("", false).Decode();
                for (int mode = 0; mode < 2; mode++)
                {
                    if (mode == 0) fake.FailSlot = "SizeNS"; else fake.FailRefresh = true;
                    try { Engine.Change(fake, userRoot, source, 1, false, verifier); throw new InvalidOperationException("未捕获切换失败。"); } catch (IOException) {}
                    Assert(SnapshotText(Engine.Capture(fake, null)) == installed);
                    Assert(!fake.Read("AI Character Cursors - Claude 64px (Full)", true).Exists);
                }
                foreach (int role in new[] { 1, 2, 3, 4, 0, 1 })
                {
                    Engine.Change(fake, userRoot, source, role, false, verifier);
                    VerifyInstall(fake, role);
                    Assert(fake.Read(scheme, true).Exists);
                }
                string last = SnapshotText(Engine.Capture(fake, null));
                File.Delete(Path.Combine(source, "gemini", "64", "person.ani"));
                try { Engine.Change(fake, userRoot, source, 4, false, verifier); throw new InvalidOperationException("未捕获单项资源缺失。"); } catch (FileNotFoundException) {}
                Assert(last == SnapshotText(Engine.Capture(fake, null)));
                Assert(firstBackup.SequenceEqual(File.ReadAllBytes(Path.Combine(userRoot, "original.xml"))));
                Engine.Change(fake, userRoot, source, 0, true, verifier);
                Assert(firstSettings == SnapshotText(Engine.Capture(fake, null)));

                // Emulate an original.xml from the compatible simple edition and its active cursor.
                string oldRoot = Directory.CreateDirectory(Path.Combine(temp, "old-simple")).FullName;
                File.WriteAllBytes(Path.Combine(oldRoot, "original.xml"), firstBackup);
                fake.Write(SavedValue.From("", "AI Character Cursors - GPT 64px", RegistryValueKind.String), false);
                fake.Write(SavedValue.From("Arrow", @"C:\simple\normal.ani", RegistryValueKind.ExpandString), false);
                Engine.Change(fake, oldRoot, source, 2, false, verifier);
                VerifyInstall(fake, 2);
                Engine.Change(fake, oldRoot, source, 0, true, verifier);
                Assert(firstSettings == SnapshotText(Engine.Capture(fake, null)));
                Assert(firstBackup.SequenceEqual(File.ReadAllBytes(Path.Combine(oldRoot, "original.xml"))));
            }
            finally { Directory.Delete(temp, true); }
        }
        [STAThread]
        static int Main(string[] args)
        {
            try
            {
                if (args.Length == 1 && args[0] == "--self-test") { SelfTest(); return 0; }
                bool smoke = args.Length == 1 && args[0] == "--smoke-test";
                if (!smoke && args.Length != 0) return 2;
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                bool previewsLoaded = true;
                using (var form = new Chooser())
                {
                    if (smoke) form.Shown += (s, e) => form.BeginInvoke(new Action(() =>
                    {
                        previewsLoaded = form.CheckAllPreviews();
                        form.Close();
                    }));
                    Application.Run(form);
                }
                return previewsLoaded ? 0 : 1;
            }
            catch (Exception e) { if (args.Length == 0) MessageBox.Show(e.ToString(), "AI 角色指针"); else Console.Error.WriteLine(e); return 1; }
        }
    }
}
