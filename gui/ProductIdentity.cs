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
                byte[] bytes = File.ReadAllBytes(file);
                int offset = 0;
                if (bytes.Length >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF)
                    offset = 3;
                string text = new UTF8Encoding(false, true).GetString(bytes, offset, bytes.Length - offset);
                string name;
                return TryReadTopLevelName(text, out name)
                    && string.Equals(name, "agent-auto-resume", StringComparison.Ordinal);
            }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
            catch (DecoderFallbackException) { return false; }
            catch (ArgumentException) { return false; }
        }

        private static bool TryReadTopLevelName(string text, out string name)
        {
            name = null;
            if (string.IsNullOrEmpty(text)) return false;
            int index = 0;
            SkipSpace(text, ref index);
            bool hasName;
            if (!ReadJsonObject(text, ref index, 0, true, out name, out hasName)) return false;
            SkipSpace(text, ref index);
            return hasName && index == text.Length;
        }

        private static bool ReadJsonObject(string text, ref int index, int depth, bool captureTopName, out string topName, out bool hasName)
        {
            topName = null;
            hasName = false;
            if (depth > 64 || index >= text.Length || text[index] != '{') return false;
            index++;
            SkipSpace(text, ref index);
            if (index < text.Length && text[index] == '}') { index++; return true; }
            while (index < text.Length)
            {
                string key;
                if (!ReadJsonString(text, ref index, out key)) return false;
                SkipSpace(text, ref index);
                if (index >= text.Length || text[index] != ':') return false;
                index++;
                SkipSpace(text, ref index);
                if (captureTopName && key == "name")
                {
                    if (index < text.Length && text[index] == '"')
                    {
                        string val;
                        if (!ReadJsonString(text, ref index, out val)) return false;
                        topName = val;
                        hasName = true;
                    }
                    else
                    {
                        if (!SkipJsonValue(text, ref index, depth + 1)) return false;
                        topName = null;
                        hasName = false;
                    }
                }
                else if (!SkipJsonValue(text, ref index, depth + 1))
                {
                    return false;
                }
                SkipSpace(text, ref index);
                if (index < text.Length && text[index] == ',')
                {
                    index++;
                    SkipSpace(text, ref index);
                    continue;
                }
                if (index < text.Length && text[index] == '}') { index++; return true; }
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
                        int code;
                        if (!TryReadHex4(text, index, out code)) return false;
                        sb.Append((char)code);
                        index += 4;
                        break;
                    default:
                        return false;
                }
            }
            return false;
        }

        private static bool TryReadHex4(string text, int start, out int value)
        {
            value = 0;
            if (start + 4 > text.Length) return false;
            for (int i = 0; i < 4; i++)
            {
                char c = text[start + i];
                int digit;
                if (c >= '0' && c <= '9') digit = c - '0';
                else if (c >= 'a' && c <= 'f') digit = 10 + (c - 'a');
                else if (c >= 'A' && c <= 'F') digit = 10 + (c - 'A');
                else return false;
                value = (value << 4) | digit;
            }
            return true;
        }

        private static bool ReadJsonArray(string text, ref int index, int depth)
        {
            if (depth > 64 || index >= text.Length || text[index] != '[') return false;
            index++;
            SkipSpace(text, ref index);
            if (index < text.Length && text[index] == ']') { index++; return true; }
            while (index < text.Length)
            {
                if (!SkipJsonValue(text, ref index, depth + 1)) return false;
                SkipSpace(text, ref index);
                if (index < text.Length && text[index] == ',')
                {
                    index++;
                    SkipSpace(text, ref index);
                    continue;
                }
                if (index < text.Length && text[index] == ']') { index++; return true; }
                return false;
            }
            return false;
        }

        private static bool ReadJsonNumber(string text, ref int index)
        {
            if (index >= text.Length) return false;
            if (text[index] == '-') index++;
            if (index >= text.Length) return false;
            if (text[index] == '0')
            {
                index++;
            }
            else if (text[index] >= '1' && text[index] <= '9')
            {
                while (index < text.Length && text[index] >= '0' && text[index] <= '9') index++;
            }
            else return false;
            if (index < text.Length && text[index] == '.')
            {
                index++;
                if (index >= text.Length || text[index] < '0' || text[index] > '9') return false;
                while (index < text.Length && text[index] >= '0' && text[index] <= '9') index++;
            }
            if (index < text.Length && (text[index] == 'e' || text[index] == 'E'))
            {
                index++;
                if (index < text.Length && (text[index] == '+' || text[index] == '-')) index++;
                if (index >= text.Length || text[index] < '0' || text[index] > '9') return false;
                while (index < text.Length && text[index] >= '0' && text[index] <= '9') index++;
            }
            return true;
        }

        private static bool MatchLiteral(string text, ref int index, string literal)
        {
            if (index + literal.Length > text.Length) return false;
            for (int i = 0; i < literal.Length; i++)
                if (text[index + i] != literal[i]) return false;
            index += literal.Length;
            return true;
        }

        private static bool SkipJsonValue(string text, ref int index, int depth)
        {
            if (depth > 64 || index >= text.Length) return false;
            char ch = text[index];
            if (ch == '"') { string unused; return ReadJsonString(text, ref index, out unused); }
            if (ch == '{') { string unusedName; bool unusedHas; return ReadJsonObject(text, ref index, depth + 1, false, out unusedName, out unusedHas); }
            if (ch == '[') return ReadJsonArray(text, ref index, depth + 1);
            if (ch == 't') return MatchLiteral(text, ref index, "true");
            if (ch == 'f') return MatchLiteral(text, ref index, "false");
            if (ch == 'n') return MatchLiteral(text, ref index, "null");
            return ReadJsonNumber(text, ref index);
        }
    }
}
