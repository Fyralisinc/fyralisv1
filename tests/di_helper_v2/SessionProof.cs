using System.Text.Json;
using SapB1DiHelper.V2;

internal static class SessionProof
{
    static void Check(bool value) { if (!value) throw new Exception("session proof assertion"); }
    static void Refused(Action action, string condition)
    {
        try { action(); } catch (DiAutomationFailure error) { Check(error.Condition == condition); return; }
        throw new Exception("missing expected session refusal");
    }
    internal static int Run()
    {
        int passed = 0;
        void Case(string name, Action action) { action(); passed++; Console.WriteLine("PASS " + name); }
        foreach (string engine in new[] { "sqlserver", "hana" })
            foreach (BusinessKind resource in new[] { BusinessKind.Items, BusinessKind.BusinessPartners, BusinessKind.Orders, BusinessKind.Invoices })
                Case("production-session-" + engine + "-" + resource, () =>
                {
                    Fixture input = new(resource, engine);
                    using ComProjection plan = new(resource, engine, "SDK_FIXTURE_ALPHA", "01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4");
                    Factory factory = new(input);
                    using ComSession session = Create(factory, plan);
                    Prepare(session);
                    Check(!session.HasMore && session.Keys.Length == input.Keys.Length);
                    var records = Enumerable.Range(0, session.Keys.Length).Select(session.Read).ToArray();
                    session.Cleanup();
                    Check(factory.Company!.ObjectCreations == 1 && factory.Company.Business.IdentityReads == input.Keys.Length);
                    Check(factory.Company.Disconnects == 1 && session.Contacts["read"] == input.Keys.Length);
                    if (resource == BusinessKind.Items) Check(records[0].GetProperty("AvgPrice").GetRawText() == "1234567890123.123456");
                    if (resource is BusinessKind.Orders or BusinessKind.Invoices)
                    {
                        Check(records[0].GetProperty("DocumentLines").GetArrayLength() == 1);
                        Check(records[0].GetProperty("DocTotal").GetRawText() == "150.000001");
                        Check(records[0].GetProperty("DocEntry").GetInt32() == (resource == BusinessKind.Orders ? 7 : 9));
                    }
                });
        foreach (string engine in new[] { "sqlserver", "hana" })
            Case("collections-session-payment-allocation-and-on-account-" + engine, () =>
            {
                Fixture input = new(BusinessKind.IncomingPayments, engine);
                using ComProjection plan = new(BusinessKind.IncomingPayments, engine, "SDK_FIXTURE_ALPHA",
                    profileVersion: "sap-b1-real-schema-collections-v1");
                using ComSession session = Create(new Factory(input), plan);
                Prepare(session);
                var first = session.Read(0);
                Check(first.GetProperty("DocEntry").GetInt32() == 9 && first.GetProperty("DocNum").GetInt32() == 900);
                var application = first.GetProperty("PaymentInvoices")[0];
                Check(application.GetProperty("DocNum").GetInt32() == 9 && application.GetProperty("DocEntry").GetInt32() == 13);
                Check(application.GetProperty("SumApplied").GetRawText() == "50.125001");
                Check(session.Read(1).GetProperty("PaymentInvoices").GetArrayLength() == 0);
                session.Cleanup();
            });
        foreach (string engine in new[] { "sqlserver", "hana" })
            Case("production-session-eight-documents-128-lines-" + engine, () =>
            {
                Fixture input = new(BusinessKind.Orders, engine);
                input.Keys = Enumerable.Range(1, 8).Cast<object>().ToArray();
                input.Headers = Enumerable.Range(1, 8).Select(i => Pairs(i.ToString(), (1000 + i).ToString(), "I", "C-001", "2026-12-06", "USD", "150.000001", "1.000001", "2.000001", "N", "2026-12-06", "235959")).ToArray();
                input.Children = Enumerable.Range(1, 8).SelectMany(i => Enumerable.Range(0, 16).Select(line => Pairs(i.ToString(), line.ToString(), "A", "line", "1.000001", "0.100001", "USD"))).ToArray();
                using ComProjection plan = new(BusinessKind.Orders, engine, "SDK_FIXTURE_ALPHA"); Factory factory = new(input);
                using ComSession session = Create(factory, plan); Prepare(session);
                for (int i = 0; i < 8; i++) Check(session.Read(i).GetProperty("DocumentLines").GetArrayLength() == 16);
                session.Cleanup();
                Check(session.Contacts.Values.Sum() == 14 && session.Contacts["read"] == 8);
                Check(factory.Company!.ObjectCreations == 1 && factory.Company.Business.Reads == 8);
                Check(session.Work.Counts["recordset_rows"] == 156 && session.Work.Counts["field_cells"] == (engine == "hana" ? 2157 : 2156));
            });
        Case("canonical-UTF8-dense-Unicode-page-fits-and-true-overflow-refuses", () =>
        {
            string description = string.Concat(Enumerable.Repeat("🪷", 70));
            Fixture Input(int repeats)
            {
                Fixture input = new(BusinessKind.Orders, "sqlserver");
                input.Keys = Enumerable.Range(1, 8).Cast<object>().ToArray();
                input.Headers = Enumerable.Range(1, 8).Select(i => Pairs(i.ToString(), (1000 + i).ToString(), "I", "C-001", "2026-12-06", "USD", "150.000001", "1.000001", "2.000001", "N", "2026-12-06", "235959")).ToArray();
                input.Children = Enumerable.Range(1, 8).SelectMany(i => Enumerable.Range(0, 16).Select(line => Pairs(i.ToString(), line.ToString(), "A", string.Concat(Enumerable.Repeat("🪷", repeats)), "1.000001", "0.100001", "USD"))).ToArray();
                return input;
            }
            // Literal UTF8 line shape, independent of ComProjection serialization.
            string lineJson = "{\"DocEntry\":1,\"LineNum\":0,\"ItemCode\":\"A\",\"Dscription\":\"" + description + "\",\"Quantity\":1.000001,\"PriceBefDi\":0.100001,\"Currency\":\"USD\"}";
            Check(System.Text.Encoding.UTF8.GetByteCount(lineJson) * 128 + 8192 < 65536);
            using ComProjection plan = new(BusinessKind.Orders, "sqlserver", "SDK_FIXTURE_ALPHA");
            using (ComSession session = Create(new Factory(Input(70)), plan))
            {
                Prepare(session);
                for (int i = 0; i < 8; i++) Check(session.Read(i).GetProperty("DocumentLines")[0].GetProperty("Dscription").GetString() == description);
                session.Cleanup();
            }
            using ComSession oversized = Create(new Factory(Input(100)), plan);
            oversized.Connect(); oversized.Identity(); oversized.Schema(); oversized.Headers(null);
            Refused(oversized.Children, "di_page_limit"); oversized.Cleanup();
        });
        Case("HANA-wrong-tenant-same-schema-refusal-and-corrected", () =>
        {
            using ComProjection plan = new(BusinessKind.Items, "hana", "SDK_FIXTURE_ALPHA");
            Fixture wrong = new(BusinessKind.Items, "hana") { Tenant = "OTHER_TENANT" };
            using (ComSession session = Create(new Factory(wrong), plan))
            {
                session.Connect(); Refused(session.Identity, "di_identity_mismatch");
                Check(!session.Contacts.ContainsKey("schema") && !session.Contacts.ContainsKey("headers"));
                session.Cleanup();
            }
            using ComSession corrected = Create(new Factory(new(BusinessKind.Items, "hana")), plan);
            Prepare(corrected); Check(corrected.Read(0).GetProperty("ItemCode").GetString() == "A' सामग्री");
            corrected.Cleanup();
            Check(plan.IdentityQuery == "SELECT DATABASE_NAME, CURRENT_SCHEMA FROM SYS.M_DATABASE");
        });
        Case("GetByKey-false-never-reads-stale-identity-no-retry", () =>
        {
            Fixture input = new(BusinessKind.Items, "sqlserver") { MissingSecond = true };
            using ComProjection plan = new(BusinessKind.Items, "sqlserver", "SDK_FIXTURE_ALPHA"); Factory factory = new(input);
            using ComSession session = Create(factory, plan); Prepare(session); session.Read(0);
            Refused(() => session.Read(1), "di_missing_object"); Refused(() => session.Read(1), "di_phase_mismatch");
            Check(factory.Company!.Business.Reads == 2 && factory.Company.Business.IdentityReads == 1);
            session.Cleanup(); Check(factory.Company.Disconnects == 1);
        });
        Case("generated-column-refusal-and-identity-mismatch", () =>
        {
            Fixture input = new(BusinessKind.Items, "sqlserver"); input.Metadata[0][8] = "TRUE";
            using ComProjection plan = new(BusinessKind.Items, "sqlserver", "SDK_FIXTURE_ALPHA"); Factory factory = new(input);
            using ComSession session = Create(factory, plan); session.Connect(); session.Identity();
            Refused(session.Schema, "di_schema_mismatch"); session.Cleanup(); Check(factory.Company!.ObjectCreations == 0);
            using ComSession wrong = new(new Factory(new(BusinessKind.Items, "sqlserver")), new("db", "sld:40000", "OTHER", 15), new("u", "p"), 1000270, plan);
            wrong.Connect(); Refused(wrong.Identity, "di_identity_mismatch"); wrong.Cleanup();
        });
        Case("fixed-binary-keyset-and-namespace-no-SQL-interpolation", () =>
        {
            using ComProjection sql = new(BusinessKind.Items, "sqlserver", "SDK_FIXTURE_ALPHA");
            using ComProjection hana = new(BusinessKind.Items, "hana", "SDK_FIXTURE_ALPHA");
            JsonElement key = JsonSerializer.SerializeToElement("Ā");
            Check(sql.HeaderQuery(key).Contains("> 0x0001", StringComparison.Ordinal));
            Check(hana.HeaderQuery(key).Contains("> HEXTOBIN('0100')", StringComparison.Ordinal));
            Check(sql.HeaderQuery(null).Contains("[dbo].[OITM]", StringComparison.Ordinal));
            Check(hana.HeaderQuery(null).Contains("\"SDK_FIXTURE_ALPHA\".\"OITM\"", StringComparison.Ordinal));
            Check(!sql.HeaderQuery(JsonSerializer.SerializeToElement("'; DROP TABLE OITM;--")).Contains("DROP TABLE", StringComparison.Ordinal));
        });
        Case("cleanup-failure-visible-and-original-guard-survives", () =>
        {
            Fixture input = new(BusinessKind.Orders, "sqlserver") { FailDisconnect = true };
            using ComProjection plan = new(BusinessKind.Orders, "sqlserver", "SDK_FIXTURE_ALPHA"); Factory factory = new(input);
            ComSession session = Create(factory, plan); Prepare(session); session.Read(0);
            try { session.Cleanup(); throw new Exception("expected cleanup failure"); }
            catch (DiAutomationFailure error) { Check(error.Condition == "di_cleanup_failed" && error.CleanupRequired); }
            Check(factory.Company!.Disposed && factory.Company.Disconnects == 1);
        });
        return passed;
    }
    static ComSession Create(Factory factory, ComProjection plan) => new(factory, new("fixture", "sld:40000", "SDK_FIXTURE_ALPHA", plan.Engine == "hana" ? 9 : 15, plan.Engine == "hana" ? "TENANT_ALPHA" : null), new("fixture-user", "fixture-password"), 1000270, plan);
    static void Prepare(ComSession session) { session.Connect(); session.Identity(); session.Schema(); session.Headers(null); if (session.NeedsChildren) session.Children(); }
    static object?[] Pairs(params string?[] values) => values.SelectMany(v => new object?[] { v, v is null ? "1" : "0" }).ToArray();
    static object?[] Meta(string table, string name, string type, string length, string nullable = "TRUE", string precision = "0", string scale = "0")
        => [table, name, type, length, precision, scale, nullable, "TRUE", "FALSE"];

