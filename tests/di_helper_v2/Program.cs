using System.Security.Cryptography;
using System.Text.Json;
using SapB1DiHelper.V2;

static class Proof
{
    static int passed;
    static void Check(bool condition) { if (!condition) throw new Exception("offline assertion failed"); }
    static void Case(string name, Action action)
    {
        action(); passed++; Console.WriteLine("PASS " + name);
    }
    static DiAutomationFailure Refused(Action action, string condition)
    {
        try { action(); } catch (DiAutomationFailure error) { Check(error.Condition == condition); return error; }
        throw new Exception("expected fixed refusal");
    }
    static int Main()
    {
        Case("exact-string-values-owner-release", () =>
        {
            ComWorkLedger ledger = new();
            FakeRowset rows = new(ledger, [["1234567890123.123456", "0"], ["", "1"]]);
            SdkTextCell[][] actual = ComRows.ReadAndRelease(rows, 2, 2, ledger);
            Check(actual[0][0].WithNullFlag(actual[0][1]) == "1234567890123.123456");
            Check(actual[1][0].WithNullFlag(actual[1][1]) is null);
            Check(ledger.Counts["recordset_rows"] == 2 && ledger.Counts["field_cells"] == 4);
            Check(ledger.Counts["move_next"] == 2 && ledger.Counts["eof_checks"] == 3);
            Check(ledger.Counts["release_calls"] == 1 && rows.Releases == 1);
        });
        Case("reject-double-without-coercion-and-correct", () =>
        {
            ComWorkLedger ledger = new(); FakeRowset rows = new(ledger, [[1.25]]);
            Refused(() => ComRows.ReadAndRelease(rows, 1, 1, ledger), "di_string_variant_required");
            Check(rows.Releases == 1);
            Check(ComRows.ReadAndRelease(new FakeRowset(new(), [["1.25"]]), 1, 1, new())[0][0].Text == "1.25");
        });
        Case("SQL-null-needs-exact-null-flag", () =>
        {
            FakeRowset rows = new(new(), [[DBNull.Value, "1"]]);
            var cells = ComRows.ReadAndRelease(rows, 2, 1, new());
            Check(cells[0][0].IsSqlNull && cells[0][0].WithNullFlag(cells[0][1]) is null);
            Refused(() => cells[0][0].WithNullFlag(SdkTextCell.FromVariant("0")), "di_null_flag_mismatch");
            Refused(() => SdkTextCell.FromVariant("known-text").WithNullFlag(cells[0][1]), "di_null_flag_mismatch");
            Refused(() => default(SdkTextCell).WithNullFlag(SdkTextCell.FromVariant("0")), "di_null_flag_mismatch");
            Check(rows.Releases == 1);
        });
        Case("empty-and-sentinel-cap", () =>
        {
            Check(ComRows.ReadAndRelease(new FakeRowset(new(), []), 2, 9, new()).Length == 0);
            FakeRowset rows = new(new(), [["a"], ["b"]]);
            Refused(() => ComRows.ReadAndRelease(rows, 1, 1, new()), "di_row_limit"); Check(rows.Releases == 1);
        });
        Case("wrong-column-count-and-correction", () =>
        {
            FakeRowset rows = new(new(), [["a"]]);
            Refused(() => ComRows.ReadAndRelease(rows, 2, 1, new()), "di_schema_mismatch"); Check(rows.Releases == 1);
            Check(ComRows.ReadAndRelease(new FakeRowset(new(), [["a", "b"]]), 2, 1, new()).Length == 1);
        });
        Case("global-row-budget-across-queries", () =>
        {
            ComWorkLedger ledger = new();
            ComRows.ReadAndRelease(new FakeRowset(ledger, Enumerable.Range(0, 160).Select(_ => new object?[] { "x" }).ToArray()), 1, 160, ledger);
            FakeRowset extra = new(ledger, [["x"]]);
            Refused(() => ComRows.ReadAndRelease(extra, 1, 1, ledger), "di_nested_budget"); Check(extra.Releases == 1);
        });
        Case("release-failure-preserves-primary", () =>
        {
            FakeRowset rows = new(new(), [[1.25]]) { FailRelease = true };
            var error = Refused(() => ComRows.ReadAndRelease(rows, 1, 1, new()), "di_string_variant_required"); Check(error.CleanupRequired && rows.Releases == 1);
            FakeRowset valid = new(new(), [["1.25"]]) { FailRelease = true };
            Check(Refused(() => ComRows.ReadAndRelease(valid, 1, 1, new()), "di_release_failed").CleanupRequired);
        });
        Case("strict-UTF16-text-refusal-and-corrected-Unicode", () =>
        {
            FakeRowset invalid = new(new(), [["\uD800"]]);
            Refused(() => ComRows.ReadAndRelease(invalid, 1, 1, new()), "di_invalid_unicode");
            Check(invalid.Releases == 1);
            Check(ComRows.ReadAndRelease(new FakeRowset(new(), [["नेपाल 🪷"]]), 1, 1, new())[0][0].Text == "नेपाल 🪷");
        });
        Case("closed-SDK-manifest-digest-and-registration", () =>
        {
            var manifest = new Dictionary<string, object>
            {
                ["schema_version"] = "sap-b1-sdk-registration-v2",
                ["progid"] = "SAPbobsCOM.Company",
                ["clsid"] = "11111111-1111-1111-1111-111111111111",
                ["dll_path"] = @"C:\SDK\SAPbobsCOM.dll",
                ["dll_sha256"] = new string('a', 64),
                ["file_version"] = "10.0.270.0",
                ["sdk_version"] = "sdk-fixture",
                ["windows_version"] = "windows-fixture",
                ["os_version"] = "10.0.19045.0",
                ["bitness"] = 64,
                ["threading_model"] = "Both",
                ["windows_identity_ref"] = "fixture-windows",
                ["windows_identity_sid"] = "S-1-5-21-111-222-333-1001"
            };
            byte[] bytes = JsonSerializer.SerializeToUtf8Bytes(manifest);
            SdkExpectation expected = new(Convert.ToHexStringLower(SHA256.HashData(bytes)), "sdk-fixture", "windows-fixture", 64, "fixture-windows");
            var approved = SdkRegistrationVerifier.Parse(expected, bytes);
            var actual = new SdkSnapshot(approved.Clsid, approved.DllPath, new string('a', 64), "10.0.270.0", "10.0.19045.0", 64, 64, "Both", false, WindowsIdentitySid: "S-1-5-21-111-222-333-1001");
            using var verified = SdkRegistrationVerifier.Verify(approved, actual);
            Check(verified.Registration == approved);
            Refused(() => SdkRegistrationVerifier.Parse(expected with { ManifestSha256 = new string('0', 64) }, bytes), "di_sdk_manifest_mismatch");
            foreach (var bad in new[] { actual with { PerUserOverride = true }, actual with { WindowsIdentitySid = "S-1-5-21-111-222-333-2001" }, actual with { Redirected = true }, actual with { ReparsePath = true }, actual with { ProcessBitness = 32 }, actual with { DllBitness = 32 }, actual with { DllSha256 = new string('b', 64) }, actual with { ThreadingModel = "Free" }, actual with { FileVersion = "10.0.271.0" } })
                Refused(() => SdkRegistrationVerifier.Verify(approved, bad), "di_sdk_registration_mismatch");
            Refused(() => SdkRegistrationVerifier.Parse(expected with { WindowsIdentityRef = "other-worker" }, bytes), "di_sdk_profile_mismatch");
            manifest["arbitrary_setting"] = "denied";
            byte[] unknown = JsonSerializer.SerializeToUtf8Bytes(manifest);
            Refused(() => SdkRegistrationVerifier.Parse(expected with { ManifestSha256 = Convert.ToHexStringLower(SHA256.HashData(unknown)) }, unknown), "di_sdk_manifest_mismatch");
            using var corrected = SdkRegistrationVerifier.Verify(approved, actual);
        });
        Case("combined-header-child-and-SQL-RCW-budgets", () =>
        {
            ComWorkLedger ledger = new();
            object?[][] Data(int rows, int columns) => Enumerable.Range(0, rows).Select(_ => Enumerable.Repeat<object?>("field", columns).ToArray()).ToArray();
            ComRows.ReadAndRelease(new FakeRowset(ledger, Data(1, 1)), 1, 1, ledger);
            ComRows.ReadAndRelease(new FakeRowset(ledger, Data(20, 9)), 9, 20, ledger);
            var headers = ComRows.ReadAndRelease(new FakeRowset(ledger, Data(9, 24)), 24, 9, ledger);
            var children = ComRows.ReadAndRelease(new FakeRowset(ledger, Data(128, 14)), 14, 129, ledger);
            Check(headers.Take(8).Count() == 8 && children.Length == 128);
            Check(ledger.Counts["recordset_rows"] == 158 && ledger.Counts["move_next"] == 158);
            Check(ledger.Counts["eof_checks"] == 162 && ledger.Counts["field_cells"] == 2189);
            // Four Recordsets already released. Exact SQL wrapper worst case adds
            // 48 ordinal Field RCWs, four Fields collections, ONE cached business RCW, one Company.
            for (int i = 0; i < 48; i++) ledger.Release(OwnedComKind.Field);
            for (int i = 0; i < 4; i++) ledger.Release(OwnedComKind.Fields);
            for (int i = 0; i < 1; i++) ledger.Release(OwnedComKind.BusinessObject);
            ledger.Release(OwnedComKind.Company);
            Check(ledger.Counts["release_calls"] == 58);
            for (int i = 0; i < 6; i++) ledger.Release(OwnedComKind.Field);
            Refused(() => ledger.Release(OwnedComKind.Field), "di_nested_budget");
        });
        passed += SessionProof.Run();
        Console.WriteLine($"OFFLINE shared production rowset proof: {passed} passed; no Windows/SDK qualification");
        return 0;
    }

    sealed class FakeRowset(ComWorkLedger ledger, object?[][] values) : IComRowset
    {
        readonly int owner = Environment.CurrentManagedThreadId;
        int position;
        internal int Releases { get; private set; }
        internal bool FailRelease { get; init; }
        void Owner() => Check(owner == Environment.CurrentManagedThreadId);
        public int ColumnsCount { get { Owner(); return values.Length == 0 ? 2 : values[0].Length; } }
        public bool Eof { get { Owner(); return position == values.Length; } }
        public object? Value(int ordinal) { Owner(); return values[position][ordinal]; }
        public void MoveNext() { Owner(); position++; }
        public void Dispose()
        {
            Owner(); Releases++; Check(Releases == 1); ledger.Release(OwnedComKind.Recordset);
            if (FailRelease) throw new Exception("secret vendor text must not escape");
        }
    }
}
