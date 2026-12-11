using System.Text;
using System.Text.Json;
using SapB1DiHelper.V2;
namespace SapB1DiHelper.V3;

// Read-only Recordset owner. Service-only SAP resources are not misrepresented as
// GetBusinessObject enums. Every query has its own permit at the protocol boundary.
internal sealed class ExpandedSession(IComActivationFactory factory,CompanyConnection connection,CompanyCredentials credentials,int version,ExpandedProjection plan)
{
    internal ComWorkLedger Work { get; }=new(expanded: true);
    IComCompany? company;
    JsonElement[] headers=[];
    readonly Dictionary<string,List<JsonElement>>[] children=new Dictionary<string,List<JsonElement>>[8];
    internal JsonElement[] Keys { get; private set; }=[];
    internal bool HasMore { get; private set; }
    internal void Connect(){company=factory.Activate(Work);int code=company.Connect(connection,credentials);if(code!=0)throw SdkErrors.FromCode(code,"di_connect_failed");}
    internal void Identity()
    {
        var rows=ComRows.ReadAndRelease(company!.Query(QueryKind.Identity,plan.IdentityQuery),plan.Engine=="hana"?2:1,1,Work);
        if(rows.Length!=1||rows[0][0].Text!=(plan.Engine=="hana"?connection.TenantDatabase:connection.CompanyDatabase)||(plan.Engine=="hana"&&rows[0][1].Text!=connection.CompanyDatabase)||company.CompanyDatabase!=connection.CompanyDatabase||company.CompanyVersion!=version)throw new DiAutomationFailure("di_identity_mismatch");
    }
    internal void Schema()=>ExpandedMetadata.Validate(plan,ComRows.ReadAndRelease(company!.Query(QueryKind.Schema,plan.MetadataQuery),9,plan.MetadataCount+1,Work));
    internal void Headers(JsonElement? after)
    {
        var rows=ComRows.ReadAndRelease(company!.Query(QueryKind.Headers,plan.HeaderQuery(after)),plan.Spec.GetProperty("fields").GetArrayLength()*2,9,Work);
        var projected=rows.Select(row=>plan.Project(row)).ToArray();JsonElement? previous=after;
        foreach(var record in projected){var key=plan.Key(record);if(previous is JsonElement before&&plan.CompareKeys(before,key)>=0)throw new DiAutomationFailure("di_key_order_mismatch");previous=key;}
        HasMore=projected.Length==9;headers=projected.Take(8).ToArray();Keys=headers.Select(plan.Key).ToArray();
        for(int i=0;i<headers.Length;i++)children[i]=plan.Children.ToDictionary(c=>c.GetProperty("property").GetString()!,_=>new List<JsonElement>());
    }
    internal void Children(JsonElement child)
    {
        if(Keys.Length==0)return;
        var rows=ComRows.ReadAndRelease(company!.Query(QueryKind.Children,plan.ChildQuery(child,Keys)),child.GetProperty("fields").GetArrayLength()*2,129,Work);
        if(rows.Length>128)throw new DiAutomationFailure("di_child_limit");
        HashSet<string> seen=[];string property=child.GetProperty("property").GetString()!;
        foreach(var cells in rows){var row=plan.Project(cells,child);var parent=JsonSerializer.SerializeToElement(child.GetProperty("parent_fields").EnumerateArray().Select(k=>row.GetProperty(k.GetString()!).Clone()).ToArray());int index=Array.FindIndex(Keys,k=>plan.CompareKeys(k,parent)==0);string identity=JsonSerializer.Serialize(child.GetProperty("key").EnumerateArray().Select(k=>row.GetProperty(k.GetString()!).Clone()).ToArray());if(index<0||!seen.Add(identity)||children[index][property].Count==16)throw new DiAutomationFailure("di_child_limit");children[index][property].Add(row);}
    }
    internal JsonElement[] Records()
    {
        var result=headers.Select((h,i)=>plan.Assemble(h,children[i])).ToArray();if(result.Sum(r=>Encoding.UTF8.GetByteCount(r.GetRawText()))>1048576)throw new DiAutomationFailure("di_page_limit");return result;
    }
    internal void Cleanup()
    {
        if(company is null)return;bool failed=false;try{if(company.Connected)company.Disconnect();}catch{failed=true;}try{company.Dispose();}catch{failed=true;}company=null;if(failed)throw new DiAutomationFailure("di_cleanup_failed",true);
    }
}
