// uia_probe.cs —— 桌面壳 GUI 门禁的 UIA 采集探针（C# 5 / .NET Framework）
// 目的：替代 PowerShell 版采集器。本机 PowerShell 冷启动已退化到 ~100s（沙箱反复拦截
//       __PSScriptPolicyTest_* 临时文件），而编译好的本探针启动为毫秒级。
// 判据与 PS 版逐条等价：右半屏 + header(y>top+60) + 面积最大 Text，排除 len<=4 且 h<=24 的小标签。
// 源码保持纯 ASCII，中文一律用 \uXXXX 转义，避免 csc 按 ANSI 代码页误读。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Automation;

class UiaProbe
{
    static readonly Condition TRUE = Condition.TrueCondition;

    const string BTN = "ControlType.Button";
    const string TXT = "ControlType.Text";

    static string T(string escapes) { return escapes; }

    static AutomationElement GetWin(string title)
    {
        PropertyCondition c = new PropertyCondition(AutomationElement.NameProperty, title);
        for (int i = 0; i < 120; i++)
        {
            AutomationElement w = AutomationElement.RootElement.FindFirst(TreeScope.Children, c);
            if (w != null) return w;
            Thread.Sleep(500);
        }
        return null;
    }

    static AutomationElementCollection GetAll(AutomationElement w)
    {
        return w.FindAll(TreeScope.Descendants, TRUE);
    }

