using System.Buffers.Binary;
using System.Text;
using System.Text.Json;
namespace SapB1DiHelper;

sealed class SafeFailure(string condition) : Exception { public string Condition { get; } = condition; }
static class Wire
{
    static readonly Stream Input = Console.OpenStandardInput(), Output = Console.OpenStandardOutput();
    static int written, consumed;
    public static JsonElement Read(int maximum)
    {
        Span<byte> header = stackalloc byte[4]; Input.ReadExactly(header);
        uint size = BinaryPrimitives.ReadUInt32BigEndian(header);
        if (size == 0 || size > maximum || consumed + size + 4 > 32768) throw new SafeFailure("di_invalid_result");
        consumed += (int)size + 4;
        byte[] bytes = new byte[size]; Input.ReadExactly(bytes);
        using var document = JsonDocument.Parse(bytes, new JsonDocumentOptions { MaxDepth = 16 });
        Check(document.RootElement); return document.RootElement.Clone();
    }
    static void Check(JsonElement item)
    {
        if (item.ValueKind == JsonValueKind.Object)
        {
            HashSet<string> names = [];
            foreach (var p in item.EnumerateObject()) { if (!names.Add(p.Name)) throw new SafeFailure("di_invalid_result"); Check(p.Value); }
        }
        else if (item.ValueKind == JsonValueKind.Array) foreach (var child in item.EnumerateArray()) Check(child);
    }
    public static void Fields(JsonElement element, params string[] names)
    {
        if (element.ValueKind != JsonValueKind.Object) throw new SafeFailure("di_invalid_result");
        var fields = element.EnumerateObject().Select(p => p.Name).ToArray();
        // A set alone would hide duplicate provider fields before projection.
        if (fields.Length != names.Length || !fields.ToHashSet().SetEquals(names)) throw new SafeFailure("di_invalid_result");
    }
    public static void Send(object value) => SendEncoded(JsonSerializer.SerializeToUtf8Bytes(value));
    public static void SendV2(object value) => SendEncoded(V2.ComJson.Serialize(value));
    public static void SendV3(object value) => SendEncoded(V2.ComJson.Serialize(value, 262144), 1048576, 2097152);
    static void SendEncoded(byte[] bytes, int maximum = 65536, int totalMaximum = 131072)
    {
        // JsonElement retains numeric tokens; V1 keeps its original serializer options.
        if (bytes.Length > maximum || written + bytes.Length + 4 > totalMaximum) throw new SafeFailure("di_invalid_result");
        written += bytes.Length + 4;
        Span<byte> header = stackalloc byte[4]; BinaryPrimitives.WriteUInt32BigEndian(header, (uint)bytes.Length);
        Output.Write(header); Output.Write(bytes); Output.Flush();
    }
}
sealed class Trace(string? path)
{
    readonly int owner = Environment.CurrentManagedThreadId;
    public void Event(string operation, int count = 1)
    {
        if (Environment.CurrentManagedThreadId != owner) throw new SafeFailure("di_invalid_result");
        if (path is not null) File.AppendAllText(path, JsonSerializer.Serialize(new { operation, count, thread = owner }) + "\n");
    }
}
interface IReadItems
{
    void Connect(); void Identity(); string[] Enumerate(); JsonElement Read(int index); void Cleanup();
}
sealed class FakeItems : IReadItems
{
    readonly JsonElement request; JsonElement fixture; readonly string fixturePath; readonly string fault; readonly Trace trace; readonly Encoding encoding;
    string[] keys = [];
    public FakeItems(JsonElement request, string path, string fault, Trace trace)
    {
        this.request = request; this.fault = fault; this.trace = trace;
        fixturePath = path;
        encoding = request.GetProperty("dbServerType").GetString() == "dst_MSSQL2019" ? Encoding.Unicode : Encoding.BigEndianUnicode;
    }
    void Fault(string phase)
    {
        if (fault == "hang_" + phase) Thread.Sleep(Timeout.Infinite);
        if (fault == phase) throw new SafeFailure("di_" + phase + "_failed");
        if (fault == "secret_error" && phase == "read") throw new InvalidOperationException("vendor-password-secret-marker");
        if (fault == "death" && phase == "read") Environment.Exit(7);
    }
    int Compare(string a, string b) => encoding.GetBytes(a).AsSpan().SequenceCompareTo(encoding.GetBytes(b));
    public void Connect()
    {
        trace.Event("connect"); Fault("connect");
        // Provider bytes are inaccessible until the parent grants Connect.
        if (new FileInfo(fixturePath).Length > 65536) throw new SafeFailure("di_invalid_result");
        using var parsed = JsonDocument.Parse(File.ReadAllBytes(fixturePath), new JsonDocumentOptions { MaxDepth = 16 });
        fixture = parsed.RootElement.Clone();
        Wire.Fields(fixture, "company", "records");
        if (fixture.GetProperty("records").GetArrayLength() != 32) throw new SafeFailure("di_invalid_result");
        trace.Event("fixture_preparation_records", 32);
    }
    public void Identity() { trace.Event("identity"); Fault("identity"); if (fixture.GetProperty("company").GetString() != request.GetProperty("company").GetString()) throw new SafeFailure("di_identity_mismatch"); }
    public string[] Enumerate()
    {
        trace.Event("enumerate"); Fault("enumerate"); var after = request.GetProperty("after").GetString();
        // Order must inspect every bounded fixture candidate, not just selected keys.
        keys = fixture.GetProperty("records").EnumerateArray().Select(r =>
        {
            trace.Event("iterator_steps"); trace.Event("key_property_reads");
            return r.GetProperty("ItemCode").GetString()!;
        }).Where(k => after is null || Compare(k, after) > 0)
          .Order(Comparer<string>.Create(Compare)).Take(8).ToArray();
        trace.Event("selected_keys", keys.Length); return keys;
    }
    public JsonElement Read(int index)
    {
        trace.Event("read"); Fault("read");
        if (index < 0 || index >= keys.Length) throw new SafeFailure("di_missing_item");
        // Single traverses all candidates to prove uniqueness, even after a match.
        var record = fixture.GetProperty("records").EnumerateArray().Single(r =>
        {
            trace.Event("lookup_steps"); trace.Event("lookup_key_property_reads");
            return r.GetProperty("ItemCode").GetString() == keys[index];
        });
        // Preserve the old raw-record codec's refusal of extra/missing/duplicate fields.
        Wire.Fields(record, "ItemCode", "ItemName", "Valid", "UpdateDate", "UpdateTime", "AvgPrice");
        // These are six actual selected-field accesses, distinct from lookup keys.
        JsonElement Field(string name)
        {
            trace.Event("property_reads");
            return record.GetProperty(name);
        }
        var projection = new
        {
            ItemCode = Field("ItemCode"),
            ItemName = Field("ItemName"),
            Valid = Field("Valid"),
            UpdateDate = Field("UpdateDate"),
            UpdateTime = Field("UpdateTime"),
            AvgPrice = Field("AvgPrice")
        };
        trace.Event("projection_serializations");
        return JsonSerializer.SerializeToElement(projection);
    }
    public void Cleanup() { trace.Event("cleanup"); trace.Event("release"); Fault("cleanup"); }
}
static class Program
{
    static readonly HashSet<string> Faults = ["", "connect", "identity", "enumerate", "read", "cleanup", "secret_error", "death", "hang_connect", "hang_read", "hang_cleanup"];
    static int Main(string[] args)
    {
        bool v2 = args.Length > 0 && args[0] is "--com-v2" or "--automation-v2";
        bool v3 = args.Length > 0 && args[0] is "--com-v3" or "--automation-v3";
        int result = 1; Thread owner = new(() => result = v3 ? V3.ExpandedProtocol.Run(args) : v2 ? V2.ComV2Protocol.Run(args) : Run(args));
        if (OperatingSystem.IsWindows()) owner.SetApartmentState(ApartmentState.STA);
        owner.Start();
        // This independent process watchdog also runs when the supervising parent dies.
        // Never release COM from this thread: terminate the isolated hung process.
        if (!owner.Join(TimeSpan.FromSeconds(v2 || v3 ? 32 : 28))) Environment.Exit(124);
        return result;
    }
    static int Run(string[] args)
    {
        try
        {
            if (args.Length < 2 || args[0] != "--fake") throw new SafeFailure("di_profile_unsupported");
            string fault = ""; string? path = null;
            for (int i = 2; i < args.Length; i += 2)
            {
                if (i + 1 >= args.Length) throw new SafeFailure("di_profile_unsupported");
                if (args[i] == "--fault") fault = args[i + 1]; else if (args[i] == "--trace") path = args[i + 1]; else throw new SafeFailure("di_profile_unsupported");
            }
            if (!Faults.Contains(fault)) throw new SafeFailure("di_profile_unsupported");
            var request = Wire.Read(16384);
            Wire.Fields(request, "protocol", "command", "company", "server", "sldServer", "sldPort", "dbServerType", "after", "user", "password", "bitness", "sdkVersion", "b1Patch", "windowsVersion");
            if (request.GetProperty("protocol").GetString() != "sap-b1-di-helper-v1" || request.GetProperty("command").GetString() != "readItems" || request.GetProperty("dbServerType").GetString() is not ("dst_MSSQL2019" or "dst_HANADB")) throw new SafeFailure("di_profile_unsupported");
            foreach (string name in new[] { "company", "server", "sldServer", "user", "password", "sdkVersion", "b1Patch", "windowsVersion" })
                if (request.GetProperty(name).ValueKind != JsonValueKind.String || request.GetProperty(name).GetString()!.Length is < 1 or > 1024) throw new SafeFailure("di_invalid_result");
            if (request.GetProperty("sldPort").GetInt32() is < 1 or > 65535 || request.GetProperty("bitness").GetInt32() is not (32 or 64)) throw new SafeFailure("di_invalid_result");
            Trace trace = new(path); IReadItems backend = new FakeItems(request, args[1], fault, trace);
            Wire.Send(new { kind = "ready" });
            int sequence = 0, reads = 0, expectedReads = 0; string expected = "connect"; bool connected = false, cleanup = false;
            try
            {
                while (!cleanup)
                {
                    var permit = Wire.Read(1024); string phase = permit.GetProperty("permit").GetString()!;
                    Wire.Fields(permit, phase == "read" ? ["permit", "sequence", "index"] : ["permit", "sequence"]);
                    if (permit.GetProperty("sequence").GetInt32() != sequence++ || (phase != expected && !(phase == "cleanup" && connected))) throw new SafeFailure("di_invalid_result");
                    try
                    {
                        switch (phase)
                        {
                            case "connect": connected = true; backend.Connect(); expected = "identity"; break;
                            case "identity": backend.Identity(); expected = "enumerate"; break;
                            case "enumerate":
                                var keys = backend.Enumerate(); expectedReads = keys.Length;
                                if (expectedReads > 8) throw new SafeFailure("di_invalid_result");
                                expected = expectedReads == 0 ? "cleanup" : "read"; Wire.Send(new { kind = "ok", phase, keys }); continue;
                            case "read":
                                if (permit.GetProperty("index").GetInt32() != reads || reads >= expectedReads) throw new SafeFailure("di_invalid_result");
                                var record = backend.Read(reads++); if (reads == expectedReads) expected = "cleanup";
                                Wire.Send(new { kind = "ok", phase, record }); continue;
                            case "cleanup": cleanup = true; backend.Cleanup(); break;
                            default: throw new SafeFailure("di_invalid_result");
                        }
                        Wire.Send(new { kind = "ok", phase });
                    }
                    catch (Exception error)
                    {
                        Wire.Send(new { kind = "error", condition = error is SafeFailure safe ? safe.Condition : "di_" + phase + "_failed" });
                        if (cleanup) return 1; expected = "cleanup";
                    }
                }
                return 0;
            }
            finally
            {
                // Lost/malformed IPC still tears down on the owning thread, exactly once.
                if (connected && !cleanup)
                {
                    cleanup = true;
                    try { backend.Cleanup(); } catch { }
                }
                trace.Event("owner_exit");
            }
        }
        catch (Exception error)
        {
            try { Wire.Send(new { kind = "error", condition = error is SafeFailure safe ? safe.Condition : "di_invalid_result" }); } catch { }
            return 1;
        }
    }
}
