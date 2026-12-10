using System.Text;
using System.Text.Json;
namespace SapB1DiHelper.V2;

internal sealed class ComSession : IDisposable
{
    enum Stage { Created, Connected, Identity, Schema, NeedChildren, Read, Closed }
    readonly IComActivationFactory factory;
    readonly CompanyConnection connection;
    readonly CompanyCredentials credentials;
    readonly int expectedCompanyVersion;
    readonly ComProjection plan;
    readonly int owner = Environment.CurrentManagedThreadId;
    internal ComWorkLedger Work { get; }
    readonly Dictionary<string, int> contacts = new(StringComparer.Ordinal);
    internal IReadOnlyDictionary<string, int> Contacts => contacts;
    IComCompany? company;
    IComBusinessObject? business;
    Stage stage;
    bool failed;
    int next;
    JsonElement[] records = [];
    internal JsonElement[] Keys { get; private set; } = [];
    internal bool HasMore { get; private set; }
    internal ComSession(IComActivationFactory factory, CompanyConnection connection, CompanyCredentials credentials, int expectedVersion, ComProjection plan)
    {
        Work = new(plan.RecordsetRowLimit, plan.EofLimit, plan.RecordsetOnly ? 8192 : 4096, plan.RecordsetOnly ? 128 : 64);
        if (expectedVersion <= 0) throw new DiAutomationFailure("di_profile_mismatch");
        this.factory = factory; this.connection = connection; this.credentials = credentials; expectedCompanyVersion = expectedVersion; this.plan = plan;
    }
    void Owner() { if (owner != Environment.CurrentManagedThreadId) throw new DiAutomationFailure("di_thread_mismatch", true); }
    T Source<T>(string phase, Stage required, Func<T> action)
    {
        Owner();
        if (failed || stage != required) throw new DiAutomationFailure("di_phase_mismatch");
        int count = contacts.GetValueOrDefault(phase) + 1;
        if (count > (phase == "read" ? 8 : 1) || contacts.Values.Sum() == 14) throw new DiAutomationFailure("di_contact_budget");
        contacts[phase] = count;
        try { return action(); }
        catch (DiAutomationFailure) { failed = true; throw; }
        catch (Exception) { failed = true; throw new DiAutomationFailure("di_sdk_call_failed"); }
    }
    internal void Connect() => Source("connect", Stage.Created, () =>
    {
        company = factory.Activate(Work);
        int code = company.Connect(connection, credentials);
        if (code != 0) throw SdkErrors.FromCode(code, "di_connect_failed");
        stage = Stage.Connected; return true;
    });
    internal void Identity() => Source("identity", Stage.Connected, () =>
    {
        bool hana = plan.Engine == "hana";
        if (hana && string.IsNullOrEmpty(connection.TenantDatabase)) throw new DiAutomationFailure("di_profile_mismatch");
        var rows = ComRows.ReadAndRelease(company!.Query(QueryKind.Identity, plan.IdentityQuery), hana ? 2 : 1, 1, Work);
        if (rows.Length != 1 || rows[0][0].IsSqlNull || rows[0][0].Text != (hana ? connection.TenantDatabase : connection.CompanyDatabase)
            || (hana && (rows[0][1].IsSqlNull || rows[0][1].Text != connection.CompanyDatabase))
            || company.CompanyDatabase != connection.CompanyDatabase || company.CompanyVersion != expectedCompanyVersion)
            throw new DiAutomationFailure("di_identity_mismatch");
        stage = Stage.Identity; return true;
    });
    internal void Schema() => Source("schema", Stage.Identity, () =>
    {
        ComMetadata.Validate(plan, ComRows.ReadAndRelease(company!.Query(QueryKind.Schema, plan.MetadataQuery), 9, plan.MetadataLimit, Work));
        stage = Stage.Schema; return true;
    });
    internal void Headers(JsonElement? after) => Source("headers", Stage.Schema, () =>
    {
        var rows = ComRows.ReadAndRelease(company!.Query(QueryKind.Headers, plan.HeaderQuery(after)), plan.HeaderColumns, 9, Work);
        var projected = rows.Select(row => plan.Project(row)).ToArray();
        JsonElement? previous = after;
        foreach (var record in projected)
        {
            var key = plan.Key(record);
            if (previous is JsonElement before && plan.CompareKeys(before, key) >= 0) throw new DiAutomationFailure("di_key_order_mismatch");
            previous = key;
        }
        HasMore = projected.Length == 9;
        records = projected.Take(8).ToArray(); Keys = records.Select(plan.Key).ToArray();
        stage = plan.HasChildren && records.Length > 0 ? Stage.NeedChildren : Stage.Read;
        CheckPageBytes(); return true;
    });
    internal bool NeedsChildren => stage == Stage.NeedChildren;
    internal void Children() => Source("children", Stage.NeedChildren, () =>
    {
        var rows = ComRows.ReadAndRelease(company!.Query(QueryKind.Children, plan.ChildQuery(Keys)), plan.ChildColumns, 129, Work);
        if (rows.Length > 128) throw new DiAutomationFailure("di_child_limit");
        var groups = Keys.ToDictionary(key => key.GetRawText(), _ => new List<JsonElement>(), StringComparer.Ordinal);
        JsonElement? previousDoc = null, previousLine = null;
        foreach (var row in rows)
        {
            JsonElement line = plan.Project(row, true);
            JsonElement doc = line.GetProperty(plan.ChildParentKey), number = line.GetProperty(plan.ChildOrdinalKey);
            int comparison = previousDoc is JsonElement before ? plan.CompareKeys(before, doc) : -1;
            if (!groups.TryGetValue(doc.GetRawText(), out var lines) || comparison > 0
                || (comparison == 0 && previousLine is JsonElement ordinal && plan.CompareOrdinals(ordinal, number) >= 0)
                || lines.Count == 16)
                throw new DiAutomationFailure("di_child_limit");
            lines.Add(line); previousDoc = doc; previousLine = number;
        }
        records = records.Select(record => plan.WithLines(record, groups[plan.Key(record).GetRawText()].ToArray())).ToArray();
        CheckPageBytes(); stage = Stage.Read; return true;
    });
    void CheckPageBytes()
    {
        if (records.Sum(record => Encoding.UTF8.GetByteCount(record.GetRawText())) > 65536) throw new DiAutomationFailure("di_page_limit");
    }
    internal JsonElement Read(int index) => Source("read", Stage.Read, () =>
    {
        if (index != next || index >= records.Length) throw new DiAutomationFailure("di_phase_mismatch");
        var key = Keys[next++];
        // The independently approved workflow profile uses the fixed, typed DI Recordset
        // for both documents and service-owned objects such as reconciliations.
        if (plan.RecordsetOnly) return records[index];
        // Reuse one object for all eight GetByKey calls: actual SQL RCW peak fits 64.
        business ??= company!.BusinessObject(plan.Resource);
        bool found = key.ValueKind == JsonValueKind.String ? business.GetByCode(key.GetString()!) : business.GetByEntry(key.GetInt32());
        if (!found) throw SdkErrors.FromCode(company!.LastErrorCode(), "di_missing_object");
        // GetByKey(False) leaves old values unchanged; never access identity before True.
        if (key.ValueKind == JsonValueKind.String ? business.Code != key.GetString() : business.Entry != key.GetInt32())
            throw new DiAutomationFailure("di_object_identity_mismatch");
        return records[index];
    });
    internal void Cleanup()
    {
        Owner(); if (stage == Stage.Closed) return;
        stage = Stage.Closed;
        if (contacts.Values.Sum() == 14) throw new DiAutomationFailure("di_contact_budget", true);
        contacts["cleanup"] = 1;
        bool cleanupFailed = false;
        try { business?.Dispose(); } catch (Exception) { cleanupFailed = true; }
        if (company is not null)
        {
            try { if (company.Connected) company.Disconnect(); } catch (Exception) { cleanupFailed = true; }
            try { company.Dispose(); } catch (Exception) { cleanupFailed = true; }
        }
        if (cleanupFailed) throw new DiAutomationFailure("di_cleanup_failed", true);
    }
    public void Dispose() => Cleanup();
}
