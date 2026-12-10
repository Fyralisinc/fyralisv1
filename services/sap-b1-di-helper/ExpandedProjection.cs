using System.Globalization;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using SapB1DiHelper.V2;
namespace SapB1DiHelper.V3;

internal sealed class ExpandedProjection : IDisposable
{
    readonly JsonDocument manifest;
    readonly JsonDocument metadata;
    internal JsonElement Spec { get; }
    internal string Resource { get; }
    internal string Engine { get; }
    internal string Schema { get; }
    internal string Digest { get; }
    internal JsonElement[] Children => Spec.GetProperty("children").EnumerateArray().ToArray();
    internal int MetadataCount => Spec.GetProperty("fields").GetArrayLength()+Children.Sum(c=>c.GetProperty("fields").GetArrayLength());
    internal ExpandedProjection(string resource,string engine,string company,string digest)
    {
        if(engine is not ("sqlserver" or "hana") || !Regex.IsMatch(company,"^[A-Za-z_][A-Za-z0-9_]{0,127}$")) throw new DiAutomationFailure("di_profile_mismatch");
        byte[] bytes=Embedded("SapB1.expanded_schema_v3.json"); Digest=Convert.ToHexStringLower(SHA256.HashData(bytes));
        if(Digest!=digest) throw new DiAutomationFailure("di_manifest_mismatch");
        manifest=JsonDocument.Parse(bytes); metadata=JsonDocument.Parse(Embedded("SapB1.expanded_metadata_v3.json"));
        if(manifest.RootElement.GetProperty("profile_version").GetString()!="sap-b1-expanded-schema-v3" || !manifest.RootElement.GetProperty("resources").TryGetProperty(resource,out var spec)) throw new DiAutomationFailure("di_profile_mismatch");
        Spec=spec; Resource=resource; Engine=engine; Schema=engine=="sqlserver"?"dbo":company;
    }
    static byte[] Embedded(string name) { using var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name)??throw new DiAutomationFailure("di_manifest_unavailable");using MemoryStream bytes=new();stream.CopyTo(bytes);if(bytes.Length>2097152)throw new DiAutomationFailure("di_manifest_mismatch");return bytes.ToArray(); }
    internal string MetadataQuery => metadata.RootElement.GetProperty(Resource).GetProperty(Engine).GetString()!.Replace("{schema}",Schema,StringComparison.Ordinal);
    internal string IdentityQuery => Engine=="sqlserver"?"SELECT DB_NAME()":"SELECT DATABASE_NAME, CURRENT_SCHEMA FROM SYS.M_DATABASE";
    string Q(string value)=>Engine=="sqlserver"?"["+value+"]":"\""+value+"\"";
    JsonElement Field(JsonElement spec,string name)=>spec.GetProperty("fields").EnumerateArray().Single(f=>f.GetProperty("name").GetString()==name);
    string Binary(JsonElement spec,string name) { string c=Q(name);return Field(spec,name).GetProperty("kind").GetString()!="string"?c:Engine=="sqlserver"?"CONVERT(VARBINARY("+(Field(spec,name).GetProperty("length").GetInt32()*2)+"), "+c+")":"STRTOBIN("+c+", 'UTF-16BE')"; }
    internal JsonElement Key(JsonElement record)=>JsonSerializer.SerializeToElement(Spec.GetProperty("key").EnumerateArray().Select(k=>record.GetProperty(k.GetString()!).Clone()).ToArray());
    internal void ValidateKey(JsonElement key)
    {
        if(key.ValueKind!=JsonValueKind.Array || key.GetArrayLength()!=Spec.GetProperty("key").GetArrayLength())throw new DiAutomationFailure("di_invalid_key");
        int index=0;foreach(var k in Spec.GetProperty("key").EnumerateArray())
        {
            var f=Field(Spec,k.GetString()!);var v=key[index++];
            if(f.GetProperty("kind").GetString()=="integer") { if(!v.TryGetInt32(out int n)||n<(Resource=="SalesPersons"?-1:0))throw new DiAutomationFailure("di_invalid_key"); }
            else { if(v.ValueKind!=JsonValueKind.String)throw new DiAutomationFailure("di_invalid_key");string t=v.GetString()!;_=SdkTextCell.FromVariant(t);if(t.Length<1||t.Length>f.GetProperty("length").GetInt32()||t.Any(c=>c<32||c==127))throw new DiAutomationFailure("di_invalid_key"); }
        }
    }
    internal int CompareKeys(JsonElement a,JsonElement b)
    {
        ValidateKey(a);ValidateKey(b);for(int i=0;i<a.GetArrayLength();i++){int c=a[i].ValueKind==JsonValueKind.Number?a[i].GetInt32().CompareTo(b[i].GetInt32()):new UnicodeEncoding(Engine=="hana",false,true).GetBytes(a[i].GetString()!).AsSpan().SequenceCompareTo(new UnicodeEncoding(Engine=="hana",false,true).GetBytes(b[i].GetString()!));if(c!=0)return c;}return 0;
    }
    string Literal(JsonElement value) { if(value.ValueKind==JsonValueKind.Number)return value.GetInt32().ToString(CultureInfo.InvariantCulture);string hex=Convert.ToHexStringLower(new UnicodeEncoding(Engine=="hana",false,true).GetBytes(value.GetString()!));return Engine=="sqlserver"?"0x"+hex:"HEXTOBIN('"+hex+"')"; }
    string Query(JsonElement spec,string predicate,int limit)
    {
        List<string> columns=[];foreach(var f in spec.GetProperty("fields").EnumerateArray()) { string c=Q(f.GetProperty("name").GetString()!);string value=f.GetProperty("kind").GetString()=="date"?(Engine=="sqlserver"?"CONVERT(NVARCHAR(10), "+c+", 23)":"TO_NVARCHAR("+c+", 'YYYY-MM-DD')"):(Engine=="sqlserver"?"CAST("+c+" AS NVARCHAR(MAX))":"TO_NVARCHAR("+c+")");columns.Add(value);string flag="CASE WHEN "+c+" IS NULL THEN 1 ELSE 0 END";columns.Add(Engine=="sqlserver"?"CAST("+flag+" AS NVARCHAR(1))":"TO_NVARCHAR("+flag+")"); }
        return (Engine=="sqlserver"?"SELECT TOP ("+limit+")":"SELECT")+" "+string.Join(", ",columns)+" FROM "+Q(Schema)+"."+Q(spec.GetProperty("table").GetString()!)+predicate+" ORDER BY "+string.Join(", ",spec.GetProperty("key").EnumerateArray().Select(k=>Binary(spec,k.GetString()!)))+(Engine=="hana"?" LIMIT "+limit:"");
    }
    internal string HeaderQuery(JsonElement? after)
    {
        string predicate="";if(after is JsonElement key) { ValidateKey(key);var names=Spec.GetProperty("key").EnumerateArray().Select(k=>k.GetString()!).ToArray();List<string> groups=[];for(int i=0;i<names.Length;i++){List<string> terms=[];for(int j=0;j<=i;j++)terms.Add(Binary(Spec,names[j])+(j==i?" > ":" = ")+Literal(key[j]));groups.Add("("+string.Join(" AND ",terms)+")");}predicate=" WHERE ("+string.Join(" OR ",groups)+")"; }return Query(Spec,predicate,9);
    }
    internal string ChildQuery(JsonElement child,JsonElement[] keys)
    {
        if(keys.Length is <1 or >8)throw new DiAutomationFailure("di_invalid_key");List<string> groups=[];var names=child.GetProperty("parent_fields").EnumerateArray().Select(k=>k.GetString()!).ToArray();foreach(var key in keys){ValidateKey(key);groups.Add("("+string.Join(" AND ",names.Select((n,i)=>Binary(child,n)+" = "+Literal(key[i])))+")");}return Query(child," WHERE ("+string.Join(" OR ",groups)+")",129);
    }
    internal JsonElement Project(SdkTextCell[] cells, JsonElement? child = null)
    {
        JsonElement spec = child ?? Spec;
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
                        ComJson.String(writer, value, 262144); break;
                    case "enum":
                        if (!field.GetProperty("values").EnumerateArray().Any(v => v.GetString() == value)) throw new DiAutomationFailure("di_invalid_projection");
                        ComJson.String(writer, value, 262144); break;
                    case "integer":
                        if (!Regex.IsMatch(value, "^-?(?:0|[1-9][0-9]{0,9})$") || !int.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int integer)
                            || integer < field.GetProperty("minimum").GetInt32() || integer > field.GetProperty("maximum").GetInt32())
                            throw new DiAutomationFailure("di_invalid_projection");
                        writer.WriteNumberValue(integer); break;
                    case "date":
                        if (!DateOnly.TryParseExact(value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)
                            || date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) != value) throw new DiAutomationFailure("di_invalid_projection");
                        ComJson.String(writer, value, 262144); break;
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
    internal JsonElement Assemble(JsonElement header,Dictionary<string,List<JsonElement>> children)
    {
        using MemoryStream bytes=new();using(var writer=new Utf8JsonWriter(bytes)){writer.WriteStartObject();foreach(var prop in header.EnumerateObject()){writer.WritePropertyName(prop.Name);ComJson.Copy(writer,prop.Value,262144);}foreach(var child in Children){string name=child.GetProperty("property").GetString()!;writer.WritePropertyName(name);writer.WriteStartArray();foreach(var row in children[name])ComJson.Copy(writer,row,262144);writer.WriteEndArray();}writer.WriteEndObject();}using var parsed=JsonDocument.Parse(bytes.ToArray());return parsed.RootElement.Clone();
    }
    public void Dispose(){manifest.Dispose();metadata.Dispose();}
}