    static List<string> GetButtons(AutomationElement w)
    {
        List<string> r = new List<string>();
        foreach (AutomationElement e in GetAll(w))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName == BTN) r.Add(e.Current.Name);
            }
            catch { }
        }
        return r;
    }

    static bool WaitTree(AutomationElement w, int expect, int sec)
    {
        DateTime t0 = DateTime.Now;
        while ((DateTime.Now - t0).TotalSeconds < sec)
        {
            try { string dummy = w.Current.Name; }
            catch { return false; }
            if (GetButtons(w).Count >= expect) return true;
            Thread.Sleep(500);
        }
        return false;
    }

    static bool ClickBtn(AutomationElement w, string name)
    {
        foreach (AutomationElement e in GetAll(w))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName == BTN && e.Current.Name == name)
                {
                    InvokePattern p = (InvokePattern)e.GetCurrentPattern(InvokePattern.Pattern);
                    p.Invoke();
                    return true;
                }
            }
            catch { }
        }
        return false;
    }

    static string GetOutText(AutomationElement w)
    {
        System.Windows.Rect wr = w.Current.BoundingRectangle;
        double midX = wr.Left + wr.Width * 0.5;
        double topY = wr.Top + 60;
        string best = "";
        double bestArea = 0;
        foreach (AutomationElement e in GetAll(w))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName != TXT) continue;
                string nm = e.Current.Name;
                System.Windows.Rect r = e.Current.BoundingRectangle;
                if (r.Width <= 0 || r.Height <= 0) continue;
                if (r.Left < midX || r.Top < topY) continue;
                if (nm.Length <= 4 && r.Height <= 24) continue;
                double area = r.Width * r.Height;
                if (area > bestArea) { bestArea = area; best = nm; }
            }
            catch { }
        }
        return best;
    }

    static List<string> GetEnvLines(AutomationElement w)
    {
        List<string> r = new List<string>();
        string p1 = "zhc.py\uFF1A";
        string p2 = "python\uFF1A";
        foreach (AutomationElement e in GetAll(w))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName != TXT) continue;
                string nm = e.Current.Name;
                if (string.IsNullOrEmpty(nm)) continue;
                if (nm.StartsWith(p1) || nm.StartsWith(p2)) r.Add(nm);
            }
            catch { }
        }
        return r;
    }

    static string WaitOutText(AutomationElement w, string needle, int sec)
    {
        DateTime t0 = DateTime.Now;
        while ((DateTime.Now - t0).TotalSeconds < sec)
        {
            string t = "";
            try { t = GetOutText(w); }
            catch { }
            if (t != null && t.Length > 0 && t.IndexOf(needle, StringComparison.Ordinal) >= 0) return t;
            Thread.Sleep(400);
        }
        return "";
    }

    static string J(string s)
    {
        if (s == null) return "\"\"";
        StringBuilder b = new StringBuilder();
        b.Append('"');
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
                    if (ch < 32) b.Append("\\u").Append(((int)ch).ToString("x4"));
                    else b.Append(ch);
                    break;
            }
        }
        b.Append('"');
        return b.ToString();
    }

    static string JArr(List<string> a)
    {
        if (a == null) return "[]";
        StringBuilder b = new StringBuilder("[");
        for (int i = 0; i < a.Count; i++)
        {
            if (i > 0) b.Append(',');
            b.Append(J(a[i]));
        }
        b.Append(']');
        return b.ToString();
    }

    static string B(bool v) { return v ? "true" : "false"; }

    static void Main(string[] args)
    {
        // \u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0  == 老孟中文编程 · ZHC 控制台
        string title = "\u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0";
        int wait = 60;
        for (int i = 0; i + 1 < args.Length; i++)
        {
            if (args[i] == "--win-title") title = args[i + 1];
            else if (args[i] == "--wait") int.TryParse(args[i + 1], NumberStyles.Integer, CultureInfo.InvariantCulture, out wait);
        }

        StringBuilder o = new StringBuilder();
        StreamWriter sw = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false));
        try
        {
            AutomationElement w = GetWin(title);
            if (w == null) { sw.Write("{\"stage\":\"no-window\"}"); sw.Flush(); return; }

            string winTitle = "";
            try { winTitle = w.Current.Name; } catch { }
            bool tree = false;
            try { tree = WaitTree(w, 4, 25); } catch { }

            List<string> bs = new List<string>();
            try { bs = GetButtons(w); } catch { }
            List<string> env = new List<string>();
            try { env = GetEnvLines(w); } catch { }
            string outStart = "";
            try { outStart = GetOutText(w); } catch { }

            bool runOk = false;
            try { runOk = ClickBtn(w, "\u7F16\u8BD1\u5E76\u8FD0\u884C"); } catch { }   // 编译并运行
            string runOut = "";
            try { runOut = WaitOutText(w, "\u4E4B\u548C", wait); } catch { }              // 之和

            bool clearOk = false;
            try { clearOk = ClickBtn(w, "\u6E05\u7A7A"); } catch { }                     // 清空
            Thread.Sleep(600);
            string clearOut = "";
            try { clearOut = GetOutText(w); } catch { }

            bool diagOk = false;
            try { diagOk = ClickBtn(w, "\u8BCA\u65AD"); } catch { }                      // 诊断
            string diagOut = "";
            try { diagOut = WaitOutText(w, "\"ok\"", wait); } catch { }

            bool openOk = false;
            List<string> panel = new List<string>();
            bool cancelOk = false;
            List<string> closed = new List<string>();
            try
            {
                openOk = ClickBtn(w, "\u6253\u5F00");                                    // open
                DateTime tp = DateTime.Now;
                while ((DateTime.Now - tp).TotalSeconds < 8)
                {
                    panel = GetButtons(w);
                    if (panel.Contains("\u53D6\u6D88") && panel.Contains("\u4E0A\u7EA7")) break;  // cancel / up
                    Thread.Sleep(400);
                }
                panel = GetButtons(w);
                cancelOk = ClickBtn(w, "\u53D6\u6D88");                                  // cancel
                DateTime tc = DateTime.Now;
                while ((DateTime.Now - tc).TotalSeconds < 10)
                {
                    closed = GetButtons(w);
                    if (closed.Count >= 4 && !closed.Contains("\u53D6\u6D88") && !closed.Contains("\u4E0A\u7EA7")) break;
                    Thread.Sleep(400);
                }
                closed = GetButtons(w);
            }
            catch (Exception) { }

            bool saveOk = false;
            List<string> savePanel = new List<string>();
            bool saveCancelOk = false;
            List<string> saveClosed = new List<string>();
            try
            {
                if (ClickBtn(w, "\u53E6\u5B58\u4E3A"))                                 // save-as
                {
                    DateTime ts = DateTime.Now;
                    while ((DateTime.Now - ts).TotalSeconds < 8)
                    {
                        savePanel = GetButtons(w);
                        if (savePanel.Contains("\u4FDD\u5B58") && savePanel.Contains("\u53D6\u6D88")) break;   // save / cancel
                        Thread.Sleep(400);
                    }
                    savePanel = GetButtons(w);
                    saveOk = savePanel.Contains("\u4FDD\u5B58");
                    saveCancelOk = ClickBtn(w, "\u53D6\u6D88");                         // cancel
                    DateTime tsc = DateTime.Now;
                    while ((DateTime.Now - tsc).TotalSeconds < 10)
                    {
                        saveClosed = GetButtons(w);
                        if (saveClosed.Count >= 4 && !saveClosed.Contains("\u4FDD\u5B58") && !saveClosed.Contains("\u53D6\u6D88")) break;
                        Thread.Sleep(400);
                    }
                    saveClosed = GetButtons(w);
                }
            }
            catch (Exception) { }

            o.Append("{");
            o.Append("\"winTitle\":" + J(winTitle));
            o.Append(",\"treeReady\":" + B(tree));
            o.Append(",\"buttons\":" + JArr(bs));
            o.Append(",\"envLines\":" + JArr(env));
            o.Append(",\"outStart\":" + J(outStart));
            o.Append(",\"runOk\":" + B(runOk));
            o.Append(",\"runOut\":" + J(runOut));
            o.Append(",\"clearOk\":" + B(clearOk));
            o.Append(",\"clearOut\":" + J(clearOut));
            o.Append(",\"diagOk\":" + B(diagOk));
            o.Append(",\"diagOut\":" + J(diagOut));
            o.Append(",\"openOk\":" + B(openOk));
            o.Append(",\"panelButtons\":" + JArr(panel));
            o.Append(",\"cancelOk\":" + B(cancelOk));
            o.Append(",\"closedButtons\":" + JArr(closed));
            o.Append(",\"saveOk\":" + B(saveOk));
            o.Append(",\"savePanelButtons\":" + JArr(savePanel));
            o.Append(",\"saveCancelOk\":" + B(saveCancelOk));
            o.Append(",\"saveClosedButtons\":" + JArr(saveClosed));
            o.Append("}");
            sw.Write(o.ToString());
        }
        catch (Exception ex)
        {
            sw.Write("{\"stage\":" + J("exception: " + ex.GetType().Name + ": " + ex.Message) + "}");
        }
        sw.Flush();
    }
}
