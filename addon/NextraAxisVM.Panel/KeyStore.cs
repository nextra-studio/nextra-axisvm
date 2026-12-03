using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// The person's own AI keys (bring your own key) for the panel's voice input and the decision-API assistant.
    /// Ported from NextraRhinoGh (src/Nextra.Host/KeyStore.cs + WindowsSecrets.cs) for net48.
    /// Each key is encrypted with DPAPI for the current Windows user and kept in %LOCALAPPDATA%\NextraAxisVM\secrets.json.
    /// A key never goes to the settings file, memory, logs, the engine, the MCP server or the page: only AiProxy reads it,
    /// to add it to the one request it forwards. The page only ever sees the last 4 characters (Hint).
    /// </summary>
    internal static class KeyStore
    {
        public static readonly string[] Providers = { "openai", "gemini", "jev", "anthropic" };

        public static string Label(string p)
        {
            return p == "openai" ? "OpenAI" : p == "gemini" ? "Gemini" : p == "jev" ? "Jev" : p == "anthropic" ? "Claude (Anthropic)" : p;
        }

        static string Name(string provider) { return "ai-key-" + provider; }

        public static bool Has(string provider) { return !string.IsNullOrEmpty(Get(provider)); }

        /// <summary>The last 4 characters, for "saved: …abcd" (never more).</summary>
        public static string Hint(string provider)
        {
            var k = Get(provider);
            return string.IsNullOrEmpty(k) ? null : "…" + (k.Length > 4 ? k.Substring(k.Length - 4) : "");
        }

        internal static string Get(string provider)
        {
            if (!Providers.Contains(provider)) return null;
            try { return Secrets.Read(Name(provider)); } catch { return null; }
        }

        public static void Set(string provider, string key)
        {
            if (!Providers.Contains(provider)) throw new ArgumentException("unknown provider " + provider);
            key = (key ?? "").Trim();
            if (key.Length == 0) { Secrets.Delete(Name(provider)); return; }
            if (key.Length < 20 || key.Length > 400 || key.Any(c => !(char.IsLetterOrDigit(c) || c == '_' || c == '-' || c == '.')))
                throw new ArgumentException("this does not look like an API key (20-400 letters, digits, _ - .)");
            Secrets.Write(Name(provider), key);
        }

        public static void Clear(string provider) { try { Secrets.Delete(Name(provider)); } catch { } }

        /// <summary>The providers with a key, in the order of Providers.</summary>
        public static string[] Saved() { return Providers.Where(Has).ToArray(); }

        public static Dictionary<string, object> Hints()
        {
            var o = new Dictionary<string, object>();
            foreach (var p in Providers) o[p] = Hint(p);
            return o;
        }
    }

    /// <summary>
    /// Windows secret store for KeyStore: DPAPI for the current Windows user (CryptProtectData, as browsers use for saved
    /// passwords), its own entropy (not NextraRhinoGh's), in secrets.json. Only this Windows account can decrypt it.
    /// P/Invoke instead of the ProtectedData assembly: nothing extra to ship.
    /// </summary>
    internal static class Secrets
    {
        internal static string FilePath = Path.Combine(EngineWorker.LocalDir, "secrets.json");   // settable for the test harness
        static readonly byte[] Entropy = Encoding.UTF8.GetBytes("NextraAxisVM.ai-keys.v1");
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        static readonly object Gate = new object();

        public static string Read(string name)
        {
            lock (Gate)
            {
                object b64;
                if (!Load().TryGetValue(name, out b64) || string.IsNullOrEmpty(b64 as string)) return null;
                return Encoding.UTF8.GetString(Run(Convert.FromBase64String((string)b64), false));
            }
        }

        public static void Write(string name, string value)
        {
            lock (Gate)
            {
                var o = Load();
                o[name] = Convert.ToBase64String(Run(Encoding.UTF8.GetBytes(value), true));
                Save(o);
            }
        }

        public static void Delete(string name)
        {
            lock (Gate)
            {
                var o = Load();
                if (o.Remove(name)) Save(o);
            }
        }

        static Dictionary<string, object> Load()
        {
            try { if (File.Exists(FilePath)) return Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(FilePath)) ?? new Dictionary<string, object>(); }
            catch { }
            return new Dictionary<string, object>();
        }

        static void Save(Dictionary<string, object> o)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(FilePath));
            var tmp = FilePath + ".tmp";
            File.WriteAllText(tmp, Json.Serialize(o));
            File.Copy(tmp, FilePath, true);
            File.Delete(tmp);
        }

        [StructLayout(LayoutKind.Sequential)]
        struct Blob { public int Size; public IntPtr Data; }

        [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool CryptProtectData(ref Blob dataIn, string description, ref Blob entropy, IntPtr reserved, IntPtr prompt, int flags, ref Blob dataOut);

        [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool CryptUnprotectData(ref Blob dataIn, IntPtr description, ref Blob entropy, IntPtr reserved, IntPtr prompt, int flags, ref Blob dataOut);

        [DllImport("kernel32.dll")]
        static extern IntPtr LocalFree(IntPtr h);

        const int CRYPTPROTECT_UI_FORBIDDEN = 0x1;

        static byte[] Run(byte[] data, bool protect)
        {
            var hIn = GCHandle.Alloc(data, GCHandleType.Pinned);
            var hEnt = GCHandle.Alloc(Entropy, GCHandleType.Pinned);
            var bin = new Blob { Size = data.Length, Data = hIn.AddrOfPinnedObject() };
            var ent = new Blob { Size = Entropy.Length, Data = hEnt.AddrOfPinnedObject() };
            var bout = new Blob();
            try
            {
                bool ok = protect
                    ? CryptProtectData(ref bin, "NextraAxisVM AI key", ref ent, IntPtr.Zero, IntPtr.Zero, CRYPTPROTECT_UI_FORBIDDEN, ref bout)
                    : CryptUnprotectData(ref bin, IntPtr.Zero, ref ent, IntPtr.Zero, IntPtr.Zero, CRYPTPROTECT_UI_FORBIDDEN, ref bout);
                if (!ok) throw new InvalidOperationException("Windows could not " + (protect ? "encrypt" : "decrypt") + " the key (error " + Marshal.GetLastWin32Error() + ")");
                var res = new byte[bout.Size];
                Marshal.Copy(bout.Data, res, 0, bout.Size);
                return res;
            }
            finally
            {
                hIn.Free(); hEnt.Free();
                if (bout.Data != IntPtr.Zero) LocalFree(bout.Data);
            }
        }
    }

    /// <summary>The panel's assistant settings (no keys): %LOCALAPPDATA%\NextraAxisVM\assistant.json.</summary>
    internal static class AssistantSettings
    {
        internal static string FilePath = Path.Combine(EngineWorker.LocalDir, "assistant.json");
        public static readonly string[] Keys = { "mode", "decider", "chat", "cli", "cli_model", "transcribe", "transcribe_model", "notify" };
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        static readonly object Gate = new object();

        public static string Get(string key, string fallback)
        {
            lock (Gate) { object v; return Load().TryGetValue(key, out v) && v is string && ((string)v).Length > 0 ? (string)v : fallback; }
        }

        public static void Set(string key, string value)
        {
            if (!Keys.Contains(key)) return;
            lock (Gate)
            {
                var o = Load();
                o[key] = value ?? "";
                Directory.CreateDirectory(Path.GetDirectoryName(FilePath));
                File.WriteAllText(FilePath, Json.Serialize(o));
            }
        }

        static Dictionary<string, object> Load()
        {
            try { if (File.Exists(FilePath)) return Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(FilePath)) ?? new Dictionary<string, object>(); }
            catch { }
            return new Dictionary<string, object>();
        }
    }
}
