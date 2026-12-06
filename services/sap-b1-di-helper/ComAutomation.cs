namespace SapB1DiHelper.V2;

// Internal automation boundary, never exposed as a method/property dispatcher over IPC.
internal enum BusinessKind { Items = 4, BusinessPartners = 2, Orders = 17, Invoices = 13 }
internal enum QueryKind { Identity, Schema, Headers, Children }
internal enum OwnedComKind { Company, BusinessObject, Recordset, Fields, Field }

internal sealed class DiAutomationFailure(string condition, bool cleanupRequired = false) : Exception(condition)
{
    internal string Condition { get; } = condition;
    internal bool CleanupRequired { get; set; } = cleanupRequired;
}

internal sealed class ComWorkLedger
{
    readonly Dictionary<string, int> counts = new(StringComparer.Ordinal);
    internal IReadOnlyDictionary<string, int> Counts => counts;
    void Event(string name, int limit)
    {
        int next = counts.GetValueOrDefault(name) + 1;
        if (next > limit) throw new DiAutomationFailure("di_nested_budget");
        counts[name] = next;
    }
    internal void Own() => Event("owned_rcws", 64);
    internal void Activation() => Event("activations", 1);
    internal void ErrorCode() => Event("error_code_reads", 14);
    internal void PropertyRead() => Event("identity_property_reads", 16);
    internal void PropertySet() => Event("connection_property_sets", 7);
    internal void Row() => Event("recordset_rows", 160);
    internal void Eof() => Event("eof_checks", 163);
    internal void Move() => Event("move_next", 160);
    internal void Cell() => Event("field_cells", 4096);
    internal void ColumnCount() => Event("column_count_reads", 4);
    // Called by the owning automation wrapper for EACH owned underlying RCW release.
    internal void Release(OwnedComKind kind)
    {
        Event("release_calls", 64);
        Event("release_" + kind, 64);
    }
}

internal sealed class CompanyCredentials(string userName, string password)
{
    internal string UserName { get; } = userName;
    internal string Password { get; } = password;
    public override string ToString() => "[company credentials redacted]";
}

internal sealed record CompanyConnection(string Server, string SldServer, string CompanyDatabase, int DbServerType);

internal interface IComActivationFactory
{
    // Production implementation requires completed pinned, read-only SDK preflight.
    IComCompany Activate(ComWorkLedger ledger);
}

internal interface IComCompany : IDisposable
{
    int Connect(CompanyConnection connection, CompanyCredentials credentials);
    string CompanyDatabase { get; }
    int CompanyVersion { get; }
    bool Connected { get; }
    int LastErrorCode();
    IComRowset Query(QueryKind kind, string fixedSql);
    IComBusinessObject BusinessObject(BusinessKind kind);
    void Disconnect();
}

internal interface IComBusinessObject : IDisposable
{
    bool GetByCode(string code);
    bool GetByEntry(int entry);
    string Code { get; }
    int Entry { get; }
}

internal interface IComRowset : IDisposable
{
    int ColumnsCount { get; }
    bool Eof { get; }
    // Retain the actual COM Variant type: no Convert.ToString/Double/Decimal coercion.
    object? Value(int ordinal);
    void MoveNext();
}
