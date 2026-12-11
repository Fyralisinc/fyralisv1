using System.Text.Json;
using SapB1DiHelper.V2;
namespace SapB1DiHelper.V3;

// Provider-free facade. The production projection, query texts, materializer,
// phase protocol and ownership ledger are identical to the Windows COM path.
internal sealed class ExpandedFixtureFactory(string directory,ExpandedProjection plan,JsonElement? after):IComActivationFactory
{
    public IComCompany Activate(ComWorkLedger ledger){ledger.Activation();ledger.Own();return new Company(directory,plan,after,ledger);}
    sealed class Company(string directory,ExpandedProjection plan,JsonElement? after,ComWorkLedger ledger):IComCompany
    {
        JsonDocument? document;JsonElement root;bool connected;JsonElement[] selected=[];
        public int Connect(CompanyConnection connection,CompanyCredentials credentials){document=JsonDocument.Parse(LocalFiles.Read(Path.Combine(directory,plan.Resource+".json"),4194304));root=document.RootElement;Wire.Fields(root,"company_db","tenant_database","company_version","metadata","headers","children");connected=true;return 0;}
        public string CompanyDatabase=>root.GetProperty("company_db").GetString()!;
        public int CompanyVersion=>root.GetProperty("company_version").GetInt32();
        public bool Connected=>connected;
        public int LastErrorCode()=>0;
        object?[][] Rows(JsonElement rows,int columns,int maximum){if(rows.ValueKind!=JsonValueKind.Array||rows.GetArrayLength()>maximum)throw new DiAutomationFailure("di_fixture_invalid");return rows.EnumerateArray().Select(r=>{if(r.ValueKind!=JsonValueKind.Array||r.GetArrayLength()!=columns)throw new DiAutomationFailure("di_fixture_invalid");return r.EnumerateArray().Select(v=>v.ValueKind switch{JsonValueKind.Null=>null,JsonValueKind.String=>(object?)v.GetString(),_=>v.Clone()}).ToArray();}).ToArray();}
        JsonElement Key(object?[] row,JsonElement spec,string property){var fields=spec.GetProperty("fields").EnumerateArray().ToArray();return JsonSerializer.SerializeToElement(spec.GetProperty(property).EnumerateArray().Select(k=>{int index=Array.FindIndex(fields,f=>f.GetProperty("name").GetString()==k.GetString());if(row[index*2]is not string value)throw new DiAutomationFailure("di_fixture_invalid");return fields[index].GetProperty("kind").GetString()=="integer"?JsonSerializer.SerializeToElement(int.Parse(value,System.Globalization.CultureInfo.InvariantCulture)):JsonSerializer.SerializeToElement(value);}).ToArray());}
        public IComRowset Query(QueryKind kind,string sql)
        {
            object?[][] rows;int columns;
            if(kind==QueryKind.Identity){if(sql!=plan.IdentityQuery)throw new DiAutomationFailure("di_fixture_invalid");rows=plan.Engine=="hana"?[[root.GetProperty("tenant_database").GetString(),CompanyDatabase]]:[[CompanyDatabase]];columns=plan.Engine=="hana"?2:1;}
            else if(kind==QueryKind.Schema){if(sql!=plan.MetadataQuery)throw new DiAutomationFailure("di_fixture_invalid");rows=Rows(root.GetProperty("metadata"),9,plan.MetadataCount+1);columns=9;}
            else if(kind==QueryKind.Headers){if(sql!=plan.HeaderQuery(after))throw new DiAutomationFailure("di_fixture_invalid");columns=plan.Spec.GetProperty("fields").GetArrayLength()*2;var candidates=Rows(root.GetProperty("headers"),columns,32).Select(r=>(row:r,key:Key(r,plan.Spec,"key"))).Where(p=>after is null||plan.CompareKeys(p.key,after.Value)>0).OrderBy(p=>p.key,Comparer<JsonElement>.Create(plan.CompareKeys)).Take(9).ToArray();rows=candidates.Select(p=>p.row).ToArray();selected=candidates.Take(8).Select(p=>p.key).ToArray();}
            else{var child=plan.Children.SingleOrDefault(c=>sql==plan.ChildQuery(c,selected));if(child.ValueKind==JsonValueKind.Undefined)throw new DiAutomationFailure("di_fixture_invalid");columns=child.GetProperty("fields").GetArrayLength()*2;rows=Rows(root.GetProperty("children").GetProperty(child.GetProperty("property").GetString()!),columns,512).Where(r=>selected.Any(k=>plan.CompareKeys(k,Key(r,child,"parent_fields"))==0)).Take(129).ToArray();}
            ledger.Own();return new Rowset(rows,columns,ledger);
        }
        public IComBusinessObject BusinessObject(BusinessKind kind)=>throw new DiAutomationFailure("di_profile_mismatch");
        public void Disconnect()=>connected=false;
        public void Dispose(){document?.Dispose();ledger.Release(OwnedComKind.Company);}
    }
    sealed class Rowset(object?[][]rows,int columns,ComWorkLedger ledger):IComRowset
    {
        int index;public int ColumnsCount=>columns;public bool Eof=>index==rows.Length;public object? Value(int ordinal)=>rows[index][ordinal];public void MoveNext()=>index++;public void Dispose()=>ledger.Release(OwnedComKind.Recordset);
    }
}
