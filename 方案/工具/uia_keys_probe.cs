// uia_keys_probe.cs - UIA keyboard probe for ZHC Studio 2.0
// Verifies real-window key bindings: Ctrl+Shift+P (palette), Ctrl+J (agent), Ctrl+` (dock), Ctrl+B (sidebar).
// Output: single-line JSON on stdout. All CJK kept ASCII-escaped for codepage safety.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;
using System.Windows.Automation;

class KeyProbe
{
    // "\u547D\u4EE4\u9762\u677F" == command palette
    static readonly string PALETTE_HINT = "\u8F93\u5165\u547D\u4EE4\u6216\u529F\u80FD\u540D\u79F0";
    static readonly string WIN_TITLE = "\u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0";
    static readonly string CHIP_TEXT = "\u5BFC\u51FA\u4E3A\u8868\u683C";
    static readonly string DOCK_FILE = "\u6253\u5F00\u4EA7\u7269\u6240\u5728\u76EE\u5F55";
    static readonly string EXPORT_KW = "\u5BFC\u51FA";

    static AutomationElement GetWin(string title, int waitSec)
    {
        DateTime end = DateTime.Now.AddSeconds(waitSec);
        while (DateTime.Now < end)
        {
            Condition c = new PropertyCondition(AutomationElement.NameProperty, title);
            AutomationElement w = AutomationElement.RootElement.FindFirst(TreeScope.Children, c);
            if (w != null) return w;
            Thread.Sleep(300);
        }
        return null;
    }

    static List<AutomationElement> FindAll(AutomationElement root, ControlType t)
    {
        var list = new List<AutomationElement>();
        Condition c = new PropertyCondition(AutomationElement.ControlTypeProperty, t);
        AutomationElementCollection col = root.FindAll(TreeScope.Descendants, c);
        foreach (AutomationElement e in col) list.Add(e);
        return list;
    }

    static List<string> GetTexts(AutomationElement root)
    {
        var outList = new List<string>();
        foreach (AutomationElement e in FindAll(root, ControlType.Text))
        {
            try
            {
                object n = e.GetCurrentPropertyValue(AutomationElement.NameProperty);
                if (n != null) outList.Add(n.ToString());
            }
            catch { }
        }
        return outList;
    }

    static List<string> GetEdits(AutomationElement root)
    {
        var outList = new List<string>();
        foreach (AutomationElement e in FindAll(root, ControlType.Edit))
        {
            try
            {
                object n = e.GetCurrentPropertyValue(AutomationElement.NameProperty);
                if (n != null) outList.Add(n.ToString());
            }
            catch { }
        }
        return outList;
    }

    static string J(string s)
    {
        if (s == null) return "null";
        var sb = new StringBuilder("\"");
        foreach (char ch in s)
        {
            switch (ch)
            {
                case '"': sb.Append("\\\""); break;
                case '\\': sb.Append("\\\\"); break;
                case '\n': sb.Append("\\n"); break;
                case '\r': sb.Append("\\r"); break;
                case '\t': sb.Append("\\t"); break;
                default:
                    if (ch < 0x20) sb.Append("\\u" + ((int)ch).ToString("x4"));
                    else sb.Append(ch);
                    break;
            }
        }
        sb.Append("\"");
        return sb.ToString();
    }

    static string JArr(List<string> xs)
    {
        var sb = new StringBuilder("[");
        for (int i = 0; i < xs.Count; i++)
        {
            if (i > 0) sb.Append(",");
            sb.Append(J(xs[i]));
        }
        sb.Append("]");
        return sb.ToString();
    }

    static List<string> Diff(List<string> after, List<string> before)
    {
        var b = new HashSet<string>(before);
        var d = new List<string>();
        foreach (string s in after) if (!b.Contains(s)) d.Add(s);
        return d;
    }

    static bool Has(List<string> xs, string needle)
    {
        foreach (string s in xs) if (s.IndexOf(needle) >= 0) return true;
        return false;
    }

    static AutomationElement CodeEditor(AutomationElement w)
    {
        foreach (AutomationElement e in FindAll(w, ControlType.Edit))
        {
            try
            {
                object aid = e.GetCurrentPropertyValue(AutomationElement.AutomationIdProperty);
                if (aid != null && aid.ToString() == "code") return e;
            }
            catch { }
        }
        return null;
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetCursorPos(int x, int y);

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);

    const uint MOUSEEVENTF_LEFTDOWN = 0x0002;
    const uint MOUSEEVENTF_LEFTUP = 0x0004;

