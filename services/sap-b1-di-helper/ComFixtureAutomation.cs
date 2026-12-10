using System.Text.Json;
namespace SapB1DiHelper.V2;

// Offline activation facade only: ComSession, fixed SQL and all projection logic
// are the same production implementation used by WindowsComFactory.
internal sealed class FixtureComFactory(string directory, ComProjection plan, JsonElement? after) : IComActivationFactory
{
    internal Dictionary<string, int> LocalWork { get; } = new(StringComparer.Ordinal);
    public IComCompany Activate(ComWorkLedger ledger)
    {
        ledger.Activation(); ledger.Own();
        return new Company(directory, plan, after, ledger, LocalWork);
    }
    sealed class Company(string directory, ComProjection plan, JsonElement? after, ComWorkLedger ledger, Dictionary<string, int> local) : IComCompany
    {
        FileStream? held;
        JsonDocument? document;
        JsonElement root;
        object?[][] headers = [], children = [], metadata = [];
        JsonElement[] selected = [];
        bool connected;
        public int Connect(CompanyConnection connection, CompanyCredentials credentials)
        {
            // This is the first provider-file operation, after Connect permission.
            string path = Path.Combine(directory, plan.Resource + ".json");
            LocalFiles.Regular(path);
            held = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
            if (held.Length is < 1 or > 4194304) throw new DiAutomationFailure("di_fixture_invalid");
            document = JsonDocument.Parse(held, new JsonDocumentOptions { MaxDepth = 16 });
            root = document.RootElement;
            SapB1DiHelper.Wire.Fields(root, "company_db", "tenant_database", "company_version", "metadata", "headers", "children");
            metadata = Rows(root.GetProperty("metadata"), plan.MetadataLimit, 9);
            headers = Rows(root.GetProperty("headers"), 32, plan.HeaderColumns);
            children = Rows(root.GetProperty("children"), 512, plan.HasChildren ? plan.ChildColumns : 0);
            local["fixture_bytes"] = checked((int)held.Length);
            local["fixture_preparation_rows"] = headers.Length + children.Length + metadata.Length;
            local["fixture_preparation_cells"] = headers.Sum(r => r.Length) + children.Sum(r => r.Length) + metadata.Sum(r => r.Length);
            connected = true; return 0;
        }
        static object?[][] Rows(JsonElement rows, int max, int columns)
        {
            if (rows.ValueKind != JsonValueKind.Array || rows.GetArrayLength() > max) throw new DiAutomationFailure("di_fixture_invalid");
            return rows.EnumerateArray().Select(row =>
            {
                if (row.ValueKind != JsonValueKind.Array || row.GetArrayLength() != columns) throw new DiAutomationFailure("di_fixture_invalid");
                return row.EnumerateArray().Select(cell => cell.ValueKind switch
                {
                    JsonValueKind.Null => null,
                    JsonValueKind.String => (object?)cell.GetString(),
                    // Preserve non-string Variant kind so the production materializer rejects it.
                    _ => cell.Clone()
                }).ToArray();
            }).ToArray();
        }
        JsonElement Key(object?[] row)
        {
            local["fixture_key_reads"] = local.GetValueOrDefault("fixture_key_reads") + 1;
            if (row[0] is not string value) throw new DiAutomationFailure("di_fixture_invalid");
            JsonElement key = plan.TextHeaderKey
                ? JsonSerializer.SerializeToElement(value)
                : JsonSerializer.SerializeToElement(int.Parse(value, System.Globalization.CultureInfo.InvariantCulture));
            plan.ValidateKey(key); return key;
        }
        public string CompanyDatabase => root.GetProperty("company_db").GetString() ?? throw new DiAutomationFailure("di_fixture_invalid");
        public int CompanyVersion => root.GetProperty("company_version").GetInt32();
        public bool Connected => connected;
        public int LastErrorCode() => 0;
        public IComRowset Query(QueryKind kind, string fixedSql)
        {
            object?[][] data;
            int columns;
            switch (kind)
            {
                case QueryKind.Identity:
                    Exact(fixedSql, plan.IdentityQuery);
                    data = plan.Engine == "hana" ? [[root.GetProperty("tenant_database").GetString(), CompanyDatabase]] : [[CompanyDatabase]];
                    columns = plan.Engine == "hana" ? 2 : 1; break;
                case QueryKind.Schema: Exact(fixedSql, plan.MetadataQuery); data = metadata; columns = 9; break;
                case QueryKind.Headers:
                    Exact(fixedSql, plan.HeaderQuery(after));
                    local["fixture_header_candidates"] = headers.Length;
                    var ordered = headers.Select(row => (row, key: Key(row))).Where(pair => after is null || plan.CompareKeys(pair.key, after.Value) > 0)
                        .OrderBy(pair => pair.key, Comparer<JsonElement>.Create(plan.CompareKeys)).Take(9).ToArray();
                    data = ordered.Select(pair => pair.row).ToArray(); selected = ordered.Take(8).Select(pair => pair.key).ToArray(); columns = plan.HeaderColumns; break;
                case QueryKind.Children:
                    Exact(fixedSql, plan.ChildQuery(selected));
                    local["fixture_child_candidates"] = children.Length;
                    if (plan.TextHeaderKey)
                    {
                        var entries = selected.Select(key => key.GetString()!).ToHashSet(StringComparer.Ordinal);
                        data = children.Where(row => entries.Contains(Text(row[0]).GetString()!))
                            .OrderBy(row => Text(row[0]), Comparer<JsonElement>.Create(plan.CompareKeys))
                            .ThenBy(row => Text(row[2]), Comparer<JsonElement>.Create(plan.CompareOrdinals))
                            .Take(129).ToArray();
                    }
                    else
                    {
                        var entries = selected.Select(key => key.GetInt32()).ToHashSet();
                        data = children.Where(row => entries.Contains(Number(row[0]))).OrderBy(row => Number(row[0])).ThenBy(row => Number(row[2])).Take(129).ToArray();
                    }
                    columns = plan.ChildColumns; break;
                default: throw new DiAutomationFailure("di_fixture_invalid");
            }
            ledger.Own(); return new Rowset(data, columns, ledger);
        }
        JsonElement Text(object? value)
        {
            local["fixture_child_key_reads"] = local.GetValueOrDefault("fixture_child_key_reads") + 1;
            return value is string text ? JsonSerializer.SerializeToElement(text) : throw new DiAutomationFailure("di_fixture_invalid");
        }
        int Number(object? value)
        {
            local["fixture_child_key_reads"] = local.GetValueOrDefault("fixture_child_key_reads") + 1;
            return value is string text && int.TryParse(text, out int number) ? number : throw new DiAutomationFailure("di_fixture_invalid");
        }
        static void Exact(string actual, string expected) { if (actual != expected) throw new DiAutomationFailure("di_fixture_invalid"); }
        public IComBusinessObject BusinessObject(BusinessKind kind)
        {
            if (kind != plan.Resource) throw new DiAutomationFailure("di_fixture_invalid");
            ledger.Own(); return new Business(this, ledger);
        }
        public void Disconnect() { connected = false; }
        public void Dispose() { document?.Dispose(); held?.Dispose(); ledger.Release(OwnedComKind.Company); }
        bool Lookup(JsonElement key)
        {
            local["fixture_lookup_candidates"] = local.GetValueOrDefault("fixture_lookup_candidates") + headers.Length;
            var matches = headers.Select(Key).Where(candidate => plan.CompareKeys(candidate, key) == 0).ToArray();
            return matches.Length == 1;
        }
        sealed class Business(Company company, ComWorkLedger ledger) : IComBusinessObject
        {
            JsonElement current;
            bool Get(JsonElement key) { if (!company.Lookup(key)) return false; current = key; return true; }
            public bool GetByCode(string code) => Get(JsonSerializer.SerializeToElement(code));
            public bool GetByEntry(int entry) => Get(JsonSerializer.SerializeToElement(entry));
            public string Code => current.GetString()!;
            public int Entry => current.GetInt32();
            public void Dispose() => ledger.Release(OwnedComKind.BusinessObject);
        }
    }
    sealed class Rowset(object?[][] rows, int columns, ComWorkLedger ledger) : IComRowset
    {
        int position;
        public int ColumnsCount => columns;
        public bool Eof => position == rows.Length;
        public object? Value(int ordinal) => rows[position][ordinal];
        public void MoveNext() => position++;
        public void Dispose() => ledger.Release(OwnedComKind.Recordset);
    }
}

internal static class LocalFiles
{
    internal static void Regular(string path)
    {
        if (!Path.IsPathFullyQualified(path) || !File.Exists(path)) throw new DiAutomationFailure("di_local_file_invalid");
        for (string? current = path; current is not null; current = Path.GetDirectoryName(current))
        {
            if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0) throw new DiAutomationFailure("di_local_file_invalid");
            if (Path.GetDirectoryName(current) == current) break;
        }
    }
    internal static byte[] Read(string path, int maximum)
    {
        Regular(path); using FileStream input = new(path, FileMode.Open, FileAccess.Read, FileShare.Read);
        if (input.Length is < 1 || input.Length > maximum) throw new DiAutomationFailure("di_local_file_invalid");
        byte[] bytes = new byte[input.Length]; input.ReadExactly(bytes); return bytes;
    }
}
