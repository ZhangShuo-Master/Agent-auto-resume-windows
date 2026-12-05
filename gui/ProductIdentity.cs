using System;
using System.IO;
using System.Text;

namespace AgentAutoResume
{
    internal static class ProductIdentity
    {
        internal static bool IsInstalledAt(string home)
        {
            try
            {
                foreach (string folder in new[] { home, Path.Combine(home, "config"), Path.Combine(home, "logs") })
                    if (File.Exists(Path.Combine(folder, ".owned-by-codex-auto-resume"))) return false;
                string file = Path.Combine(home, "app", ".codex-plugin", "plugin.json");
                string text = File.ReadAllText(file, Encoding.UTF8);
                string name;
                return TryReadTopLevelName(text, out name)
                    && string.Equals(name, "agent-auto-resume", StringComparison.Ordinal);
            }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
            catch (ArgumentException) { return false; }
        }

        private static bool TryReadTopLevelName(string text, out string name)
        {
            name = null;
            if (string.IsNullOrEmpty(text)) return false;
            int index = 0;
            if (text[0] == '\uFEFF') index++;
            SkipSpace(text, ref index);
            if (index >= text.Length || text[index] != '{') return false;
            index++;
            SkipSpace(text, ref index);
            if (index < text.Length && text[index] == '}') return false;
            while (index < text.Length)
            {
                string key;
                if (!ReadJsonString(text, ref index, out key)) return false;
                SkipSpace(text, ref index);
                if (index >= text.Length || text[index] != ':') return false;
                index++;
                SkipSpace(text, ref index);
                if (key == "name")
                {
                    if (index < text.Length && text[index] == '"')
                        return ReadJsonString(text, ref index, out name);
                    return false;
                }
                if (!SkipJsonValue(text, ref index)) return false;
                SkipSpace(text, ref index);
                if (index < text.Length && text[index] == ',')
                {
                    index++;
                    SkipSpace(text, ref index);
                    continue;
                }
                if (index < text.Length && text[index] == '}') return false;
                return false;
            }
            return false;
        }

        private static void SkipSpace(string text, ref int index)
        {
            while (index < text.Length && (text[index] == ' ' || text[index] == '\t' || text[index] == '\r' || text[index] == '\n'))
                index++;
        }

        private static bool ReadJsonString(string text, ref int index, out string value)
        {
            value = null;
            if (index >= text.Length || text[index] != '"') return false;
            index++;
            var sb = new StringBuilder();
            while (index < text.Length)
            {
                char ch = text[index++];
                if (ch == '"') { value = sb.ToString(); return true; }
                if (ch < ' ') return false;
                if (ch != '\\') { sb.Append(ch); continue; }
                if (index >= text.Length) return false;
                char esc = text[index++];
                switch (esc)
                {
                    case '"': sb.Append('"'); break;
                    case '\\': sb.Append('\\'); break;
                    case '/': sb.Append('/'); break;
                    case 'b': sb.Append('\b'); break;
                    case 'f': sb.Append('\f'); break;
                    case 'n': sb.Append('\n'); break;
                    case 'r': sb.Append('\r'); break;
                    case 't': sb.Append('\t'); break;
                    case 'u':
                        if (index + 4 > text.Length) return false;
                        int code;
                        if (!int.TryParse(text.Substring(index, 4), System.Globalization.NumberStyles.HexNumber,
                                          System.Globalization.CultureInfo.InvariantCulture, out code))
                            return false;
                        sb.Append((char)code);
                        index += 4;
                        break;
                    default:
                        return false;
                }
            }
            return false;
        }

        private static bool SkipJsonValue(string text, ref int index)
        {
            if (index >= text.Length) return false;
            char ch = text[index];
            if (ch == '"') { string unused; return ReadJsonString(text, ref index, out unused); }
            if (ch == '{' || ch == '[')
            {
                char open = ch, close = ch == '{' ? '}' : ']';
                int depth = 1;
                index++;
                while (index < text.Length && depth > 0)
                {
                    char cur = text[index];
                    if (cur == '"') { string unused; if (!ReadJsonString(text, ref index, out unused)) return false; continue; }
                    if (cur == open) depth++;
                    else if (cur == close) depth--;
                    index++;
                }
                return depth == 0;
            }
            while (index < text.Length && text[index] != ',' && text[index] != '}' && text[index] != ']'
                   && text[index] != ' ' && text[index] != '\t' && text[index] != '\r' && text[index] != '\n')
                index++;
            return true;
        }
    }
}
