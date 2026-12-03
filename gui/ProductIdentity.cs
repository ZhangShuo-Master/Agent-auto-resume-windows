using System;
using System.Collections.Generic;
using System.IO;
using System.Web.Script.Serialization;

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
                var manifest = new JavaScriptSerializer().DeserializeObject(File.ReadAllText(file))
                    as Dictionary<string, object>;
                object name;
                return manifest != null && manifest.TryGetValue("name", out name)
                    && string.Equals(name as string, "agent-auto-resume", StringComparison.Ordinal);
            }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
            catch (ArgumentException) { return false; }
            catch (InvalidOperationException) { return false; }
        }
    }
}
