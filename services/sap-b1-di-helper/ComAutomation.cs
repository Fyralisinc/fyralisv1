namespace SapB1DiHelper.V2;

// Internal automation boundary, never exposed as a method/property dispatcher over IPC.
internal enum BusinessKind
{
    Items = 4, BusinessPartners = 2, Orders = 17, Invoices = 13, IncomingPayments = 24,
    DeliveryNotes = 15, CreditNotes = 14, InternalReconciliations = 321, ProductionOrders = 202,
    InventoryGenEntries = 59, StockTransfers = 67, Warehouses = 64, InventoryCountings = 1470000065,
    InventoryPostings = 10000071, PurchaseOrders = 22, PurchaseDeliveryNotes = 20,
    PurchaseInvoices = 18, InventoryGenExits = 60,
}
internal enum QueryKind { Identity, Schema, Headers, Children }
internal enum OwnedComKind { Company, BusinessObject, Recordset, Fields, Field }

internal sealed class DiAutomationFailure(string condition, bool cleanupRequired = false) : Exception(condition)
{
    internal string Condition { get; } = condition;
    internal bool CleanupRequired { get; set; } = cleanupRequired;
}

internal sealed class ComWorkLedger(int recordsetRowLimit = 160, int eofLimit = 163, int cellLimit = 4096, int objectLimit = 64, bool expanded = false)
{
    internal bool Expanded => expanded;
    readonly Dictionary<string, int> counts = new(StringComparer.Ordinal);
    internal IReadOnlyDictionary<string, int> Counts => counts;
    void Event(string name, int limit)
    {
        int next = counts.GetValueOrDefault(name) + 1;
        if (next > limit) throw new DiAutomationFailure("di_nested_budget");
        counts[name] = next;
    }
    internal void Own() => Event("owned_rcws", expanded ? 524288 : objectLimit);
    internal void Activation() => Event("activations", 1);
    internal void ErrorCode() => Event("error_code_reads", 14);
    internal void PropertyRead() => Event("identity_property_reads", 16);
    internal void PropertySet() => Event("connection_property_sets", 7);
    internal void Row() => Event("recordset_rows", expanded ? 4096 : recordsetRowLimit);
    internal void Eof() => Event("eof_checks", expanded ? 4104 : eofLimit);
    internal void Move() => Event("move_next", expanded ? 4096 : recordsetRowLimit);
    internal void Cell() => Event("field_cells", expanded ? 524288 : cellLimit);
    internal void ColumnCount() => Event("column_count_reads", expanded ? 8 : 4);
    // Called by the owning automation wrapper for EACH owned underlying RCW release.
    internal void Release(OwnedComKind kind)
    {
        Event("release_calls", expanded ? 524288 : objectLimit);
        Event("release_" + kind, expanded ? 524288 : objectLimit);
    }
}

internal sealed class CompanyCredentials(string userName, string password)
{
    internal string UserName { get; } = userName;
    internal string Password { get; } = password;
    public override string ToString() => "[company credentials redacted]";
}

internal sealed record CompanyConnection(string Server, string SldServer, string CompanyDatabase, int DbServerType, string? TenantDatabase = null);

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

internal static class SdkErrors
{
    internal static DiAutomationFailure FromCode(int code, string fallback) => new(code switch
    {
        -107 or -8023 => "di_authentication_failed",
        -104 or -8007 or -8010 => "di_license_failed",
        -3000 or -3001 or -8018 => "di_permission_denied",
        -8004 or -8005 => "di_connection_lost",
        -8012 => "di_company_version_mismatch",
        -8021 => "di_timeout",
        _ => fallback
    });
}
