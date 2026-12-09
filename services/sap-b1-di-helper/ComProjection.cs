using System.Globalization;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace SapB1DiHelper.V2;

internal sealed class ComProjection : IDisposable
{
    readonly JsonDocument document;
    internal JsonElement Spec { get; }
    internal string Digest { get; }
    internal string Engine { get; }
    internal string Schema { get; }
    internal BusinessKind Resource { get; }
    internal string KeyName => Spec.GetProperty("key")[0].GetString()!;
    internal bool HasChildren => Spec.TryGetProperty("child", out _);
    internal bool RecordsetOnly { get; }
    internal int MetadataLimit { get; }
    internal bool TextHeaderKey => Spec.GetProperty("fields")[0].GetProperty("kind").GetString() == "string";
    internal bool TextChildOrdinal => Spec.GetProperty("child").GetProperty("fields")[1].GetProperty("kind").GetString() == "string";
    internal int RecordsetRowLimit { get; }
    internal int EofLimit { get; }
    internal int MinimumChildRows => Spec.GetProperty("child").TryGetProperty("minimum_rows", out var minimum) ? minimum.GetInt32() : 1;
    internal string ChildParentKey => Spec.GetProperty("child").GetProperty("key")[0].GetString()!;
    internal string ChildOrdinalKey => Spec.GetProperty("child").GetProperty("key")[1].GetString()!;
    internal int HeaderColumns => Spec.GetProperty("fields").GetArrayLength() * 2;
    internal int ChildColumns => Spec.GetProperty("child").GetProperty("fields").GetArrayLength() * 2;
    internal ComProjection(BusinessKind resource, string engine, string company, string? expectedDigest = null,
        string profileVersion = "sap-b1-real-schema-v2")
    {
        if (!Enum.IsDefined(resource) || engine is not ("sqlserver" or "hana") || !Regex.IsMatch(company, "^[A-Za-z_][A-Za-z0-9_]{0,127}$"))
            throw new DiAutomationFailure("di_profile_mismatch");
        var (file, projectionVersion, querySetVersion) = profileVersion switch
        {
            "sap-b1-real-schema-v2" => ("real_schema_v2.json", "sap-b1-four-resource-core-v2", "sap-b1-four-resource-select-v2"),
            "sap-b1-real-schema-collections-v1" => ("real_schema_collections_v1.json", "sap-b1-collections-core-v1", "sap-b1-collections-select-v1"),
            "sap-b1-real-schema-workflows-v1" => ("real_schema_workflows_v1.json", "sap-b1-workflows-core-v1", "sap-b1-workflows-select-v1"),
            _ => throw new DiAutomationFailure("di_profile_mismatch"),
        };
        RecordsetOnly = profileVersion == "sap-b1-real-schema-workflows-v1";
        MetadataLimit = RecordsetOnly ? 32 : profileVersion == "sap-b1-real-schema-collections-v1" ? 24 : 20;
        RecordsetRowLimit = RecordsetOnly ? 171 : profileVersion == "sap-b1-real-schema-collections-v1" ? 161 : 160;
        EofLimit = RecordsetOnly ? 175 : profileVersion == "sap-b1-real-schema-collections-v1" ? 165 : 163;
        using Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("SapB1." + file)
            ?? throw new DiAutomationFailure("di_manifest_unavailable");
        using MemoryStream bytes = new(); stream.CopyTo(bytes);
        if (bytes.Length > (RecordsetOnly ? 524288 : 131072)) throw new DiAutomationFailure("di_profile_mismatch");
        Digest = Convert.ToHexStringLower(SHA256.HashData(bytes.ToArray()));
        if (expectedDigest is not null && Digest != expectedDigest) throw new DiAutomationFailure("di_manifest_mismatch");
        document = JsonDocument.Parse(bytes.ToArray());
        if (document.RootElement.GetProperty("profile_version").GetString() != profileVersion
            || document.RootElement.GetProperty("projection_version").GetString() != projectionVersion
            || document.RootElement.GetProperty("query_set_version").GetString() != querySetVersion
            || document.RootElement.GetProperty("udf_policy").GetString() != "exclude_all_v2")
            throw new DiAutomationFailure("di_profile_mismatch");
        if (!document.RootElement.GetProperty("resources").TryGetProperty(resource.ToString(), out JsonElement spec))
            throw new DiAutomationFailure("di_profile_mismatch");
        Spec = spec;
        if (Spec.GetProperty("object_type").GetInt32() != (int)resource) throw new DiAutomationFailure("di_profile_mismatch");
        Resource = resource; Engine = engine; Schema = engine == "sqlserver" ? "dbo" : company;
    }
    string Template(string name) => Spec.GetProperty("queries").GetProperty(Engine).GetProperty("sdk_text").GetProperty(name).GetString()!;
    internal string MetadataQuery => Spec.GetProperty("metadata_queries").GetProperty(Engine).GetProperty("sdk_text").GetString()!
        .Replace("{schema}", Schema, StringComparison.Ordinal);
    internal string IdentityQuery => Engine == "sqlserver" ? "SELECT DB_NAME()" : "SELECT DATABASE_NAME, CURRENT_SCHEMA FROM SYS.M_DATABASE";
    internal string HeaderQuery(JsonElement? after)
    {
        string sql = Template(after is null ? "header_first" : "header_after").Replace("{schema}", Schema, StringComparison.Ordinal);
        if (after is JsonElement key)
        {
            ValidateKey(key);
            string literal = KeyLiteral(key);
            sql = sql.Replace("{cursor}", literal, StringComparison.Ordinal);
        }
        return sql;
    }
    internal string ChildQuery(JsonElement[] keys)
    {
        if (!HasChildren || keys.Length is < 1 or > 8) throw new DiAutomationFailure("di_profile_mismatch");
        foreach (var key in keys) ValidateKey(key);
        string[] literals = keys.Select(KeyLiteral).ToArray();
        if (literals.Distinct(StringComparer.Ordinal).Count() != keys.Length) throw new DiAutomationFailure("di_key_order_mismatch");
        return Template("children").Replace("{schema}", Schema, StringComparison.Ordinal)
            .Replace("{keys}", string.Join(", ", literals), StringComparison.Ordinal);
    }
    string KeyLiteral(JsonElement key) => key.ValueKind == JsonValueKind.Number
        ? key.GetInt32().ToString(CultureInfo.InvariantCulture)
        : Engine == "sqlserver" ? "0x" + Convert.ToHexStringLower(KeyBytes(key)) : "HEXTOBIN('" + Convert.ToHexStringLower(KeyBytes(key)) + "')";
    internal int CompareOrdinals(JsonElement left, JsonElement right)
    {
        return TextChildOrdinal
            ? KeyBytes(left).AsSpan().SequenceCompareTo(KeyBytes(right))
            : left.GetInt32().CompareTo(right.GetInt32());
    }
    internal JsonElement Key(JsonElement record) => record.GetProperty(KeyName).Clone();
    internal void ValidateKey(JsonElement key)
    {
        var field = Spec.GetProperty("fields")[0];
        if (field.GetProperty("kind").GetString() == "integer")
        {
            if (key.ValueKind != JsonValueKind.Number || !key.TryGetInt32(out int number) || number < 0) throw new DiAutomationFailure("di_invalid_key");
        }
        else
        {
            if (key.ValueKind != JsonValueKind.String) throw new DiAutomationFailure("di_invalid_key");
            string value = key.GetString()!;
            _ = SdkTextCell.FromVariant(value);
            if (value.Length is < 1 || value.Length > field.GetProperty("length").GetInt32() || value.Any(c => c < 32 || c == 127))
                throw new DiAutomationFailure("di_invalid_key");
        }
    }
    byte[] KeyBytes(JsonElement key) => new UnicodeEncoding(Engine == "hana", false, true).GetBytes(key.GetString()!);
    internal int CompareKeys(JsonElement left, JsonElement right)
    {
        ValidateKey(left); ValidateKey(right);
        return left.ValueKind == JsonValueKind.Number ? left.GetInt32().CompareTo(right.GetInt32()) : KeyBytes(left).AsSpan().SequenceCompareTo(KeyBytes(right));
    }
    internal JsonElement Project(SdkTextCell[] cells, bool child = false)
    {
        JsonElement spec = child ? Spec.GetProperty("child") : Spec;
        var fields = spec.GetProperty("fields");
        if (cells.Length != fields.GetArrayLength() * 2) throw new DiAutomationFailure("di_schema_mismatch");
        using MemoryStream bytes = new();
        using (Utf8JsonWriter writer = new(bytes))
        {
            writer.WriteStartObject(); int index = 0;
            foreach (var field in fields.EnumerateArray())
            {
                string name = field.GetProperty("name").GetString()!;
                string? value = cells[index++].WithNullFlag(cells[index++]);
                writer.WritePropertyName(name);
                if (value is null)
                {
                    if (!field.GetProperty("nullable").GetBoolean()) throw new DiAutomationFailure("di_invalid_projection");
                    writer.WriteNullValue(); continue;
                }
                switch (field.GetProperty("kind").GetString())
                {
                    case "string":
                        if (value.Length > field.GetProperty("length").GetInt32() || value.Contains('\0')
                            || (spec.GetProperty("key").EnumerateArray().Any(k => k.GetString() == name) && (value.Length == 0 || value.Any(c => c < 32 || c == 127))))
                            throw new DiAutomationFailure("di_invalid_projection");
                        ComJson.String(writer, value); break;
                    case "enum":
                        if (!field.GetProperty("values").EnumerateArray().Any(v => v.GetString() == value)) throw new DiAutomationFailure("di_invalid_projection");
                        ComJson.String(writer, value); break;
                    case "integer":
                        int minimum = field.GetProperty("minimum").GetInt32();
                        if (!Regex.IsMatch(value, minimum < 0 ? "^-?(?:0|[1-9][0-9]{0,9})$" : "^(?:0|[1-9][0-9]{0,9})$")
                            || !int.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int integer)
                            || integer < minimum || integer > field.GetProperty("maximum").GetInt32())
                            throw new DiAutomationFailure("di_invalid_projection");
                        writer.WriteNumberValue(integer); break;
                    case "date":
                        if (!DateOnly.TryParseExact(value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)
                            || date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) != value) throw new DiAutomationFailure("di_invalid_projection");
                        ComJson.String(writer, value); break;
                    case "decimal":
                        int integral = field.GetProperty("precision").GetInt32() - field.GetProperty("scale").GetInt32();
                        int scale = field.GetProperty("scale").GetInt32();
                        string pattern = "^-?(?:0|[1-9][0-9]{0," + (integral - 1) + "})(?:\\.[0-9]{1," + scale + "})?$";
                        if (!Regex.IsMatch(value, pattern)) throw new DiAutomationFailure("di_invalid_projection");
                        writer.WriteRawValue(value); break;
                    default: throw new DiAutomationFailure("di_profile_mismatch");
                }
            }
            writer.WriteEndObject();
        }
        using var parsed = JsonDocument.Parse(bytes.ToArray()); return parsed.RootElement.Clone();
    }
    internal JsonElement WithLines(JsonElement header, JsonElement[] lines)
    {
        if (!HasChildren || lines.Length < MinimumChildRows || lines.Length > 16) throw new DiAutomationFailure("di_child_limit");
        using MemoryStream bytes = new();
        using (Utf8JsonWriter writer = new(bytes))
        {
            writer.WriteStartObject(); foreach (var property in header.EnumerateObject()) { writer.WritePropertyName(property.Name); ComJson.Copy(writer, property.Value); }
            writer.WritePropertyName(Spec.GetProperty("child").GetProperty("property").GetString()!);
            writer.WriteStartArray(); foreach (var line in lines) ComJson.Copy(writer, line); writer.WriteEndArray(); writer.WriteEndObject();
        }
        using var parsed = JsonDocument.Parse(bytes.ToArray()); return parsed.RootElement.Clone();
    }
    public void Dispose() => document.Dispose();
}
