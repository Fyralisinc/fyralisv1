using System.Globalization;
using System.Text.Json;
using SapB1DiHelper.V2;
namespace SapB1DiHelper.V3;

internal static class ExpandedMetadata
{
    internal static void Validate(ExpandedProjection plan, SdkTextCell[][] rows)
    {
        Dictionary<(string Table, string Column), (JsonElement Field, string[] Keys)> expected = [];
        void Table(JsonElement spec)
        {
            string table = spec.GetProperty("table").GetString()!;
            string[] keys = spec.GetProperty("key").EnumerateArray().Select(k => k.GetString()!).ToArray();
            foreach (var field in spec.GetProperty("fields").EnumerateArray()) expected.Add((table, field.GetProperty("name").GetString()!), (field, keys));
        }
        Table(plan.Spec); foreach(var child in plan.Children) Table(child);
        if (rows.Length != expected.Count) throw new DiAutomationFailure("di_schema_mismatch");
        HashSet<(string, string)> seen = [];
        foreach (var row in rows)
        {
            if (row.Length != 9 || row.Any(v => v.IsSqlNull || v.Text is null)) throw new DiAutomationFailure("di_schema_mismatch");
            string[] values = row.Select(v => v.Text!).ToArray();
            var key = (values[0], values[1]);
            if (!seen.Add(key) || !expected.TryGetValue(key, out var spec)) throw new DiAutomationFailure("di_schema_mismatch");
            int Number(int index) => int.TryParse(values[index], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int number)
                ? number : throw new DiAutomationFailure("di_schema_mismatch");
            bool Flag(int index) => values[index] switch { "TRUE" => true, "FALSE" => false, _ => throw new DiAutomationFailure("di_schema_mismatch") };
            bool nullable = Flag(6), unique = Flag(7), generated = Flag(8);
            if (!unique || generated || (spec.Keys.Contains(values[1], StringComparer.Ordinal) && nullable)
                || !spec.Field.GetProperty("engine_types").GetProperty(plan.Engine).EnumerateArray().Any(type => type.GetString() == values[2]))
                throw new DiAutomationFailure("di_schema_mismatch");
            if (spec.Field.TryGetProperty("length", out var length) && Number(3) != length.GetInt32()) throw new DiAutomationFailure("di_schema_mismatch");
            if (spec.Field.GetProperty("kind").GetString() == "decimal"
                && (Number(4) != spec.Field.GetProperty("precision").GetInt32() || Number(5) != spec.Field.GetProperty("scale").GetInt32()))
                throw new DiAutomationFailure("di_schema_mismatch");
        }
    }
}
