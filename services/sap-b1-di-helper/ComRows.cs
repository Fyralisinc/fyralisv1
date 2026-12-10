using System.Text;
namespace SapB1DiHelper.V2;

internal readonly struct SdkTextCell
{
    internal bool IsSqlNull { get; }
    internal string? Text { get; }
    SdkTextCell(bool isSqlNull, string? text) { IsSqlNull = isSqlNull; Text = text; }
    internal static SdkTextCell FromVariant(object? value, int maximum = 4096)
    {
        if (value is null or DBNull) return new(true, null);
        if (value is not string text || text.Length > maximum) throw new DiAutomationFailure("di_string_variant_required");
        try { _ = new UnicodeEncoding(false, false, true).GetByteCount(text); }
        catch (EncoderFallbackException) { throw new DiAutomationFailure("di_invalid_unicode"); }
        return new(false, text);
    }
    // SQL NULL is preserved as a tag, never guessed from an unsupported Variant.
    // Only the independently returned exact null flag can authorize semantic null.
    internal string? WithNullFlag(SdkTextCell flag)
    {
        if (flag.IsSqlNull || flag.Text is not ("0" or "1"))
            throw new DiAutomationFailure("di_null_flag_mismatch");
        if (flag.Text == "1")
        {
            if (IsSqlNull || Text == "") return null;
            throw new DiAutomationFailure("di_null_flag_mismatch");
        }
        if (IsSqlNull || Text is null) throw new DiAutomationFailure("di_null_flag_mismatch");
        return Text;
    }
    public override string ToString() => "[SDK text cell]";
}

internal static class ComRows
{
    // Shared production materializer, also used through the offline automation facade.
    // Fixed query plans supply expected ordinal count and a sentinel-inclusive row cap.
    internal static SdkTextCell[][] ReadAndRelease(IComRowset rows, int columns, int maximumRows, ComWorkLedger ledger)
    {
        DiAutomationFailure? primary = null;
        try
        {
            if (columns < 1 || columns > (ledger.Expanded ? 2048 : 48) || maximumRows < 1 || maximumRows > (ledger.Expanded ? 4096 : 160))
                throw new DiAutomationFailure("di_query_profile_mismatch");
            ledger.ColumnCount();
            if (rows.ColumnsCount != columns)
                throw new DiAutomationFailure("di_schema_mismatch");
            List<SdkTextCell[]> result = [];
            while (true)
            {
                ledger.Eof();
                if (rows.Eof) break;
                if (result.Count == maximumRows)
                    throw new DiAutomationFailure("di_row_limit");
                ledger.Row();
                SdkTextCell[] values = new SdkTextCell[columns];
                for (int ordinal = 0; ordinal < columns; ordinal++)
                {
                    ledger.Cell();
                    values[ordinal] = SdkTextCell.FromVariant(rows.Value(ordinal), ledger.Expanded ? 262144 : 4096);
                }
                result.Add(values);
                ledger.Move();
                rows.MoveNext();
            }
            return result.ToArray();
        }
        catch (DiAutomationFailure error)
        {
            primary = error;
            throw;
        }
        catch (Exception)
        {
            primary = new DiAutomationFailure("di_recordset_failed");
            throw primary;
        }
        finally
        {
            try { rows.Dispose(); }
            catch (Exception)
            {
                if (primary is not null) primary.CleanupRequired = true;
                else throw new DiAutomationFailure("di_release_failed", true);
            }
        }
    }
}
