using System.Diagnostics;
using System.Reflection.PortableExecutable;
using System.Runtime.Versioning;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace SapB1DiHelper.V2;

internal sealed record SdkExpectation(string ManifestSha256, string SdkVersion, string WindowsVersion, int Bitness, string WindowsIdentityRef);
internal sealed record SdkRegistration(Guid Clsid, string DllPath, string DllSha256, string FileVersion,
    string SdkVersion, string WindowsVersion, string OsVersion, int Bitness, string ThreadingModel,
    string WindowsIdentityRef, string WindowsIdentitySid);
internal sealed record SdkSnapshot(Guid Clsid, string DllPath, string DllSha256, string FileVersion,
    string OsVersion, int ProcessBitness, int DllBitness, string ThreadingModel, bool PerUserOverride,
    bool Redirected = false, bool ReparsePath = false, string WindowsIdentitySid = "");

internal sealed class VerifiedSdkRegistration(SdkRegistration registration) : IDisposable
{
    internal SdkRegistration Registration { get; } = registration;
    internal Stream? LockedDll { get; set; }
    public void Dispose() { LockedDll?.Dispose(); LockedDll = null; }
}

internal static class SdkRegistrationVerifier
{
    static readonly string[] Fields = ["schema_version", "progid", "clsid", "dll_path", "dll_sha256", "file_version", "sdk_version", "windows_version", "os_version", "bitness", "threading_model", "windows_identity_ref", "windows_identity_sid"];
    internal static SdkRegistration Parse(SdkExpectation expected, byte[] bytes)
    {
        try
        {
            if (bytes.Length is < 1 or > 16384 || !Regex.IsMatch(expected.ManifestSha256, "^[0-9a-f]{64}$")
                || Convert.ToHexStringLower(SHA256.HashData(bytes)) != expected.ManifestSha256)
                throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            using var parsed = JsonDocument.Parse(bytes, new JsonDocumentOptions { MaxDepth = 4 });
            var root = parsed.RootElement;
            if (root.ValueKind != JsonValueKind.Object) throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            var names = root.EnumerateObject().Select(p => p.Name).ToArray();
            if (names.Length != Fields.Length || !names.ToHashSet().SetEquals(Fields)) throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            string Text(string name)
            {
                var item = root.GetProperty(name);
                if (item.ValueKind != JsonValueKind.String || item.GetString() is not string value || value.Length is < 1 or > 4096 || value.Contains('\0'))
                    throw new DiAutomationFailure("di_sdk_manifest_mismatch");
                return value;
            }
            if (Text("schema_version") != "sap-b1-sdk-registration-v2" || Text("progid") != "SAPbobsCOM.Company")
                throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            int bitness = root.GetProperty("bitness").GetInt32();
            string model = Text("threading_model"), hash = Text("dll_sha256"), path = Text("dll_path");
            if (bitness is not (32 or 64) || !Guid.TryParse(Text("clsid"), out Guid clsid) || clsid == Guid.Empty
                || model is not ("Apartment" or "Both") || !Regex.IsMatch(hash, "^[0-9a-f]{64}$")
                || !Regex.IsMatch(path, "^[A-Za-z]:\\\\") || path.Contains("\\..\\", StringComparison.Ordinal))
                throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            string fileVersion = Text("file_version"), osVersion = Text("os_version");
            if (!Version.TryParse(fileVersion, out Version? file) || file.ToString() != fileVersion
                || !Version.TryParse(osVersion, out Version? os) || os.ToString() != osVersion)
                throw new DiAutomationFailure("di_sdk_manifest_mismatch");
            var value = new SdkRegistration(clsid, path, hash, fileVersion, Text("sdk_version"), Text("windows_version"), osVersion, bitness, model, Text("windows_identity_ref"), Text("windows_identity_sid"));
            if (value.SdkVersion != expected.SdkVersion || value.WindowsVersion != expected.WindowsVersion || value.Bitness != expected.Bitness || value.WindowsIdentityRef != expected.WindowsIdentityRef
                || !Regex.IsMatch(value.WindowsIdentitySid, "^S-1-(?:[0-9]+-){1,14}[0-9]+$"))
                throw new DiAutomationFailure("di_sdk_profile_mismatch");
            return value;
        }
        catch (DiAutomationFailure) { throw; }
        catch (Exception) { throw new DiAutomationFailure("di_sdk_manifest_mismatch"); }
    }
    internal static VerifiedSdkRegistration Verify(SdkRegistration approved, SdkSnapshot actual)
    {
        if (actual.PerUserOverride || actual.Redirected || actual.ReparsePath || actual.Clsid != approved.Clsid
            || !StringComparer.OrdinalIgnoreCase.Equals(actual.DllPath, approved.DllPath)
            || actual.DllSha256 != approved.DllSha256 || actual.FileVersion != approved.FileVersion
            || actual.OsVersion != approved.OsVersion || actual.ProcessBitness != approved.Bitness
            || actual.DllBitness != approved.Bitness || actual.ThreadingModel != approved.ThreadingModel
            || actual.WindowsIdentitySid != approved.WindowsIdentitySid)
            throw new DiAutomationFailure("di_sdk_registration_mismatch");
        return new VerifiedSdkRegistration(approved);
    }
}

