// uia_probe2.cs - UIA probe for ZHC Studio 2.0 gate (E-group v2)
// Anchors are HTML ids surfaced as AutomationId, which survives any label/wording change.
// Output: single-line JSON. CJK literals kept ASCII-escaped for codepage safety.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;
using System.Windows.Automation;

class Probe2
{
    static readonly string WIN_TITLE = "\u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0";
    static readonly string K_NEIHE = "\u5185\u6838 ";            // "neihe " (kernel)
    static readonly string T_SAVEAS = "\u53E6\u5B58\u4E3A";        // save as
    static readonly string T_OPEN = "\u6253\u5F00\u6587\u4EF6";     // open file

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetCursorPos(int x, int y);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetForegroundWindow(IntPtr h);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr h, int cmd);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool BringWindowToTop(IntPtr h);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern IntPtr GetForegroundWindow();
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
    static readonly IntPtr HWND_NOTOPMOST = new IntPtr(-2);
    static string FgState = "";

    static void Foreground(AutomationElement w)
    {
        try
        {
            IntPtr h = new IntPtr(w.Current.NativeWindowHandle);
            if (h == IntPtr.Zero) return;
            ShowWindow(h, 9);          // SW_RESTORE
            BringWindowToTop(h);
            SetForegroundWindow(h);
            for (int i = 0; i < 20 && GetForegroundWindow() != h; i++) Thread.Sleep(100);
            if (GetForegroundWindow() != h)
            {
                // Fallback: raise above everything so mouse hit-test lands on us even without foreground rights.
                SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040);
                FgState = "topmost";
            }
            else FgState = "foreground";
            Thread.Sleep(300);
        }
        catch { }
    }

    static List<AutomationElement> All(AutomationElement w)
    {
        var l = new List<AutomationElement>();
        try
        {
            AutomationElementCollection c = w.FindAll(TreeScope.Descendants, Condition.TrueCondition);
            foreach (AutomationElement e in c) l.Add(e);
        }
        catch { }
        return l;
    }

    static string Prop(AutomationElement e, AutomationProperty p)
    {
        try
        {
            object v = e.GetCurrentPropertyValue(p);
            return v == null ? "" : v.ToString();
        }
        catch { return ""; }
    }

    static AutomationElement ById(AutomationElement w, string id)
    {
        foreach (AutomationElement e in All(w))
            if (Prop(e, AutomationElement.AutomationIdProperty) == id) return e;
        return null;
    }

    static List<AutomationElement> Buttons(AutomationElement w)
    {
        var l = new List<AutomationElement>();
        foreach (AutomationElement e in All(w))
            if (Prop(e, AutomationElement.ControlTypeProperty) == "ControlType.Button" ||
                e.Current.ControlType == ControlType.Button) l.Add(e);
        return l;
    }

    static List<string> Names(AutomationElement w)
    {
        var l = new List<string>();
        foreach (AutomationElement e in All(w))
        {
            string ct = e.Current.ControlType.ProgrammaticName;
            if (ct == "ControlType.Text" || ct == "ControlType.Button")
            {
                string n = Prop(e, AutomationElement.NameProperty);
                if (n != "") l.Add(n);
            }
        }
        return l;
    }

    static bool HasText(AutomationElement w, string needle)
    {
        foreach (string n in Names(w)) if (n.IndexOf(needle) >= 0) return true;
        return false;
    }

    static string TextOf(AutomationElement o)
    {
        if (o == null) return "";
        var sb = new StringBuilder();
        string n = Prop(o, AutomationElement.NameProperty);
        if (n != "") sb.Append(n);
        try
        {
            object pat;
            if (o.TryGetCurrentPattern(ValuePattern.Pattern, out pat))
            {
                string v = ((ValuePattern)pat).Current.Value;
                if (v != "" && v != n) sb.Append(v);
            }
        }
        catch { }
        try
        {
            AutomationElementCollection kids = o.FindAll(TreeScope.Descendants,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Text));
            foreach (AutomationElement k in kids)
            {
                string t = Prop(k, AutomationElement.NameProperty);
                if (t != "" && sb.ToString().IndexOf(t) < 0) sb.Append(t);
            }
        }
        catch { }
        return sb.ToString();
    }

    // Output pane: #out by id -> aria-label -> largest Text in the lower half.
    static string OutText(AutomationElement w)
    {
        string t = TextOf(ById(w, "out"));
        if (t != "") return t;
        foreach (AutomationElement e in All(w))
        {
            string n = Prop(e, AutomationElement.NameProperty);
            if (n == "\u8F93\u51FA\u5185\u5BB9")
            {
                string t2 = TextOf(e);
                if (t2 != "") return t2;
            }
        }
        string best = ""; double bestArea = 0;
        try
        {
            var wr = w.Current.BoundingRectangle;
            double midY = wr.Top + wr.Height * 0.5;
            foreach (AutomationElement e in All(w))
            {
                if (e.Current.ControlType != ControlType.Text) continue;
                var r = e.Current.BoundingRectangle;
                if (r.Width <= 0 || r.Height <= 0) continue;
                if (r.Top < midY) continue;
                double a = r.Width * r.Height;
                if (a > bestArea) { bestArea = a; best = Prop(e, AutomationElement.NameProperty); }
            }
        }
        catch { }
        return best;
    }

    static bool Invoke(AutomationElement e)
    {
        if (e == null) return false;
        try
        {
            object p;
            if (e.TryGetCurrentPattern(InvokePattern.Pattern, out p))
            {
                ((InvokePattern)p).Invoke();
                return true;
            }
        }
        catch { }
        try { e.SetFocus(); return false; } catch { return false; }
    }

    static string PtInfo = "";
    static bool ClickCentre(AutomationElement e)
    {
        if (e == null) return false;
        try
        {
            var r = e.Current.BoundingRectangle;
            if (r.IsEmpty || r.Width <= 0 || r.Height <= 0) return false;
            int x = (int)(r.Left + r.Width / 2.0), y = (int)(r.Top + r.Height / 2.0);
            try
            {
                AutomationElement at = AutomationElement.FromPoint(new System.Windows.Point(x, y));
                if (at != null)
                    PtInfo = x + "," + y + "=>" + Prop(at, AutomationElement.AutomationIdProperty) + "/" + Prop(at, AutomationElement.NameProperty);
                else PtInfo = x + "," + y + "=>null";
            }
            catch { PtInfo = x + "," + y + "=>err"; }
            SetCursorPos(x, y);
            Thread.Sleep(120);
            mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);
            Thread.Sleep(60);
            mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);
            Thread.Sleep(250);
            return true;
        }
        catch { return false; }
    }

    static string HitMode = "";
    static bool Hit(AutomationElement w, string id)
    {
        AutomationElement e = ById(w, id);
        if (e == null) { HitMode = "none"; return false; }
        Foreground(w);
        // Real click first: InvokePattern on WebView2 HTML buttons can report success yet not fire.
        if (ClickCentre(e)) { HitMode = "click"; return true; }
        bool ok = Invoke(e);
        HitMode = ok ? "invoke" : "fail";
        return ok;
    }

    static string WaitOut(AutomationElement w, string needle, int sec)
    {
        var end = DateTime.Now.AddSeconds(sec);
        string last = "";
        while (DateTime.Now < end)
        {
            last = OutText(w);
            if (last != null && last.IndexOf(needle) >= 0) return last;
            Thread.Sleep(400);
        }
        return last;
    }

    static string J(string s)
    {
        if (s == null) return "null";
        var sb = new StringBuilder("\"");
        foreach (char ch in s)
        {
            if (ch == '"') sb.Append("\\\"");
            else if (ch == '\\') sb.Append("\\\\");
            else if (ch == '\n') sb.Append("\\n");
            else if (ch == '\r') sb.Append("\\r");
            else if (ch == '\t') sb.Append("\\t");
            else if (ch < 0x20) sb.Append("\\u" + ((int)ch).ToString("x4"));
            else sb.Append(ch);
        }
        sb.Append("\"");
        return sb.ToString();
    }

    [STAThread]
    static void Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        try { SetProcessDPIAware(); } catch { }
        string title = WIN_TITLE; int wait = 45;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--win-title" && i + 1 < args.Length) title = args[i + 1];
            if (args[i] == "--wait" && i + 1 < args.Length) int.TryParse(args[i + 1], out wait);
        }

        try {
        var o = new StringBuilder();
        AutomationElement w = null;
        var end = DateTime.Now.AddSeconds(wait);
        while (DateTime.Now < end)
        {
            Condition c = new PropertyCondition(AutomationElement.NameProperty, title);
            w = AutomationElement.RootElement.FindFirst(TreeScope.Children, c);
            if (w != null) break;
            Thread.Sleep(400);
        }
        if (w == null) { Console.Write("{\"stage\":\"no-window\"}"); return; }
        try { w.SetFocus(); } catch { }
        // 等首帧渲染完成：2.0 壳冷启动 WebView 首帧可达数十秒，固定 900ms 会让 E2 假失败
        var swReady = System.Diagnostics.Stopwatch.StartNew();
        while (swReady.Elapsed.TotalSeconds < 60)
        {
            Thread.Sleep(500);
            try
            {
                int nReady = w.FindAll(TreeScope.Descendants,
                    new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button)).Count;
                if (nReady >= 8) break;
            }
            catch { }
        }

        // E2: tree ready + anchor ids
        var btnNames = new List<string>();
        foreach (AutomationElement be in Buttons(w)) { try { btnNames.Add(be.Current.Name); } catch { } }
        int btns = btnNames.Count;
        var anchorIds = new[] { "btnRunTop", "btnCheckTop", "btnClearOut", "emptySample" };
        var anchors = new List<string>();
        foreach (string id in anchorIds) if (ById(w, id) != null) anchors.Add(id);
        string outIdPresent = ById(w, "out") != null ? "yes" : "no";
        string engine = "";
        foreach (string n in Names(w)) if (n.StartsWith(K_NEIHE)) { engine = n; break; }
        string outStart = OutText(w);

        // E3: load sample first (2.0 shell may start with an empty buffer), then click run
        bool sampleHit = Hit(w, "emptySample");
        Thread.Sleep(1200);
        string codeLen = "";
        {
            AutomationElement ce = ById(w, "code");
            if (ce != null)
            {
                try
                {
                    object pat;
                    if (ce.TryGetCurrentPattern(ValuePattern.Pattern, out pat))
                        codeLen = ((ValuePattern)pat).Current.Value.Length.ToString(CultureInfo.InvariantCulture);
                }
                catch { }
                if (codeLen == "") codeLen = TextOf(ce).Length.ToString(CultureInfo.InvariantCulture);
            }
            else codeLen = "no-code-elem";
        }
        var baseTexts = new HashSet<string>(Names(w));
        bool runHit = Hit(w, "btnRunTop");
        string ptRun = PtInfo;
        string runMode = HitMode;
        string runOut = WaitOut(w, "5050", 3);
        bool runHas5050 = runOut != null && runOut.IndexOf("5050") >= 0;
        bool runHasExit0 = runOut != null && (runOut.IndexOf("\u9000\u51FA\u7801 0") >= 0 || runOut.IndexOf("\u9000\u51FA\u7801: 0") >= 0 || runOut.IndexOf("exit") >= 0 && runOut.IndexOf(" 0") >= 0);
        var added = new List<string>();
        foreach (string n in Names(w)) if (!baseTexts.Contains(n) && n.Length <= 60) added.Add(n);
        string addedTexts = string.Join("|", added.ToArray());

        // E4: click clear
        bool clearHit = Hit(w, "btnClearOut");
        string clearMode = HitMode;
        Thread.Sleep(800);
        string clearOut = OutText(w);
        bool clearOk = clearOut == null || (clearOut.IndexOf("5050") < 0 && clearOut.IndexOf("\u9000\u51FA\u7801") < 0);

        // E5: click check (diagnose)
        bool diagHit = Hit(w, "btnCheckTop");
        string diagMode = HitMode;
        string diagOut = WaitOut(w, "\"ok\"", 3);
        bool diagHasOk = diagOut != null && diagOut.IndexOf("\"ok\"") >= 0;
        bool diagNoResidue = diagOut == null || diagOut.IndexOf("5050") < 0;

        // E8: save-as modal via Ctrl+Shift+S, then close with modalClose
        System.Windows.Forms.SendKeys.SendWait("^+s");
        Thread.Sleep(1200);
        bool saveAsShown = ById(w, "modalClose") != null || HasText(w, T_SAVEAS);
        bool saveAsClose = Hit(w, "modalClose");
        string saveCloseMode = HitMode;
        Thread.Sleep(1200);
        bool saveAsClosed = ById(w, "modalClose") == null;
        if (!saveAsClosed) { Hit(w, "modalClose"); Thread.Sleep(1000); saveAsClosed = ById(w, "modalClose") == null; }

        // E9: open-file modal via Ctrl+O
        System.Windows.Forms.SendKeys.SendWait("^o");
        Thread.Sleep(1200);
        bool openShown = ById(w, "modalClose") != null || HasText(w, T_OPEN);
        bool openClose = Hit(w, "modalClose");
        string openCloseMode = HitMode;
        Thread.Sleep(1200);
        bool openClosed = ById(w, "modalClose") == null;
        if (!openClosed) { Hit(w, "modalClose"); Thread.Sleep(1000); openClosed = ById(w, "modalClose") == null; }

        o.Append("{\"stage\":\"done\"");
        o.Append(",\"winTitle\":" + J(Prop(w, AutomationElement.NameProperty)));
        o.Append(",\"treeReady\":" + (btns >= 8 ? "true" : "false"));
        o.Append(",\"btnCount\":" + btns.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"anchors\":" + J(string.Join(",", anchors.ToArray())));
        o.Append(",\"anchorCount\":" + anchors.Count.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"names\":" + J(string.Join("|", btnNames.ToArray())));
        o.Append(",\"outIdPresent\":" + J(outIdPresent));
        o.Append(",\"engineText\":" + J(engine));
        o.Append(",\"outStart\":" + J(Shorten(outStart)));
        o.Append(",\"sampleHit\":" + (sampleHit ? "true" : "false"));
        o.Append(",\"pt\":" + J(PtInfo));
        o.Append(",\"ptRun\":" + J(ptRun));
        o.Append(",\"fgState\":" + J(FgState));
        o.Append(",\"codeLen\":" + J(codeLen));
        o.Append(",\"addedTexts\":" + J(addedTexts));
        o.Append(",\"runHit\":" + (runHit ? "true" : "false"));
        o.Append(",\"runMode\":" + J(runMode));
        o.Append(",\"runHas5050\":" + (runHas5050 ? "true" : "false"));
        o.Append(",\"runHasExit0\":" + (runHasExit0 ? "true" : "false"));
        o.Append(",\"runOut\":" + J(Shorten(runOut)));
        o.Append(",\"clearHit\":" + (clearHit ? "true" : "false"));
        o.Append(",\"clearOk\":" + (clearOk ? "true" : "false"));
        o.Append(",\"clearOut\":" + J(Shorten(clearOut)));
        o.Append(",\"diagHit\":" + (diagHit ? "true" : "false"));
        o.Append(",\"diagHasOk\":" + (diagHasOk ? "true" : "false"));
        o.Append(",\"diagNoResidue\":" + (diagNoResidue ? "true" : "false"));
        o.Append(",\"diagOut\":" + J(Shorten(diagOut)));
        o.Append(",\"saveAsShown\":" + (saveAsShown ? "true" : "false"));
        o.Append(",\"saveAsClose\":" + (saveAsClose ? "true" : "false"));
        o.Append(",\"saveAsClosed\":" + (saveAsClosed ? "true" : "false"));
        o.Append(",\"openShown\":" + (openShown ? "true" : "false"));
        o.Append(",\"openClose\":" + (openClose ? "true" : "false"));
        o.Append(",\"openClosed\":" + (openClosed ? "true" : "false"));
        o.Append("}");
        Console.Write(o.ToString());
        } catch (Exception ex) { try { Console.Write("{\"stage\":\"exception\",\"exception\":" + J(ex.GetType().Name + ":" + ex.Message) + "}"); } catch { } }
    }

    static string Shorten(string s)
    {
        if (s == null) return "";
        s = s.Replace("\r", "");
        return s.Length > 900 ? s.Substring(0, 900) + "..." : s;
    }
}
