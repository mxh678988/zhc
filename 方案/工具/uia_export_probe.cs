// uia_export_probe.cs -- GUI E2E probe: chip "\u5BFC\u51FA\u4E3A\u8868\u683C" -> agentAsk -> bridge write
// Purpose: locate the break point of the R27 pending item on the REAL window (no CDP available:
//          Tauri passes AdditionalBrowserArguments explicitly, so WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
//          --remote-debugging-port is overridden and never listens).
// Pure ASCII source, Chinese via \uXXXX escapes; output single-line JSON on stdout.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Automation.Text;

class UiaExportProbe
{
    static readonly Condition TRUE = Condition.TrueCondition;

    // | name | age | city | / | --- | --- | --- | / | zhang | 28 | beijing | / | li | 35 | shanghai |
    const string TABLE = "| \u59D3\u540D | \u5E74\u9F84 | \u57CE\u5E02 |\n"
                       + "| --- | --- | --- |\n"
                       + "| \u5F20\u4E09 | 28 | \u5317\u4EAC |\n"
                       + "| \u674E\u56DB | 35 | \u4E0A\u6D77 |";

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

    static AutomationElement GetWin(string title)
    {
        PropertyCondition c = new PropertyCondition(AutomationElement.NameProperty, title);
        for (int i = 0; i < 60; i++)
        {
            AutomationElement w = AutomationElement.RootElement.FindFirst(TreeScope.Children, c);
            if (w != null) return w;
            Thread.Sleep(500);
        }
        return null;
    }