[SupportedOSPlatform("windows")]
internal static class WindowsSdkPreflight
{
    sealed record RegistrySnapshot(Guid Clsid, string Path, string ThreadingModel, bool PerUserOverride, bool Redirected);
    static RegistrySnapshot ReadRegistry(SdkRegistration approved)
    {
        RegistryView view = approved.Bitness == 64 ? RegistryView.Registry64 : RegistryView.Registry32;
        using var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
        using var user = RegistryKey.OpenBaseKey(RegistryHive.CurrentUser, view);
        using var overrideProgid = user.OpenSubKey(@"Software\Classes\SAPbobsCOM.Company", false);
        using var overrideClsid = user.OpenSubKey(@"Software\Classes\CLSID\" + approved.Clsid.ToString("B"), false);
        using var progid = machine.OpenSubKey(@"Software\Classes\SAPbobsCOM.Company\CLSID", false);
        using var clsidKey = machine.OpenSubKey(@"Software\Classes\CLSID\" + approved.Clsid.ToString("B"), false);
        using var server = clsidKey?.OpenSubKey("InprocServer32", false);
        if (progid?.GetValue(null, null, RegistryValueOptions.DoNotExpandEnvironmentNames) is not string clsidText
            || !Guid.TryParse(clsidText, out Guid clsid)
            || server?.GetValue(null, null, RegistryValueOptions.DoNotExpandEnvironmentNames) is not string path
            || server.GetValue("ThreadingModel", null, RegistryValueOptions.DoNotExpandEnvironmentNames) is not string model)
            throw new DiAutomationFailure("di_sdk_unavailable");
        bool redirected = false;
        foreach (string name in new[] { "TreatAs", "AutoTreatAs", "AutoConvertTo", "LocalServer32", "LocalServer" })
        {
            using var redirect = clsidKey!.OpenSubKey(name, false);
            redirected |= redirect is not null;
        }
        foreach (string name in new[] { "AppID", "RemoteServerName", "LocalService", "DllSurrogate" })
            redirected |= clsidKey!.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames) is not null;
        return new(clsid, path.Trim('"'), model, overrideProgid is not null || overrideClsid is not null, redirected);
    }
    static void PlainPath(string path)
    {
        if (!Path.IsPathFullyQualified(path)) throw new DiAutomationFailure("di_sdk_registration_mismatch");
        FileSystemInfo? item = new FileInfo(path);
        while (item is not null)
        {
            if ((item.Attributes & FileAttributes.ReparsePoint) != 0) throw new DiAutomationFailure("di_sdk_registration_mismatch");
            item = item switch { FileInfo file => file.Directory, DirectoryInfo directory => directory.Parent, _ => null };
        }
    }
    static SdkSnapshot Observe(SdkRegistration approved, FileStream pinned)
    {
        RegistrySnapshot registry = ReadRegistry(approved);
        if (registry.PerUserOverride || registry.Redirected || !Regex.IsMatch(registry.Path, "^[A-Za-z]:\\\\")
            || !StringComparer.OrdinalIgnoreCase.Equals(Path.GetFullPath(registry.Path), approved.DllPath))
            throw new DiAutomationFailure("di_sdk_registration_mismatch");
        PlainPath(registry.Path);
        pinned.Position = 0;
        string hash = Convert.ToHexStringLower(SHA256.HashData(pinned)); pinned.Position = 0;
        int dllBitness;
        using (var pe = new PEReader(pinned, PEStreamOptions.LeaveOpen))
            dllBitness = pe.PEHeaders.CoffHeader.Machine switch { Machine.Amd64 => 64, Machine.I386 => 32, _ => 0 };
        var version = FileVersionInfo.GetVersionInfo(registry.Path);
        string fileVersion = new Version(version.FileMajorPart, version.FileMinorPart, version.FileBuildPart, version.FilePrivatePart).ToString();
        using WindowsIdentity identity = WindowsIdentity.GetCurrent();
        string sid = identity.User?.Value ?? throw new DiAutomationFailure("di_windows_identity_mismatch");
        return new(registry.Clsid, registry.Path, hash, fileVersion, Environment.OSVersion.Version.ToString(),
            Environment.Is64BitProcess ? 64 : 32, dllBitness, registry.ThreadingModel, registry.PerUserOverride, registry.Redirected,
            WindowsIdentitySid: sid);
    }
    internal static VerifiedSdkRegistration Inspect(SdkExpectation expected, byte[] manifestBytes)
    {
        if (!OperatingSystem.IsWindows()) throw new DiAutomationFailure("di_platform_unsupported");
        var approved = SdkRegistrationVerifier.Parse(expected, manifestBytes);
        FileStream? pinned = null;
        try
        {
            PlainPath(approved.DllPath);
            pinned = new FileStream(approved.DllPath, FileMode.Open, FileAccess.Read, FileShare.Read);
            if (pinned.Length is < 1 or > 268435456) throw new DiAutomationFailure("di_sdk_registration_mismatch");
            var verified = SdkRegistrationVerifier.Verify(approved, Observe(approved, pinned));
            verified.LockedDll = pinned; pinned = null; return verified;
        }
        catch (DiAutomationFailure) { throw; }
        catch (Exception) { throw new DiAutomationFailure("di_sdk_registration_mismatch"); }
        finally { pinned?.Dispose(); }
    }
    internal static void RevalidateBeforeActivation(VerifiedSdkRegistration sdk)
    {
        if (sdk.LockedDll is not FileStream locked) throw new DiAutomationFailure("di_sdk_registration_mismatch");
        try { using var observed = SdkRegistrationVerifier.Verify(sdk.Registration, Observe(sdk.Registration, locked)); }
        catch (DiAutomationFailure) { throw; }
        catch (Exception) { throw new DiAutomationFailure("di_sdk_registration_mismatch"); }
        // Registry reads are not atomic with COM activation. This worker requires a
        // trusted local installation/service identity; hostile local administrators
        // remain outside the process boundary, even with the locked DLL and reread.
    }
}