    // A real click is required: UIA SetFocus on the WebView2 editor does not always hand
    // keyboard focus to the renderer, which makes SendWait key chords silently no-op.
    static bool FocusByClick(AutomationElement e)
    {
        if (e == null) return false;
        try
        {
            var r = e.Current.BoundingRectangle;
            if (r.IsEmpty || r.Width <= 0 || r.Height <= 0) return false;
            int x = (int)(r.Left + r.Width / 2.0);
            int y = (int)(r.Top + Math.Min(40.0, r.Height / 2.0));
            SetCursorPos(x, y);
            Thread.Sleep(120);
            mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, UIntPtr.Zero);
            Thread.Sleep(60);
            mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, UIntPtr.Zero);
            Thread.Sleep(250);
            try { e.SetFocus(); } catch { }
            return true;
        }
        catch { return false; }
    }

    static double LeftOf(AutomationElement e)
    {
        if (e == null) return -1;
        try { return e.Current.BoundingRectangle.Left; } catch { return -1; }
    }

    [STAThread]
    static void Main(string[] args)
    {
        var o = new StringBuilder();
        Console.OutputEncoding = Encoding.UTF8;
        string title = WIN_TITLE;
        int wait = 30;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--win-title" && i + 1 < args.Length) title = args[i + 1];
            if (args[i] == "--wait" && i + 1 < args.Length) int.TryParse(args[i + 1], out wait);
        }

        AutomationElement w = GetWin(title, wait);
        if (w == null) { Console.Write("{\"stage\":\"no-window\"}"); return; }
        try { w.SetFocus(); } catch { }
        Thread.Sleep(700);

        List<string> t0 = GetTexts(w);

        // ---- Ctrl+Shift+P : command palette ----
        System.Windows.Forms.SendKeys.SendWait("^+p");
        Thread.Sleep(1100);
        List<string> t1 = GetTexts(w);
        List<string> e1 = GetEdits(w);
        List<string> added1 = Diff(t1, t0);
        bool paletteShown = Has(t1, PALETTE_HINT) || added1.Count >= 10;
        string paletteInput = "";
        foreach (string s in e1) if (s.IndexOf("paletteInput") >= 0) paletteInput = s;

        // type a keyword into the palette, then count newly shown items containing it
        System.Windows.Forms.SendKeys.SendWait(EXPORT_KW);
        Thread.Sleep(900);
        List<string> tq = GetTexts(w);
        int paletteItems = 0;
        foreach (string s in Diff(tq, t1)) if (s.IndexOf(EXPORT_KW) >= 0) paletteItems++;

        System.Windows.Forms.SendKeys.SendWait("{ESC}");
        Thread.Sleep(600);
        List<string> t2 = GetTexts(w);
        bool paletteClosed = !Has(t2, PALETTE_HINT);

        // ---- focus the editor before key bindings that must not be swallowed by inputs ----
        AutomationElement code = CodeEditor(w);
        FocusByClick(code);
        Thread.Sleep(400);
        int btnsBefore = FindAll(w, ControlType.Button).Count;

        // ---- Ctrl+J : agent panel (view.agent) ----
        System.Windows.Forms.SendKeys.SendWait("^j");
        Thread.Sleep(1200);
        int btnsAgent = FindAll(w, ControlType.Button).Count;
        bool chipVisible = false;
        foreach (AutomationElement e in FindAll(w, ControlType.Button))
        {
            try
            {
                object n = e.GetCurrentPropertyValue(AutomationElement.NameProperty);
                if (n != null && n.ToString() == CHIP_TEXT) chipVisible = true;
            }
            catch { }
        }

        // ---- Ctrl+` : collapse / restore the output dock ----
        bool dockFileBefore = Has(GetTexts(w), DOCK_FILE);
        System.Windows.Forms.SendKeys.SendWait("^`");
        Thread.Sleep(900);
        bool dockFileAfter = Has(GetTexts(w), DOCK_FILE);
        System.Windows.Forms.SendKeys.SendWait("^`");
        Thread.Sleep(700);

        // ---- Ctrl+B : show / hide sidebar (view.sidebar), measured by editor left edge ----
        code = CodeEditor(w);
        FocusByClick(code);
        Thread.Sleep(400);
        List<string> ts0 = GetTexts(w);
        double codeLeft0 = LeftOf(code);
        System.Windows.Forms.SendKeys.SendWait("^b");
        Thread.Sleep(900);
        List<string> ts1 = GetTexts(w);
        double codeLeft1 = LeftOf(CodeEditor(w));
        System.Windows.Forms.SendKeys.SendWait("^b");
        Thread.Sleep(900);
        List<string> ts2 = GetTexts(w);
        double codeLeft2 = LeftOf(CodeEditor(w));

        HashSet<string> s1 = new HashSet<string>(ts1);
        HashSet<string> s2 = new HashSet<string>(ts2);
        int hideVanish = 0;
        int showBack = 0;
        foreach (string x in ts0)
        {
            if (!s1.Contains(x)) hideVanish++;
            if (s2.Contains(x)) showBack++;
        }

        o.Append("{");
        o.Append("\"stage\":\"done\"");
        o.Append(",\"paletteShown\":" + (paletteShown ? "true" : "false"));
        o.Append(",\"paletteInput\":\"" + (paletteInput == "" ? "none" : "found") + "\"");
        o.Append(",\"paletteItemsForExport\":" + paletteItems.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"paletteClosedOnEsc\":" + (paletteClosed ? "true" : "false"));
        o.Append(",\"btnsBefore\":" + btnsBefore.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"btnsAfterCtrlJ\":" + btnsAgent.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"chipVisibleAfterCtrlJ\":" + (chipVisible ? "true" : "false"));
        o.Append(",\"dockFileBtnBefore\":" + (dockFileBefore ? "true" : "false"));
        o.Append(",\"dockFileBtnAfterCollapse\":" + (dockFileAfter ? "true" : "false"));
        o.Append(",\"sideTexts\":" + ts0.Count.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"sideVanishOnCtrlB\":" + hideVanish.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"sideRestoreOnCtrlB\":" + showBack.ToString(CultureInfo.InvariantCulture));
        o.Append(",\"codeLeftBefore\":" + codeLeft0.ToString("0.#", CultureInfo.InvariantCulture));
        o.Append(",\"codeLeftHidden\":" + codeLeft1.ToString("0.#", CultureInfo.InvariantCulture));
        o.Append(",\"codeLeftRestored\":" + codeLeft2.ToString("0.#", CultureInfo.InvariantCulture));
        o.Append(",\"addedTexts\":" + JArr(added1));
        o.Append("}");
        Console.Write(o.ToString());
    }
}