    static List<string> GetButtons(AutomationElement w)
    {
        List<string> r = new List<string>();
        foreach (AutomationElement e in w.FindAll(TreeScope.Descendants, TRUE))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName == "ControlType.Button")
                {
                    string n = e.Current.Name;
                    if (!string.IsNullOrEmpty(n)) r.Add(n);
                }
            }
            catch { }
        }
        return r;
    }

    static List<string> GetTexts(AutomationElement w)
    {
        List<string> r = new List<string>();
        foreach (AutomationElement e in w.FindAll(TreeScope.Descendants, TRUE))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName == "ControlType.Text")
                {
                    string n = e.Current.Name;
                    if (!string.IsNullOrEmpty(n)) r.Add(n);
                }
            }
            catch { }
        }
        return r;
    }

    static bool ClickBtn(AutomationElement w, string name)
    {
        foreach (AutomationElement e in w.FindAll(TreeScope.Descendants, TRUE))
        {
            try
            {
                if (e.Current.ControlType.ProgrammaticName == "ControlType.Button" && e.Current.Name == name)
                {
                    object p;
                    if (e.TryGetCurrentPattern(InvokePattern.Pattern, out p))
                    {
                        ((InvokePattern)p).Invoke();
                        return true;
                    }
                }
            }
            catch { }
        }
        return false;
    }

    static string Hit(List<string> texts)
    {
        // keywords: "\u5DF2\u901A\u8FC7\u672C\u673A\u6865\u5BFC\u51FA" (written), "\u7A7A\u7684" (empty), "\u5931\u8D25" (failed), "\u672A\u627E\u5230" (not found)
        string[] keys = new string[] { "\u5DF2\u901A\u8FC7\u672C\u673A\u6865\u5BFC\u51FA", "\u7A7A\u7684", "\u5931\u8D25", "\u672A\u627E\u5230" };
        for (int i = 0; i < texts.Count; i++)
            for (int k = 0; k < keys.Length; k++)
                if (texts[i].IndexOf(keys[k], StringComparison.Ordinal) >= 0) return texts[i];
        return "";
    }

    static void Main(string[] args)
    {
        // window title default: "\u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0"
        string title = "\u8001\u5B5F\u4E2D\u6587\u7F16\u7A0B \u00B7 ZHC \u63A7\u5236\u53F0";
        int wait = 45;
        for (int i = 0; i + 1 < args.Length; i++)
        {
            if (args[i] == "--win-title") title = args[i + 1];
            else if (args[i] == "--wait") int.TryParse(args[i + 1], NumberStyles.Integer, CultureInfo.InvariantCulture, out wait);
        }

        StringBuilder o = new StringBuilder();
        StreamWriter sw = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false));

        AutomationElement w = GetWin(title);
        if (w == null) { sw.Write("{\"stage\":\"no-window\"}"); sw.Flush(); return; }

        bool codeFound = false, injectOk = false, selOk = false, selViaKeys = false;
        string injectState = "", codeValHead = "";
        int codeLen = 0, moved = 0;
        bool chipFound = false;
        List<string> btns = new List<string>();
        List<string> textsBefore = new List<string>();

        try
        {
            Thread.Sleep(1500);
            btns = GetButtons(w);

            // open the agent panel first: the chips live in #agentChips, which is display:none
            // while the panel is closed, so UIA does not expose them at all.
            // "\u667A\u80FD\u4F53 (Ctrl+J)" == agent panel toggle
            bool panelOpened = false;
            if (!btns.Contains("\u5BFC\u51FA\u4E3A\u8868\u683C"))
            {
                panelOpened = ClickBtn(w, "\u667A\u80FD\u4F53 (Ctrl+J)");
                if (!panelOpened) panelOpened = ClickBtn(w, "\u667A\u80FD\u4F53");
                Thread.Sleep(1200);
                btns = GetButtons(w);
            }
            textsBefore = GetTexts(w);
            chipFound = btns.Contains("\u5BFC\u51FA\u4E3A\u8868\u683C");   // chip text

            PropertyCondition pc = new PropertyCondition(AutomationElement.AutomationIdProperty, "code");
            AutomationElement codeEl = w.FindFirst(TreeScope.Descendants, pc);
            codeFound = codeEl != null;

            if (codeEl != null)
            {
                object vp;
                if (codeEl.TryGetCurrentPattern(ValuePattern.Pattern, out vp))
                {
                    try
                    {
                        ((ValuePattern)vp).SetValue(TABLE);
                        Thread.Sleep(400);
                        string cur = ((ValuePattern)vp).Current.Value;
                        codeLen = cur == null ? 0 : cur.Length;
                        codeValHead = cur == null ? "" : cur.Substring(0, Math.Min(50, cur.Length));
                        injectOk = codeLen > 0;
                        injectState = "setvalue";
                    }
                    catch (Exception ex) { injectState = "setvalue-fail:" + ex.GetType().Name; }
                }
                else injectState = "no-valuepattern";

                // select whole content through TextPattern to emulate a user selection
                object tp;
                if (codeEl.TryGetCurrentPattern(TextPattern.Pattern, out tp))
                {
                    try
                    {
                        TextPattern t = (TextPattern)tp;
                        TextPatternRange all = t.DocumentRange;
                        TextPatternRange r = all.Clone();
                        r.MoveEndpointByRange(TextPatternRangeEndpoint.End, all, TextPatternRangeEndpoint.Start);
                        moved = r.MoveEndpointByUnit(TextPatternRangeEndpoint.End, TextUnit.Character, 200);
                        r.Select();
                        selOk = moved > 0;
                    }
                    catch (Exception ex) { injectState = injectState + "|textpattern-fail:" + ex.GetType().Name; }
                }
                else injectState = injectState + "|no-textpattern";

                // real keyboard selection: UIA TextPattern.Select() does not touch the DOM
                // selectionStart/selectionEnd that selectedText() reads, so Ctrl+A via real
                // key events is the reliable way to emulate a user selection.
                try
                {
                    w.SetFocus();
                    Thread.Sleep(300);
                    codeEl.SetFocus();
                    Thread.Sleep(400);
                    System.Windows.Forms.SendKeys.SendWait("^a");
                    Thread.Sleep(400);
                    selViaKeys = true;
                }
                catch (Exception ex) { injectState = injectState + "|sendkeys-fail:" + ex.GetType().Name; }
            }

            bool clickOk = false;
            if (chipFound)
            {
                clickOk = ClickBtn(w, "\u5BFC\u51FA\u4E3A\u8868\u683C");
            }

            // poll for a matching log line
            string hit = "";
            List<string> texts = textsBefore;
            // 选区可能被面板切换打断：报"要导出的内容是空的"时重新全选并再次点芯片，最多 3 轮
            int attempt = 0;
            while (attempt < 3)
            {
                attempt++;
                DateTime t0 = DateTime.Now;
                while ((DateTime.Now - t0).TotalSeconds < wait)
                {
                    texts = GetTexts(w);
                    hit = Hit(texts);
                    if (hit.Length > 0) break;
                    Thread.Sleep(500);
                }
                if (hit.IndexOf("\u8981\u5BFC\u51FA\u7684\u5185\u5BB9\u662F\u7A7A\u7684") < 0) break;
                hit = "";
                Thread.Sleep(900);
                try
                {
                    w.SetFocus(); Thread.Sleep(300);
                    codeEl.SetFocus(); Thread.Sleep(400);
                    System.Windows.Forms.SendKeys.SendWait("^a"); Thread.Sleep(500);
                    ClickBtn(w, "\u5BFC\u51FA\u4E3A\u8868\u683C");
                }
                catch { }
            }

            // diff of Text node names (what appeared after the click)
            List<string> added = new List<string>();
            for (int i = 0; i < texts.Count; i++)
                if (!textsBefore.Contains(texts[i])) added.Add(texts[i]);
            if (added.Count > 40) added = added.GetRange(0, 40);

            // names that mention export / agent, for the report
            List<string> logLines = new List<string>();
            for (int i = 0; i < texts.Count; i++)
                                            // "\u5BFC\u51FA" export, "\u667A\u80FD\u4F53" agent
                if (texts[i].IndexOf("\u5BFC\u51FA", StringComparison.Ordinal) >= 0
                    || texts[i].IndexOf("\u667A\u80FD\u4F53", StringComparison.Ordinal) >= 0)
                    logLines.Add(texts[i]);
            if (logLines.Count > 25) logLines = logLines.GetRange(logLines.Count - 25, 25);

            o.Append("{");
            o.Append("\"stage\":\"done\"");
            o.Append(",\"panelOpened\":" + B(panelOpened));
            o.Append(",\"chipFound\":" + B(chipFound));
            o.Append(",\"clickOk\":" + B(clickOk));
            o.Append(",\"codeFound\":" + B(codeFound));
            o.Append(",\"injectState\":" + J(injectState));
            o.Append(",\"injectOk\":" + B(injectOk));
            o.Append(",\"codeLen\":" + codeLen.ToString(CultureInfo.InvariantCulture));
            o.Append(",\"codeHead\":" + J(codeValHead));
            o.Append(",\"selOk\":" + B(selOk));
            o.Append(",\"selViaKeys\":" + B(selViaKeys));
            o.Append(",\"moved\":" + moved.ToString(CultureInfo.InvariantCulture));
            o.Append(",\"hit\":" + J(hit));
            o.Append(",\"addedTexts\":" + JArr(added));
            o.Append(",\"logLines\":" + JArr(logLines));
            o.Append(",\"chipCandidates\":" + JArr(btns.GetRange(0, Math.Min(25, btns.Count))));
            o.Append("}");
        }
        catch (Exception ex)
        {
            o.Append("{\"stage\":" + J("exception: " + ex.GetType().Name + ": " + ex.Message) + "}");
        }
        sw.Write(o.ToString());
        sw.Flush();
    }
}
