using System.Runtime.InteropServices;
using System.Runtime.Versioning;
namespace SapB1DiHelper.V2;

[SupportedOSPlatform("windows")]
internal sealed class WindowsComFactory(VerifiedSdkRegistration sdk) : IComActivationFactory
{
    public IComCompany Activate(ComWorkLedger ledger)
    {
        if (!OperatingSystem.IsWindows()) throw new DiAutomationFailure("di_platform_unsupported");
        if (sdk.LockedDll is null || Thread.CurrentThread.GetApartmentState() != ApartmentState.STA)
            throw new DiAutomationFailure("di_sdk_profile_mismatch");
        try
        {
            WindowsSdkPreflight.RevalidateBeforeActivation(sdk);
            ledger.Activation();
            var type = Type.GetTypeFromCLSID(sdk.Registration.Clsid, true)!;
            object raw = Activator.CreateInstance(type) ?? throw new DiAutomationFailure("di_sdk_unavailable");
            return new WindowsCompany(raw, ledger);
        }
        catch (DiAutomationFailure) { throw; }
        catch (Exception) { throw new DiAutomationFailure("di_sdk_unavailable"); }
    }
}

[SupportedOSPlatform("windows")]
internal sealed class ComLifetime(ComWorkLedger ledger)
{
    readonly int owner = Environment.CurrentManagedThreadId;
    readonly List<(object Value, OwnedComKind Kind)> objects = [];
    internal void AssertOwner()
    {
        if (Environment.CurrentManagedThreadId != owner) throw new DiAutomationFailure("di_thread_mismatch", true);
    }
    readonly HashSet<object> active = new(ReferenceEqualityComparer.Instance);
    internal void Own(object value, OwnedComKind kind)
    {
        AssertOwner();
        if (!Marshal.IsComObject(value) || !active.Add(value)) throw new DiAutomationFailure("di_sdk_identity_mismatch");
        // Repeated RCW identity is rejected, never independently released twice.
        objects.Add((value, kind)); ledger.Own();
    }
    internal void Release(object value)
    {
        AssertOwner();
        if (!active.Remove(value)) return;
        var owned = objects.Last(item => ReferenceEquals(item.Value, value));
        try { ledger.Release(owned.Kind); Marshal.FinalReleaseComObject(value); }
        catch (DiAutomationFailure error) { error.CleanupRequired = true; throw; }
        catch (Exception) { throw new DiAutomationFailure("di_release_failed", true); }
    }
    internal void ReleaseAll()
    {
        AssertOwner();
        bool failed = false;
        foreach (var item in objects.AsEnumerable().Reverse())
        {
            try { Release(item.Value); } catch (Exception) { failed = true; }
        }
        if (failed) throw new DiAutomationFailure("di_release_failed", true);
    }
}

