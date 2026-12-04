// 2.0 界面层键盘驱动端到端探针：Ctrl+N → 粘贴 → Ctrl+Enter 运行 → 校验输出
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

class KbdProbe
{
    [STAThread]
    static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        string title = "老孟中文编程 · ZHC 控制台";
        int wait = 45;
        string code = "输出 5050";
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--win-title" && i + 1 < args.Length) title = args[++i];
            else if (args[i] == "--wait" && i + 1 < args.Length) int.TryParse(args[++i], out wait);
        }

        AutomationElement w = null;
        var cond = new PropertyCondition(AutomationElement.NameProperty, title);
        for (int i = 0; i < wait; i++)
        {
            w = AutomationElement.RootElement.FindFirst(TreeScope.Children, cond);
            if (w != null) break;
            Thread.Sleep(1000);
        }
        if (w == null) { Console.WriteLine("{\"error\":\"window-not-found\"}"); return 2; }

        try
        {
            IntPtr h = new IntPtr(w.Current.NativeWindowHandle);
            Native.SetForegroundWindow(h);
            Thread.Sleep(600);
        }
        catch { }

        // 1) Ctrl+N：新建文档并把焦点交给编辑器
        SendKeys.SendWait("^n");
        Thread.Sleep(900);

        // 2) 粘贴代码
        try { Clipboard.SetText(code); } catch { }
        SendKeys.SendWait("^v");
        Thread.Sleep(1200);

        AutomationElement cEl = ById(w, "code");
        string codeLen = cEl == null ? "no-code" : TextOf(cEl).Length.ToString(CultureInfo.InvariantCulture);
        string codeHead = cEl == null ? "" : Shorten(TextOf(cEl), 60);

        // 3) 走命令面板执行「编译并运行」（与 Ctrl+Enter 同一条 run.run 命令）
        SendKeys.SendWait("^+p");
        Thread.Sleep(700);
        try { Clipboard.SetText("编译并运行"); } catch { }
        SendKeys.SendWait("^v");
        Thread.Sleep(700);
        SendKeys.SendWait("{ENTER}");
        Thread.Sleep(600);
        SendKeys.SendWait("^{ENTER}");
        string outText = WaitOut(w, "5050", 100);
        bool has5050 = outText != null && outText.IndexOf("5050") >= 0;
        bool exit0 = outText != null && (outText.IndexOf("退出码 0") >= 0 || outText.IndexOf("退出码: 0") >= 0);

        var o = new StringBuilder("{");
        o.Append("\"stage\":\"done\"");
        o.Append(",\"codeLen\":" + J(codeLen));
        o.Append(",\"codeHead\":" + J(codeHead));
        o.Append(",\"has5050\":" + (has5050 ? "true" : "false"));
        o.Append(",\"exit0\":" + (exit0 ? "true" : "false"));
        o.Append(",\"out\":" + J(Shorten(outText, 900)));
        o.Append("}");
        Console.WriteLine(o.ToString());
        return 0;
    }

    static string Shorten(string s, int n)
    {
        if (string.IsNullOrEmpty(s)) return "";
        s = s.Replace("\r", "").Replace("\n", " ");
        return s.Length <= n ? s : s.Substring(0, n);
    }

    static string J(string s)
    {
        if (s == null) return "null";
        var b = new StringBuilder("\"");
        foreach (char ch in s)
        {
            switch (ch)
            {
                case '"': b.Append("\\\""); break;
                case '\\': b.Append("\\\\"); break;
                case '\n': b.Append("\\n"); break;
                case '\r': b.Append("\\r"); break;
                case '\t': b.Append("\\t"); break;
                default:
                    if (ch < 0x20) b.Append("\\u" + ((int)ch).ToString("x4"));
                    else b.Append(ch);
                    break;
            }
        }
        return b.Append("\"").ToString();
    }

    static string Prop(AutomationElement e, AutomationProperty p)
    {
        try { object v = e.GetCurrentPropertyValue(p); return v == null ? "" : v.ToString(); }
        catch { return ""; }
    }

    static AutomationElement ById(AutomationElement w, string id)
    {
        try
        {
            return w.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.AutomationIdProperty, id));
        }
        catch { return null; }
    }

    static string TextOf(AutomationElement e)
    {
        if (e == null) return "";
        try
        {
            object pat;
            if (e.TryGetCurrentPattern(TextPattern.Pattern, out pat))
            {
                string t = ((TextPattern)pat).DocumentRange.GetText(-1);
                if (!string.IsNullOrEmpty(t)) return t;
            }
        }
        catch { }
        return Prop(e, AutomationElement.NameProperty);
    }

    static string TextDeep(AutomationElement e)
    {
        if (e == null) return "";
        var sb = new StringBuilder();
        try
        {
            AutomationElementCollection kids = e.FindAll(TreeScope.Descendants,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Text));
            foreach (AutomationElement k in kids) sb.Append(Prop(k, AutomationElement.NameProperty));
        }
        catch { }
        return sb.ToString();
    }

    static string OutText(AutomationElement w)
    {
        AutomationElement o = ById(w, "out");
        if (o == null)
            o = w.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.NameProperty, "输出内容"));
        string t = TextOf(o);
        if (t == null || t == "输出内容" || t.Length < 4)
        {
            string d = TextDeep(o);
            if (d.Length > t.Length) t = d;
        }
        return t;
    }

    static string WaitOut(AutomationElement w, string target, int seconds)
    {
        string last = "";
        for (int i = 0; i < seconds * 2; i++)
        {
            last = OutText(w);
            if (last.IndexOf(target) >= 0) return last;
            Thread.Sleep(500);
        }
        return last;
    }

    static class Native
    {
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        public static extern bool SetForegroundWindow(IntPtr h);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        public static extern bool ShowWindow(IntPtr h, int cmd);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        public static extern bool SetProcessDPIAware();
    }
}
