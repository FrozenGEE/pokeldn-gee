using System.Reflection;

using PKHeX.Core;

// PKHeX holds its Mystery Gift cards inside PKHeX.Core. Cards that come out after the pinned
// PKHeX.Core package are loaded through PKHeX's public external database hook (RefreshMGDB), and
// their distribution windows are added to PKHeX's server-date table (which has no public setter).
static class ExtraGifts
{
    private const string ResourceName = "pokeldn-pkhex.extra-gifts.1614_ZA_Yveltal.wa9";

    public static void Load()
    {
        using var stream = typeof(ExtraGifts).Assembly.GetManifestResourceStream(ResourceName);
        if (stream is null)
            return;

        var folder = Path.Combine(Path.GetTempPath(), "pokeldn-pkhex-gifts", Environment.ProcessId.ToString());
        Directory.CreateDirectory(folder);
        var card = Path.Combine(folder, "1614_ZA_Yveltal.wa9");
        using (var file = File.Create(card))
            stream.CopyTo(file);

        EncounterEvent.RefreshMGDB(folder);

        // WA9 cards are date-restricted; PKHeX.Core 26.12.2's server-date list predates card 1614.
        var field = typeof(EncounterServerDate).GetField("WA9Gifts", BindingFlags.NonPublic | BindingFlags.Static);
        if (field?.GetValue(null) is Dictionary<int, DistributionWindow> gifts)
            gifts[1614] = new DistributionWindow(2026, 12, 10, 2027, 2, 5);
    }
}
