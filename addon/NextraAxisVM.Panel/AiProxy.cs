using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// The panel page's only way to the AI providers. Ported from NextraRhinoGh (src/Nextra.Host/AiProxy.cs) for net48; the
    /// same rules: the page names a provider and an endpoint, this adds the person's key (KeyStore) and forwards it.
    /// In-process only, so no other program can spend the key.
    /// - Endpoints: an exact list per provider. The upstream URL is a constant base plus the matched entry, never the path as sent.
    /// - Keys are never returned; anything key-like in an error body is masked.
    /// - Always called off AxisVM's UI thread.
    /// </summary>
    internal static class AiProxy
    {
        sealed class Prov { public string Upstream; public HashSet<string> Endpoints; }

        static readonly Dictionary<string, Prov> Providers = new Dictionary<string, Prov>
        {
            { "openai", new Prov { Upstream = "https://api.openai.com/v1/", Endpoints = new HashSet<string> { "GET models", "POST responses", "POST chat/completions", "POST decisions" } } },
            // Gemini chat and models through Google's OpenAI-compatible endpoint; decisions through Gemini's own Decisions API
            { "gemini", new Prov { Upstream = "https://generativelanguage.googleapis.com/v1beta/openai/", Endpoints = new HashSet<string> { "GET models", "POST chat/completions", "POST decisions" } } },
            { "jev", new Prov { Upstream = "https://api.typesafe.ai/v1/", Endpoints = new HashSet<string> { "POST systemone" } } },
            { "anthropic", new Prov { Upstream = "https://api.anthropic.com/v1/", Endpoints = new HashSet<string> { "GET models", "POST messages" } } },
        };
        const string GeminiNative = "https://generativelanguage.googleapis.com/v1beta/";
        static readonly Regex KeyLike = new Regex(@"(sk-|AIza|Bearer\s+)[\w\-]{6,}", RegexOptions.Compiled);
        const int MaxBody = 8 * 1024 * 1024;
        static readonly HashSet<string> AnthropicBetas = new HashSet<string> { "server-side-fallback-2026-07-01" };
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 };

        static HttpClient _http;
        static HttpClient Http
        {
            get
            {
                if (_http == null)
                {
                    ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                    _http = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false, UseCookies = false }) { Timeout = TimeSpan.FromMinutes(5) };
                }
                return _http;
            }
        }

        public sealed class Reply { public int Status; public string Body; public string ContentType = "application/json"; public string RetryAfter; }

        /// <summary>A provider's chat models (id, label) from its models endpoint, when a key is saved; empty otherwise.</summary>
        public static async Task<List<string[]>> ModelList(string provider)
        {
            var list = new List<string[]>();
            if (!KeyStore.Has(provider)) return list;
            try
            {
                var r = await Forward(provider, "GET", "models", null).ConfigureAwait(false);
                if (r.Status != 200) return list;
                var j = new System.Web.Script.Serialization.JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 }.Deserialize<Dictionary<string, object>>(r.Body);
                object data;
                if (j == null || !j.TryGetValue("data", out data) || !(data is System.Collections.ArrayList)) return list;
                foreach (var o in (System.Collections.ArrayList)data)
                {
                    var d = o as Dictionary<string, object>;
                    if (d == null) continue;
                    object idv, name;
                    d.TryGetValue("id", out idv); d.TryGetValue("display_name", out name);
                    var id = System.Text.RegularExpressions.Regex.Replace(idv as string ?? "", "^models/", "");
                    if (id.Length == 0) continue;
                    if (provider == "gemini" && (!id.StartsWith("gemini") || System.Text.RegularExpressions.Regex.IsMatch(id, "embed|tts|image|audio|live|aqa", System.Text.RegularExpressions.RegexOptions.IgnoreCase))) continue;
                    list.Add(new[] { id, name as string ?? id });
                }
            }
            catch { }
            return list;
        }

        public static async Task<Reply> Forward(string provider, string method, string path, string body, CancellationToken ct = default(CancellationToken), string beta = null)
        {
            method = (method ?? "GET").ToUpperInvariant();
            path = (path ?? "").Trim('/');
            Prov prov;
            if (!Providers.TryGetValue(provider ?? "", out prov) || !prov.Endpoints.Contains(method + " " + path))
                return Error(404, "not_allowed", provider + " " + method + " " + path + " is not an assistant endpoint");
            var key = KeyStore.Get(provider);
            if (string.IsNullOrEmpty(key))
                return Error(401, "no_key", "no " + KeyStore.Label(provider) + " key saved: add one in the panel's settings");
            if (body != null && body.Length > MaxBody) return Error(413, "too_large", "the request is too large");

            bool native = provider == "gemini" && path == "decisions";
            var url = (native ? GeminiNative : prov.Upstream) + path;
            using (var req = new HttpRequestMessage(new HttpMethod(method), url))
            {
                if (native) req.Headers.Add("x-goog-api-key", key);
                else if (provider == "anthropic")
                {
                    req.Headers.TryAddWithoutValidation("x-api-key", key);
                    req.Headers.TryAddWithoutValidation("anthropic-version", "2023-06-01");
                    var flags = (beta ?? "").Split(',').Select(x => x.Trim()).Where(AnthropicBetas.Contains).ToArray();
                    if (flags.Length > 0) req.Headers.TryAddWithoutValidation("anthropic-beta", string.Join(",", flags));
                }
                else req.Headers.TryAddWithoutValidation("Authorization", "Bearer " + key);
                if (method == "POST") req.Content = new StringContent(body ?? "{}", Encoding.UTF8, "application/json");
                try
                {
                    using (var res = await Http.SendAsync(req, ct).ConfigureAwait(false))
                    {
                        var text = await res.Content.ReadAsStringAsync().ConfigureAwait(false);
                        var r = new Reply { Status = (int)res.StatusCode, Body = res.IsSuccessStatusCode ? text : Mask(text) };
                        if (res.Content.Headers.ContentType != null) r.ContentType = res.Content.Headers.ContentType.ToString();
                        if (res.Headers.RetryAfter != null && res.Headers.RetryAfter.Delta.HasValue) r.RetryAfter = ((int)res.Headers.RetryAfter.Delta.Value.TotalSeconds).ToString();
                        return r;
                    }
                }
                catch (OperationCanceledException) when (ct.IsCancellationRequested) { return Error(499, "cancelled", "cancelled"); }
                catch (Exception e) { return Error(502, "network", "could not reach " + KeyStore.Label(provider) + ": " + Mask(e.Message)); }
            }
        }

        static string Mask(string s) { return KeyLike.Replace(s ?? "", m => m.Groups[1].Value + "…"); }

        static Reply Error(int status, string code, string message)
        {
            return new Reply
            {
                Status = status,
                Body = Json.Serialize(new Dictionary<string, object> { { "error", new Dictionary<string, object> { { "code", code }, { "message", message } } } }),
            };
        }

        static object At(object node, params object[] path)
        {
            foreach (var p in path)
            {
                if (node == null) return null;
                if (p is string)
                {
                    var d = node as IDictionary<string, object>;
                    object v;
                    node = d != null && d.TryGetValue((string)p, out v) ? v : null;
                }
                else
                {
                    var a = node as IList;
                    int i = (int)p;
                    node = a != null && i < a.Count ? a[i] : null;
                }
            }
            return node;
        }

        static object Parse(string text) { try { return Json.DeserializeObject(text); } catch { return null; } }

        /// <summary>"Check keys": the cheapest call that proves the key works (a model list, or one tiny decision for Jev).</summary>
        public static async Task<string> Check(string provider)
        {
            if (!KeyStore.Has(provider)) return "no key";
            Reply r;
            if (provider == "jev")
                r = await Forward("jev", "POST", "systemone", "{\"model\":\"jev-latest\",\"state\":{\"request\":\"move the beam 2 m in x\"},\"questions\":{\"fn\":{\"type\":\"choice\",\"instructions\":\"Which function?\",\"criteria\":{\"move\":null,\"copy\":null}}}}").ConfigureAwait(false);
            else
                r = await Forward(provider, "GET", "models", null).ConfigureAwait(false);
            if (r.Status == 200) return "works";
            var j = Parse(r.Body);
            var msg = (At(j, "error", "message") ?? At(j, 0, "error", "message")) as string;
            return "refused (" + r.Status + ")" + (msg != null ? ": " + Short(msg) : "");
        }

        static string Short(string s) { return s.Length > 120 ? s.Substring(0, 120) + "…" : s; }

        /// <summary>The default transcription model per provider (the person can type another in the settings).</summary>
        public static string DefaultTranscribeModel(string provider) { return provider == "gemini" ? "gemini-3.5-transcribe" : "gpt-transcribe"; }

        /// <summary>
        /// Speech to text for the panel's microphone: the recorded audio goes straight to the chosen provider with the person's
        /// key. OpenAI: /audio/transcriptions (multipart). Gemini: the Interactions API for its transcription models, otherwise
        /// generateContent with an instruction. Returns the text, or throws with a plain reason.
        /// </summary>
        public static async Task<string> Transcribe(string provider, string model, byte[] audio, string mime, CancellationToken ct = default(CancellationToken))
        {
            if (provider != "openai" && provider != "gemini") throw new InvalidOperationException((string.IsNullOrEmpty(provider) || provider == "off" ? "voice is off" : provider + " does not transcribe here") + ": choose OpenAI or Gemini in the settings");
            var key = KeyStore.Get(provider);
            if (string.IsNullOrEmpty(key)) throw new InvalidOperationException("no " + KeyStore.Label(provider) + " key saved: add one in the settings");
            if (audio == null || audio.Length == 0) throw new InvalidOperationException("nothing was recorded");
            if (audio.Length > 24 * 1024 * 1024) throw new InvalidOperationException("the recording is too long (more than 24 MB)");
            model = string.IsNullOrWhiteSpace(model) ? DefaultTranscribeModel(provider) : model.Trim();
            mime = string.IsNullOrWhiteSpace(mime) ? "audio/webm" : mime.Split(';')[0].Trim();
            var req = new HttpRequestMessage(HttpMethod.Post, "https://invalid/");
            if (provider == "openai")
            {
                req.RequestUri = new Uri("https://api.openai.com/v1/audio/transcriptions");
                req.Headers.TryAddWithoutValidation("Authorization", "Bearer " + key);
                var form = new MultipartFormDataContent();
                var file = new ByteArrayContent(audio);
                file.Headers.ContentType = new MediaTypeHeaderValue(mime);
                var ext = mime.Contains("wav") ? "wav" : mime.Contains("mp4") || mime.Contains("m4a") ? "m4a" : mime.Contains("ogg") ? "ogg" : mime.Contains("mpeg") ? "mp3" : "webm";
                form.Add(file, "file", "speech." + ext);
                form.Add(new StringContent(model), "model");
                // numbers as digits: shorthand reads "300", not "three hundred"
                form.Add(new StringContent("A request to change a structural model in AxisVM, for example: Put an IPE 300 beam from 0,0,3 to 6,0,3. Add 5 kN/m on l1 in case Q."), "prompt");
                req.Content = form;
            }
            else if (model.IndexOf("transcribe", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                req.RequestUri = new Uri(GeminiNative + "interactions");
                req.Headers.Add("x-goog-api-key", key);
                var ib = new Dictionary<string, object>
                {
                    { "model", model },
                    { "input", new object[] { new Dictionary<string, object> { { "type", "audio" }, { "data", Convert.ToBase64String(audio) }, { "mime_type", mime } } } },
                };
                req.Content = new StringContent(Json.Serialize(ib), Encoding.UTF8, "application/json");
            }
            else
            {
                req.RequestUri = new Uri(GeminiNative + "models/" + Uri.EscapeDataString(model) + ":generateContent");
                req.Headers.Add("x-goog-api-key", key);
                var body = new Dictionary<string, object>
                {
                    { "contents", new object[] { new Dictionary<string, object> { { "parts", new object[] {
                        new Dictionary<string, object> { { "text", "Transcribe this recording word for word, writing numbers as digits (300, 2.5, 6000). Reply with the words only, nothing else." } },
                        new Dictionary<string, object> { { "inline_data", new Dictionary<string, object> { { "mime_type", mime }, { "data", Convert.ToBase64String(audio) } } } } } } } } },
                };
                req.Content = new StringContent(Json.Serialize(body), Encoding.UTF8, "application/json");
            }
            using (req)
            {
                HttpResponseMessage res;
                try { res = await Http.SendAsync(req, ct).ConfigureAwait(false); }
                catch (Exception e) { throw new InvalidOperationException("could not reach " + KeyStore.Label(provider) + ": " + Mask(e.Message)); }
                using (res)
                {
                    var text = await res.Content.ReadAsStringAsync().ConfigureAwait(false);
                    var j = Parse(text);
                    if (!res.IsSuccessStatusCode)
                    {
                        var msg = At(j, "error", "message") as string ?? Short(Mask(text));
                        throw new InvalidOperationException(KeyStore.Label(provider) + " refused (" + (int)res.StatusCode + "): " + Short(Mask(msg)) +
                            ((int)res.StatusCode == 404 || msg.IndexOf("model", StringComparison.OrdinalIgnoreCase) >= 0 ? ". Check the transcription model name \"" + model + "\" in the settings." : ""));
                    }
                    if (provider == "openai") return ((At(j, "text") as string) ?? "").Trim();
                    // the Interactions API: the text parts of the model's output step
                    var steps = At(j, "steps") as IList;
                    if (steps != null)
                        return string.Join(" ", steps.Cast<object>().Where(st => At(st, "type") as string == "model_output")
                            .SelectMany(st => (At(st, "content") as IList ?? new ArrayList()).Cast<object>())
                            .Where(c => At(c, "type") as string == "text").Select(c => ((At(c, "text") as string) ?? "").Trim()).Where(s => s.Length > 0)).Trim();
                    // generateContent: every text part of the answer, never a thought; an empty answer says why
                    var parts = (At(j, "candidates", 0, "content", "parts") as IList ?? new ArrayList()).Cast<object>();
                    var said = string.Join(" ", parts.Where(p => !(At(p, "thought") is bool && (bool)At(p, "thought")))
                        .Select(p => ((At(p, "text") as string) ?? "").Trim()).Where(s => s.Length > 0));
                    if (said.Length == 0)
                    {
                        var why = At(j, "candidates", 0, "finishReason") as string ?? At(j, "promptFeedback", "blockReason") as string;
                        if (!string.IsNullOrEmpty(why) && why != "STOP") throw new InvalidOperationException("Gemini gave no words (reason: " + why + ")");
                    }
                    return said.Trim();
                }
            }
        }
    }
}
