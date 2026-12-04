// 2.0 界面层键盘驱动端到端探针：Ctrl+N → 粘贴 → Ctrl+Enter 运行 → 校验输出
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

class CeProbe
{
    const byte VK_CONTROL = 0x11;
    const byte VK_RETURN = 0x0D;
    const byte VK_SHIFT = 0x10;
    const byte VK_B = 0x42;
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
            Thread.Sleep(1800);   // 等 WebView 完成首帧与事件绑定，避免按键丢失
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
        // 粘贴偶发丢失（首帧未就绪）：全选后重贴一次
        if (cEl != null && TextOf(cEl).Length < 5)
        {
            try
            {
                cEl.SetFocus(); Thread.Sleep(300);
                SendKeys.SendWait("^a"); Thread.Sleep(300);
                Clipboard.SetText(code); Thread.Sleep(300);
                SendKeys.SendWait("^v"); Thread.Sleep(1500);
            }
            catch { }
        }
        string codeLen = cEl == null ? "no-code" : TextOf(cEl).Length.ToString(CultureInfo.InvariantCulture);
        string codeHead = cEl == null ? "" : Shorten(TextOf(cEl), 60);

        // 3) 编辑器内真实按键 Ctrl+Enter（keybd_event，非 SendKeys）
        Native.Key(VK_CONTROL, false); Thread.Sleep(60);
        Native.Key(VK_RETURN, false); Thread.Sleep(120);
        Native.Key(VK_RETURN, true); Thread.Sleep(60);
        Native.Key(VK_CONTROL, true);
        string outText = WaitOut(w, "5050", 100);
        bool has5050 = outText != null && outText.IndexOf("5050") >= 0;
        bool exit0 = outText != null && (outText.IndexOf("退出码 0") >= 0 || outText.IndexOf("退出码: 0") >= 0);

        // 4) 清空输出：优先直点 id=btnClearOut 的按钮（命令面板路径偶发不生效），失败退回命令面板
        string outClear = null;
        bool clearOk = false;
        AutomationElement clrBtn = ById(w, "btnClearOut");
        if (clrBtn != null)
        {
            try
            {
                object pat;
                if (clrBtn.TryGetCurrentPattern(InvokePattern.Pattern, out pat))
                {
                    ((InvokePattern)pat).Invoke();
                    outClear = WaitOut(w, "输出已清空", 20);
                    if (outClear == null) outClear = OutText(w);
                    clearOk = outClear != null && outClear.IndexOf("输出已清空") >= 0;
                }
            }
            catch { }
        }
        if (!clearOk)
        {
            SendKeys.SendWait("^+p"); Thread.Sleep(600);
            try { Clipboard.SetText("清空输出"); } catch { }
            SendKeys.SendWait("^v"); Thread.Sleep(600);
            SendKeys.SendWait("{ENTER}"); Thread.Sleep(900);
            outClear = OutText(w);
            clearOk = outClear != null && (outClear.IndexOf("输出已清空") >= 0);
        }

        // 5) 语法诊断：优先直点 id=btnCheckTop（与 E4 直点 btnClearOut 同源）。键盘事件经 keybd_event
        //    送入 WebView 后偶发整段丢失（实测诊断未触发、输出区无任何新头部），故按钮直点为主、快捷键为兜底。
        string outDiag = null;
        AutomationElement chkBtn = ById(w, "btnCheckTop");
        if (chkBtn != null)
        {
            object chkPat;
            if (chkBtn.TryGetCurrentPattern(InvokePattern.Pattern, out chkPat))
            {
                try { ((InvokePattern)chkPat).Invoke(); } catch { }
                outDiag = WaitOut(w, "\"ok\"", 25);
            }
        }
        // 兜底：快捷键（先把焦点还给编辑器：上一步是点按钮，焦点落在按钮上会让快捷键失效）
        if (cEl != null) { try { cEl.SetFocus(); } catch { } Thread.Sleep(250); }
        for (int round = 0; round < 2 && outDiag == null; round++)
        {
            Native.Key(VK_CONTROL, false); Native.Key(VK_SHIFT, false);
            Native.Key(VK_B, false); Thread.Sleep(80); Native.Key(VK_B, true);
            Native.Key(VK_SHIFT, true); Native.Key(VK_CONTROL, true);
            string hit = WaitOut(w, "\"ok\"", 25);
            if (hit != null) outDiag = hit; else Thread.Sleep(300);
        }
        if (outDiag == null) outDiag = WaitOut(w, "语法诊断", 10);
        bool diagOk = outDiag != null && outDiag.IndexOf("语法诊断") >= 0;

        var o = new StringBuilder("{");
        o.Append("\"stage\":\"done\"");
        o.Append(",\"codeLen\":" + J(codeLen));
        o.Append(",\"codeHead\":" + J(codeHead));
        o.Append(",\"has5050\":" + (has5050 ? "true" : "false"));
        o.Append(",\"exit0\":" + (exit0 ? "true" : "false"));
        o.Append(",\"out\":" + J(Shorten(outText, 500)));
        o.Append(",\"clearOk\":" + (clearOk ? "true" : "false"));
        o.Append(",\"outClear\":" + J(Shorten(outClear, 200)));
        o.Append(",\"diagOk\":" + (diagOk ? "true" : "false"));
        o.Append(",\"outDiag\":" + J(Shorten(outDiag, 300)));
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
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);

        public static void Key(byte vk, bool up)
        {
            keybd_event(vk, 0, up ? 0x0002u : 0u, UIntPtr.Zero);
        }
    }
}