    sealed class Fixture
    {
        internal object?[][] Metadata, Headers, Children = [];
        internal object[] Keys;
        internal int HeaderColumns, ChildColumns = 14;
        internal bool MissingSecond, FailDisconnect;
        internal string Tenant = "TENANT_ALPHA";
        internal bool Hana;
        internal Fixture(BusinessKind resource, string engine)
        {
            Hana = engine == "hana";
            string date = engine == "hana" ? "DATE" : "DATETIME", integer = engine == "hana" ? "INTEGER" : "INT";
            if (resource == BusinessKind.Items)
            {
                HeaderColumns = 12; Keys = ["A' सामग्री", "a"];
                Headers = [Pairs("A' सामग्री", "नेपाल सामग्री", "Y", "2026-12-06", "93005", "1234567890123.123456"), Pairs("a", null, "N", null, null, null)];
                Metadata = [Meta("OITM", "ItemCode", "NVARCHAR", "50", "FALSE"), Meta("OITM", "ItemName", "NVARCHAR", "200"), Meta("OITM", "validFor", "VARCHAR", "1", "FALSE"), Meta("OITM", "UpdateDate", date, "8"), Meta("OITM", "UpdateTS", integer, "4"), Meta("OITM", "AvgPrice", "DECIMAL", "19", "TRUE", "19", "6")];
            }
            else if (resource == BusinessKind.BusinessPartners)
            {
                HeaderColumns = 10; Keys = ["C-001", "V-001"];
                Headers = [Pairs("C-001", "ग्राहक", "C", "2026-12-06", "5"), Pairs("V-001", null, "S", null, null)];
                Metadata = [Meta("OCRD", "CardCode", "NVARCHAR", "15", "FALSE"), Meta("OCRD", "CardName", "NVARCHAR", "200"), Meta("OCRD", "CardType", "VARCHAR", "1", "FALSE"), Meta("OCRD", "UpdateDate", date, "8"), Meta("OCRD", "UpdateTS", integer, "4")];
            }
            else if (resource == BusinessKind.IncomingPayments)
            {
                HeaderColumns = 18; ChildColumns = 12; Keys = [9, 10];
                Headers = [
                    Pairs("9", "900", "C", "C-001", "2026-12-06", "NPR", "N", "50.125001", "0"),
                    Pairs("10", "901", "C", "C-001", "2026-12-06", "NPR", "N", "1.000000", "0"),
                ];
                Children = [Pairs("9", "0", "13", "13", "50.125001", "0")];
                Metadata = [
                    Meta("ORCT", "DocEntry", integer, "4", "FALSE"), Meta("ORCT", "DocNum", integer, "4"),
                    Meta("ORCT", "DocType", "VARCHAR", "1"), Meta("ORCT", "CardCode", "NVARCHAR", "15"),
                    Meta("ORCT", "DocDate", date, "8"), Meta("ORCT", "DocCurr", "NVARCHAR", "3"),
                    Meta("ORCT", "Canceled", "VARCHAR", "1"), Meta("ORCT", "DocTotal", "DECIMAL", "19", "TRUE", "19", "6"),
                    Meta("ORCT", "DocTotalFC", "DECIMAL", "19", "TRUE", "19", "6"),
                    Meta("RCT2", "DocNum", integer, "4", "FALSE"), Meta("RCT2", "InvoiceId", integer, "4", "FALSE"),
                    Meta("RCT2", "DocEntry", integer, "4"), Meta("RCT2", "InvType", "NVARCHAR", "20"),
                    Meta("RCT2", "SumApplied", "DECIMAL", "19", "TRUE", "19", "6"),
                    Meta("RCT2", "AppliedFC", "DECIMAL", "19", "TRUE", "19", "6"),
                ];
            }
            else
            {
                bool invoice = resource == BusinessKind.Invoices; string table = invoice ? "OINV" : "ORDR", child = invoice ? "INV1" : "RDR1", entry = invoice ? "9" : "7";
                HeaderColumns = 24; Keys = [invoice ? 9 : 7];
                Headers = [Pairs(entry, "1007", invoice ? "S" : "I", "C-001", "2026-12-06", "USD", "150.000001", "1.000001", "2.000001", invoice ? "C" : "Y", "2026-12-06", "235959")];
                Children = [Pairs(entry, "0", invoice ? null : "A' सामग्री", "सेवा", "1.000001", "0.100001", "USD")];
                Metadata = [Meta(table, "DocEntry", integer, "4", "FALSE"), Meta(table, "DocNum", integer, "4"), Meta(table, "DocType", "VARCHAR", "1", "FALSE"), Meta(table, "CardCode", "NVARCHAR", "15"), Meta(table, "DocDate", date, "8"), Meta(table, "DocCur", "NVARCHAR", "3"), Meta(table, "DocTotal", "DECIMAL", "19", "TRUE", "19", "6"), Meta(table, "DocTotalFC", "DECIMAL", "19", "TRUE", "19", "6"), Meta(table, "DocTotalSy", "DECIMAL", "19", "TRUE", "19", "6"), Meta(table, "CANCELED", "VARCHAR", "1", "FALSE"), Meta(table, "UpdateDate", date, "8"), Meta(table, "UpdateTS", integer, "4"), Meta(child, "DocEntry", integer, "4", "FALSE"), Meta(child, "LineNum", integer, "4", "FALSE"), Meta(child, "ItemCode", "NVARCHAR", "50"), Meta(child, "Dscription", "NVARCHAR", "200"), Meta(child, "Quantity", "DECIMAL", "19", "TRUE", "19", "6"), Meta(child, "PriceBefDi", "DECIMAL", "19", "TRUE", "19", "6"), Meta(child, "Currency", "NVARCHAR", "3")];
            }
        }
    }
    sealed class Factory(Fixture input) : IComActivationFactory
    {
        internal Company? Company;
        public IComCompany Activate(ComWorkLedger ledger) { ledger.Activation(); Company = new(input, ledger); return Company; }
    }
    sealed class Company(Fixture input, ComWorkLedger ledger) : IComCompany
    {
        internal int ObjectCreations, Disconnects;
        internal bool Disposed;
        internal Business Business = new(input);
        public int Connect(CompanyConnection connection, CompanyCredentials credentials) { ledger.Own(); return 0; }
        public string CompanyDatabase => "SDK_FIXTURE_ALPHA";
        public int CompanyVersion => 1000270;
        public bool Connected => true;
        public int LastErrorCode() => 0;
        public IComBusinessObject BusinessObject(BusinessKind kind) { ObjectCreations++; ledger.Own(); Business.Ledger = ledger; return Business; }
        public IComRowset Query(QueryKind kind, string sql)
        {
            Check(sql.StartsWith("SELECT ", StringComparison.Ordinal) && !sql.Contains('{'));
            return kind switch
            {
                QueryKind.Identity => input.Hana ? new Rows(ledger, [[input.Tenant, "SDK_FIXTURE_ALPHA"]], 2) : new Rows(ledger, [["SDK_FIXTURE_ALPHA"]], 1),
                QueryKind.Schema => new Rows(ledger, input.Metadata, 9),
                QueryKind.Headers => new Rows(ledger, input.Headers, input.HeaderColumns),
                QueryKind.Children => new Rows(ledger, input.Children, input.ChildColumns),
                _ => throw new Exception("unexpected automation query")
            };
        }
        public void Disconnect() { Disconnects++; if (input.FailDisconnect) throw new Exception("vendor secret marker"); }
        public void Dispose() { Disposed = true; ledger.Release(OwnedComKind.Company); }
    }
    sealed class Business(Fixture input) : IComBusinessObject
    {
        internal ComWorkLedger? Ledger;
        internal int Reads, IdentityReads;
        object? current;
        bool Get(object key)
        {
            Reads++; if (input.MissingSecond && Reads == 2) return false;
            if (!input.Keys.Contains(key)) return false;
            current = key; return true;
        }
        public bool GetByCode(string code) => Get(code);
        public bool GetByEntry(int entry) => Get(entry);
        public string Code { get { IdentityReads++; return (string)current!; } }
        public int Entry { get { IdentityReads++; return (int)current!; } }
        public void Dispose() => Ledger!.Release(OwnedComKind.BusinessObject);
    }
    sealed class Rows : IComRowset
    {
        readonly ComWorkLedger ledger;
        readonly object?[][] values;
        readonly int columns;
        int position;
        internal Rows(ComWorkLedger ledger, object?[][] values, int columns) { this.ledger = ledger; this.values = values; this.columns = columns; ledger.Own(); }
        public int ColumnsCount => columns;
        public bool Eof => position == values.Length;
        public object? Value(int ordinal) => values[position][ordinal];
        public void MoveNext() => position++;
        public void Dispose() => ledger.Release(OwnedComKind.Recordset);
    }
}
