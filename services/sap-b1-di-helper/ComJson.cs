using System.Text;
using System.Text.Json;
namespace SapB1DiHelper.V2;

// Private JSON transport, not HTML. System.Text.Json's built-in encoders still
// escape supplementary-plane scalars; write validated JSON string tokens as UTF8.
internal static class ComJson
{
    internal static void String(Utf8JsonWriter writer, string value, int maximum = 4096)
    {
        _ = SdkTextCell.FromVariant(value, maximum); // Includes strict UTF16 validation.
        StringBuilder token = new("\"");
        foreach (char c in value)
            token.Append(c switch
            {
                '"' => "\\\"", '\\' => "\\\\", '\b' => "\\b", '\f' => "\\f",
                '\n' => "\\n", '\r' => "\\r", '\t' => "\\t",
                < ' ' => "\\u" + ((int)c).ToString("x4", System.Globalization.CultureInfo.InvariantCulture),
                _ => c.ToString()
            });
        token.Append('"'); writer.WriteRawValue(Encoding.UTF8.GetBytes(token.ToString()));
    }
    internal static void Copy(Utf8JsonWriter writer, JsonElement value, int maximum = 4096)
    {
        switch (value.ValueKind)
        {
            case JsonValueKind.Object:
                writer.WriteStartObject();
                foreach (var property in value.EnumerateObject()) { writer.WritePropertyName(property.Name); Copy(writer, property.Value, maximum); }
                writer.WriteEndObject(); break;
            case JsonValueKind.Array:
                writer.WriteStartArray(); foreach (var child in value.EnumerateArray()) Copy(writer, child, maximum); writer.WriteEndArray(); break;
            case JsonValueKind.String: String(writer, value.GetString()!, maximum); break;
            default: value.WriteTo(writer); break;
        }
    }
    internal static byte[] Serialize(object value, int maximum = 4096)
    {
        var element = JsonSerializer.SerializeToElement(value);
        using MemoryStream bytes = new();
        using (Utf8JsonWriter writer = new(bytes)) Copy(writer, element, maximum);
        return bytes.ToArray();
    }
}
