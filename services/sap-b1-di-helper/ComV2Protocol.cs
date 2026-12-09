using System.Globalization;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;
namespace SapB1DiHelper.V2;

internal static class ComV2Protocol
{
    static string Text(JsonElement root, string name, int maximum = 1024)
    {
        var item = root.GetProperty(name);
        if (item.ValueKind != JsonValueKind.String || item.GetString() is not string value || value.Length is < 1 || value.Length > maximum || value.Contains('\0'))
            throw new DiAutomationFailure("di_profile_mismatch");
        _ = SdkTextCell.FromVariant(value); return value;
    }
    static void EqualsText(JsonElement request, string field, string expected) { if (Text(request, field) != expected) throw new DiAutomationFailure("di_profile_mismatch"); }
    static int Port(JsonElement root, string name)
    {
        int value = root.GetProperty(name).GetInt32();
        return value is >= 1 and <= 65535 ? value : throw new DiAutomationFailure("di_profile_mismatch");
    }
    internal static int Run(string[] args)
    {
        ComSession? session = null;
        VerifiedSdkRegistration? sdk = null;
        ComProjection? plan = null;
        bool cleaned = false;
        try
        {
            bool fixture = args[0] == "--automation-v2";
            int required = fixture ? 3 : 2;
            if (args.Length != required && !(args.Length == required + 2 && args[required] == "--trace" && Path.IsPathFullyQualified(args[required + 1])))
                throw new DiAutomationFailure("di_profile_mismatch");
            Trace trace = new(args.Length > required ? args[required + 1] : null);
            JsonElement request = Wire.Read(16384);
            Wire.Fields(request, "protocol", "command", "resource", "company_db", "server", "sld_server", "sld_port", "windows_identity_ref", "sdk_profile", "profile_version", "projection_version", "enumeration_version", "udf_policy", "consistency", "after", "projection_manifest_sha256");
            EqualsText(request, "protocol", "sap-b1-di-helper-v2"); EqualsText(request, "command", "prepareRead");
            string profileVersion = Text(request, "profile_version");
            var (projectionVersion, enumerationVersion) = profileVersion switch
            {
                "sap-b1-real-schema-v2" => ("sap-b1-four-resource-core-v2", "sap-b1-four-resource-select-v2"),
                "sap-b1-real-schema-collections-v1" => ("sap-b1-collections-core-v1", "sap-b1-collections-select-v1"),
                "sap-b1-real-schema-workflows-v1" => ("sap-b1-workflows-core-v1", "sap-b1-workflows-select-v1"),
                _ => throw new DiAutomationFailure("di_profile_mismatch"),
            };
            EqualsText(request, "projection_version", projectionVersion);
            EqualsText(request, "enumeration_version", enumerationVersion);
            EqualsText(request, "udf_policy", "exclude_all_v2");
            EqualsText(request, "consistency", fixture ? "immutable_fixture" : "owner_stable_extract");
            if (!Enum.TryParse(Text(request, "resource"), out BusinessKind resource) || !Enum.IsDefined(resource) || resource.ToString() != Text(request, "resource")) throw new DiAutomationFailure("di_profile_mismatch");
            string company = Text(request, "company_db"), sld = Host(Text(request, "sld_server"));
            var server = request.GetProperty("server"); string kind = Text(server, "db_server_type");
            bool hana = kind == "dst_HANADB";
            Wire.Fields(server, hana ? ["db_server_type", "host", "system_port", "tenant_database"] : ["db_server_type", "host"]);
            if (!hana && kind != "dst_MSSQL2019") throw new DiAutomationFailure("di_profile_mismatch");
            string host = Host(Text(server, "host"));
            string? tenant = hana ? Text(server, "tenant_database", 128) : null;
            if (tenant is not null && (!Regex.IsMatch(tenant, "^[A-Z_][A-Z0-9_]{0,127}$") || tenant == "SYSTEMDB")) throw new DiAutomationFailure("di_profile_mismatch");
            string endpoint = hana ? tenant + "@" + host + ":" + Port(server, "system_port").ToString(CultureInfo.InvariantCulture) : host;
            var connection = new CompanyConnection(endpoint, sld + ":" + Port(request, "sld_port").ToString(CultureInfo.InvariantCulture), company, hana ? 9 : 15, tenant);
            var profile = request.GetProperty("sdk_profile");
            Wire.Fields(profile, "b1_patch", "sdk_version", "bitness", "windows_version", "expected_company_version", "approved_manifest_sha256");
            _ = Text(profile, "b1_patch");
            int version = profile.GetProperty("expected_company_version").GetInt32();
            if (version <= 0) throw new DiAutomationFailure("di_profile_mismatch");
            SdkExpectation expected = new(Text(profile, "approved_manifest_sha256"), Text(profile, "sdk_version"), Text(profile, "windows_version"), profile.GetProperty("bitness").GetInt32(), Text(request, "windows_identity_ref"));
            JsonElement? after = request.GetProperty("after").ValueKind == JsonValueKind.Null ? null : request.GetProperty("after").Clone();
            plan = new(resource, hana ? "hana" : "sqlserver", company, Text(request, "projection_manifest_sha256"), profileVersion);
            if (after is JsonElement key) plan.ValidateKey(key);
            IComActivationFactory factory;
            FixtureComFactory? automation = null;
            if (fixture)
            {
                // Public SDK observation is independent of the provider payload.
                using var publicFixture = JsonDocument.Parse(LocalFiles.Read(args[1], 32768));
                var root = publicFixture.RootElement; Wire.Fields(root, "registration", "observation");
                var approved = SdkRegistrationVerifier.Parse(expected, System.Text.Encoding.UTF8.GetBytes(root.GetProperty("registration").GetRawText()));
                var observation = root.GetProperty("observation");
                Wire.Fields(observation, "clsid", "dll_path", "dll_sha256", "file_version", "os_version", "process_bitness", "dll_bitness", "threading_model", "per_user_override", "redirected", "reparse_path", "windows_identity_sid");
                sdk = SdkRegistrationVerifier.Verify(approved, new(Guid.Parse(Text(observation, "clsid")), Text(observation, "dll_path"), Text(observation, "dll_sha256"), Text(observation, "file_version"), Text(observation, "os_version"), observation.GetProperty("process_bitness").GetInt32(), observation.GetProperty("dll_bitness").GetInt32(), Text(observation, "threading_model"), observation.GetProperty("per_user_override").GetBoolean(), observation.GetProperty("redirected").GetBoolean(), observation.GetProperty("reparse_path").GetBoolean(), Text(observation, "windows_identity_sid")));
                if (!Path.IsPathFullyQualified(args[2])) throw new DiAutomationFailure("di_profile_mismatch");
                factory = automation = new(args[2], plan, after);
            }
            else
            {
                if (!OperatingSystem.IsWindows()) throw new DiAutomationFailure("di_platform_unsupported");
                sdk = WindowsSdkPreflight.Inspect(expected, LocalFiles.Read(args[1], 16384));
                factory = new WindowsComFactory(sdk);
            }
            Wire.SendV2(new { kind = "ready", protocol = "sap-b1-di-helper-v2", backend = fixture ? "automation_fixture" : "windows_com", projection_manifest_sha256 = plan.Digest, sdk_manifest_sha256 = expected.ManifestSha256 });
            var secret = Wire.Read(16384); Wire.Fields(secret, "kind", "user_name", "password"); EqualsText(secret, "kind", "credentials");
            session = new(factory, connection, new(Text(secret, "user_name"), Text(secret, "password")), version, plan);
            string next = "connect"; int sequence = 0, read = 0;
            while (!cleaned)
            {
                var permit = Wire.Read(1024); string phase = Text(permit, "permit");
                Wire.Fields(permit, phase == "read" ? ["permit", "sequence", "index"] : ["permit", "sequence"]);
                if (permit.GetProperty("sequence").GetInt32() != sequence++ || (phase != next && phase != "cleanup")) throw new DiAutomationFailure("di_phase_mismatch");
                trace.Event(phase);
                try
                {
                    switch (phase)
                    {
                        case "connect": session.Connect(); next = "identity"; break;
                        case "identity": session.Identity(); next = "schema"; break;
                        case "schema": session.Schema(); next = "headers"; break;
                        case "headers":
                            session.Headers(after); next = session.NeedsChildren ? "children" : session.Keys.Length > 0 ? "read" : "cleanup";
                            Wire.SendV2(new { kind = "ok", phase, keys = session.Keys, has_more = session.HasMore }); continue;
                        case "children": session.Children(); next = "read"; break;
                        case "read":
                            if (permit.GetProperty("index").GetInt32() != read) throw new DiAutomationFailure("di_phase_mismatch");
                            var record = session.Read(read++); if (read == session.Keys.Length) next = "cleanup";
                            Wire.SendV2(new { kind = "ok", phase, record }); continue;
                        case "cleanup":
                            cleaned = true; session.Cleanup();
                            Wire.SendV2(new { kind = "ok", phase, work = session.Work.Counts, local_work = automation?.LocalWork ?? new Dictionary<string, int>() }); continue;
                        default: throw new DiAutomationFailure("di_phase_mismatch");
                    }
                    Wire.SendV2(new { kind = "ok", phase });
                }
                catch (Exception error)
                {
                    next = "cleanup";
                    Wire.SendV2(new { kind = "error", condition = error is DiAutomationFailure safe ? safe.Condition : "di_sdk_call_failed", cleanup_required = error is DiAutomationFailure { CleanupRequired: true } || phase == "cleanup" });
                    if (cleaned) return 1;
                }
            }
            return 0;
        }
        catch (Exception error)
        {
            try { Wire.SendV2(new { kind = "error", condition = error is DiAutomationFailure safe ? safe.Condition : "di_protocol_failed", cleanup_required = session is not null && !cleaned }); } catch { }
            return 1;
        }
        finally
        {
            if (!cleaned && session is not null) { try { session.Cleanup(); } catch { } }
            sdk?.Dispose(); plan?.Dispose();
        }
    }
    static string Host(string host)
    {
        if (!Regex.IsMatch(host, "^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")) throw new DiAutomationFailure("di_profile_mismatch");
        return host;
    }
}