[SupportedOSPlatform("windows")]
internal sealed class WindowsCompany : IComCompany
{
    readonly dynamic raw;
    readonly ComWorkLedger ledger;
    readonly ComLifetime lifetime;
    internal WindowsCompany(object value, ComWorkLedger ledger)
    {
        raw = value; this.ledger = ledger; lifetime = new(ledger); lifetime.Own(value, OwnedComKind.Company);
    }
    internal static int Integer(object? value) => value is int number ? number : throw new DiAutomationFailure("di_sdk_type_mismatch");
    internal static bool Boolean(object? value) => value is bool boolean ? boolean : throw new DiAutomationFailure("di_sdk_type_mismatch");
    internal static string Text(object? value) => value is string text ? text : throw new DiAutomationFailure("di_sdk_type_mismatch");
    internal T Call<T>(Func<T> action, string condition = "di_sdk_call_failed")
    {
        lifetime.AssertOwner();
        try { return action(); }
        catch (DiAutomationFailure) { throw; }
        catch (Exception) { throw Failure(condition); }
    }
    internal DiAutomationFailure Failure(string fallback)
    {
        int code;
        try { code = LastErrorCode(); } catch (Exception) { return new(fallback); }
        return new(code switch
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
    public int Connect(CompanyConnection connection, CompanyCredentials credentials) => Call(() =>
    {
        if (connection.DbServerType is not (9 or 15)
            || new[] { credentials.UserName, credentials.Password }.Any(s => s.Length is < 1 or > 1024 || s.Contains('\0')))
            throw new DiAutomationFailure("di_credentials_mismatch");
        ledger.PropertySet(); raw.Server = connection.Server;
        ledger.PropertySet(); raw.SLDServer = connection.SldServer;
        ledger.PropertySet(); raw.CompanyDB = connection.CompanyDatabase;
        ledger.PropertySet(); raw.DbServerType = connection.DbServerType;
        ledger.PropertySet(); raw.UseTrusted = false;
        ledger.PropertySet(); raw.UserName = credentials.UserName;
        ledger.PropertySet(); raw.Password = credentials.Password;
        // SLD-managed database credentials only. No DbUserName/DbPassword fallback.
        return Integer((object?)raw.Connect());
    }, "di_connect_failed");
    public string CompanyDatabase => Call(() => { ledger.PropertyRead(); return Text((object?)raw.CompanyDB); });
    public int CompanyVersion => Call(() => { ledger.PropertyRead(); return Integer((object?)raw.Version); });
    public bool Connected => Call(() => { ledger.PropertyRead(); return Boolean((object?)raw.Connected); });
    public int LastErrorCode() { lifetime.AssertOwner(); ledger.ErrorCode(); return Integer((object?)raw.GetLastErrorCode()); }
    public IComBusinessObject BusinessObject(BusinessKind kind) => Call<IComBusinessObject>(() =>
    {
        if (kind is not (BusinessKind.Items or BusinessKind.BusinessPartners or BusinessKind.Orders or BusinessKind.Invoices))
            throw new DiAutomationFailure("di_profile_mismatch");
        object value = raw.GetBusinessObject((int)kind); lifetime.Own(value, OwnedComKind.BusinessObject);
        return new WindowsBusiness(this, value, kind, lifetime, ledger);
    });
    public IComRowset Query(QueryKind kind, string fixedSql) => Call<IComRowset>(() =>
    {
        // fixedSql comes only from the embedded manifest/closed metadata builders.
        // There is no SQL argument in the public helper command protocol.
        ledger.PropertyRead();
        bool hana = Integer((object?)raw.DbServerType) switch { 9 => true, 15 => false, _ => throw new DiAutomationFailure("di_sdk_type_mismatch") };
        object value = raw.GetBusinessObject(hana ? 301 : 300); lifetime.Own(value, OwnedComKind.Recordset);
        try
        {
            dynamic rowset = value; rowset.DoQuery(fixedSql);
            return hana ? new WindowsHanaRows(this, value, lifetime) : new WindowsSqlRows(this, value, lifetime);
        }
        catch (Exception error)
        {
            DiAutomationFailure failure = error as DiAutomationFailure ?? Failure("di_query_failed");
            try { lifetime.Release(value); } catch (Exception) { failure.CleanupRequired = true; }
            throw failure;
        }
    }, "di_query_failed");
    public void Disconnect() => Call(() => { raw.Disconnect(); return true; }, "di_cleanup_failed");
    public void Dispose() => lifetime.ReleaseAll();
}

[SupportedOSPlatform("windows")]
internal sealed class WindowsBusiness(WindowsCompany company, object value, BusinessKind kind, ComLifetime lifetime, ComWorkLedger ledger) : IComBusinessObject
{
    readonly dynamic raw = value;
    public bool GetByCode(string code) => company.Call(() =>
    {
        if (kind is not (BusinessKind.Items or BusinessKind.BusinessPartners)) throw new DiAutomationFailure("di_key_type_mismatch");
        return WindowsCompany.Boolean((object?)raw.GetByKey(code));
    }, "di_object_read_failed");
    public bool GetByEntry(int entry) => company.Call(() =>
    {
        if (kind is not (BusinessKind.Orders or BusinessKind.Invoices)) throw new DiAutomationFailure("di_key_type_mismatch");
        return WindowsCompany.Boolean((object?)raw.GetByKey(entry));
    }, "di_object_read_failed");
    public string Code => company.Call(() =>
    {
        ledger.PropertyRead();
        return kind switch
        {
            BusinessKind.Items => WindowsCompany.Text((object?)raw.ItemCode),
            BusinessKind.BusinessPartners => WindowsCompany.Text((object?)raw.CardCode),
            _ => throw new DiAutomationFailure("di_key_type_mismatch")
        };
    });
    public int Entry => company.Call(() =>
    {
        ledger.PropertyRead();
        if (kind is not (BusinessKind.Orders or BusinessKind.Invoices)) throw new DiAutomationFailure("di_key_type_mismatch");
        return WindowsCompany.Integer((object?)raw.DocEntry);
    });
    public void Dispose() => lifetime.Release((object)raw);
}

[SupportedOSPlatform("windows")]
internal sealed class WindowsHanaRows(WindowsCompany company, object value, ComLifetime lifetime) : IComRowset
{
    readonly dynamic raw = value;
    public int ColumnsCount => company.Call(() => WindowsCompany.Integer((object?)raw.ColumnsCount));
    public bool Eof => company.Call(() => WindowsCompany.Boolean((object?)raw.EoF));
    public object? Value(int ordinal) => company.Call<object?>(() => raw.GetColumnValue(ordinal));
    public void MoveNext() => company.Call(() => { raw.MoveNext(); return true; });
    public void Dispose() => lifetime.Release((object)raw);
}

[SupportedOSPlatform("windows")]
internal sealed class WindowsSqlRows(WindowsCompany company, object value, ComLifetime lifetime) : IComRowset
{
    readonly dynamic raw = value;
    object? fields;
    readonly List<object> cached = [];
    public int ColumnsCount => company.Call(() =>
    {
        if (fields is null) { fields = raw.Fields; lifetime.Own(fields, OwnedComKind.Fields); }
        dynamic collection = fields;
        return WindowsCompany.Integer((object?)collection.Count);
    });
    public bool Eof => company.Call(() => WindowsCompany.Boolean((object?)raw.EoF));
    public object? Value(int ordinal) => company.Call<object?>(() =>
    {
        // ComRows validates the exact expected column count before any Field RCW is acquired.
        // Cache each approved ordinal once; never release a Field once per cell.
        if (fields is null || ordinal < 0 || ordinal > cached.Count) throw new DiAutomationFailure("di_schema_mismatch");
        if (ordinal == cached.Count)
        {
            dynamic collection = fields;
            object cachedField = collection.Item(ordinal); lifetime.Own(cachedField, OwnedComKind.Field); cached.Add(cachedField);
        }
        dynamic selected = cached[ordinal]; return selected.Value;
    });
    public void MoveNext() => company.Call(() => { raw.MoveNext(); return true; });
    public void Dispose()
    {
        bool failed = false;
        foreach (object field in cached.AsEnumerable().Reverse())
            try { lifetime.Release(field); } catch (Exception) { failed = true; }
        if (fields is not null) try { lifetime.Release(fields); } catch (Exception) { failed = true; }
        try { lifetime.Release((object)raw); } catch (Exception) { failed = true; }
        if (failed) throw new DiAutomationFailure("di_release_failed", true);
    }
}
