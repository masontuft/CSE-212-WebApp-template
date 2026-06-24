using NUnit.Framework;
using System.Reflection;

[TestFixture]
public class TeacherFunctionalTests
{
    private static IReadOnlyList<Type> _playlistTypes = DiscoverPlaylistTypes();

    private static IReadOnlyList<Type> DiscoverPlaylistTypes()
    {
        var testAssembly = typeof(TeacherFunctionalTests).Assembly;

        return testAssembly
            .GetReferencedAssemblies()
            .Select(Assembly.Load)
            .Append(testAssembly)
            .DistinctBy(assembly => assembly.FullName)
            .SelectMany(GetLoadableTypes)
            .Where(type =>
                typeof(IPlaylist).IsAssignableFrom(type) &&
                type.IsClass &&
                !type.IsAbstract &&
                type.Name != nameof(NoDataStructurePlaylist))
            .OrderBy(type => type.Name)
            .ToArray();
    }

    private static IEnumerable<Type> GetLoadableTypes(Assembly assembly)
    {
        try
        {
            return assembly.GetTypes();
        }
        catch (ReflectionTypeLoadException ex)
        {
            return ex.Types.Where(type => type is not null)!;
        }
    }

    public static IEnumerable<TestCaseData> PlaylistInstances()
    {
        return _playlistTypes.Select(type =>
            new TestCaseData((IPlaylist)Activator.CreateInstance(type)!)
                .SetName($"{{m}}_{type.Name}"));
    }

    private static void VerifyOrder(IPlaylist playlist, List<string> songs)
    {
        Assert.That(playlist.Length(), Is.EqualTo(songs.Count));
        foreach (var title in songs)
        {
            var song = playlist.PlayNext();
            Assert.NotNull(song);
            Assert.That(song.Title, Is.EqualTo(title));
        }
        Assert.Null(playlist.PlayNext());
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherAddSong(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherRemoveSong(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.RemoveSong(new Song { Title = "When I'm Gonna Give You Up", Artist = "Rick Astley" }));
        Assert.False(playlist.RemoveSong(new Song { Title = "When I'm Gonna Give You Up", Artist = "Rick Astley" }));
        VerifyOrder(playlist, ["Never Gonna Give You Up", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherRemoveSongFirst(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.RemoveSong(new Song { Title = "Never Gonna Give You Up", Artist = "Rick Astley" }));
        VerifyOrder(playlist, ["When I'm Gonna Give You Up", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherRemoveSongLast(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.RemoveSong(new Song { Title = "Always Gonna Give You Up", Artist = "Rick Astley" }));
        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherRemoveSongFinal(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.RemoveSong(new Song { Title = "Always Gonna Give You Up", Artist = "Rick Astley" }));
        Assert.That(playlist.Length(), Is.EqualTo(0));
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveUp(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.MoveSongUp(new Song { Title = "Always Gonna Give You Up", Artist = "Rick Astley" }));
        Assert.False(playlist.MoveSongUp(new Song { Title = "When I'm Gonna Move You Up", Artist = "Rick Astley" }));
        VerifyOrder(playlist, ["Never Gonna Give You Up", "Always Gonna Give You Up", "When I'm Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveDown(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.True(playlist.MoveSongDown(new Song { Title = "When I'm Gonna Give You Up", Artist = "Rick Astley" }));
        Assert.False(playlist.MoveSongDown(new Song { Title = "When I'm Gonna Move You Up", Artist = "Rick Astley" }));
        VerifyOrder(playlist, ["Never Gonna Give You Up", "Always Gonna Give You Up", "When I'm Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherReset(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Give You Up"]);
        Assert.Null(playlist.PlayNext());
        playlist.Reset();
        var song = playlist.PlayNext();
        Assert.NotNull(song);
        Assert.That(song.Title, Is.EqualTo("Never Gonna Give You Up"));
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherResetInMiddle(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });
        
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("When I'm Gonna Give You Up"));
        playlist.Reset();
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherRemoveSongAlreadyPlayed(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Remove You" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Play You" });

        playlist.PlayNext();
        playlist.PlayNext();
        playlist.PlayNext();
        playlist.PlayNext();
        Assert.True(playlist.RemoveSong(new Song { Title = "Always Gonna Remove You", Artist = "Rick Astley" }));
        var song = playlist.PlayNext();
        Assert.NotNull(song);
        Assert.That(song.Title, Is.EqualTo("Always Gonna Play You"));
        playlist.Reset();
        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Give You Up", "Always Gonna Play You"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveUpCurrentlyPlaying(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Play You" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Play You"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("When I'm Gonna Give You Up"));
        Assert.True(playlist.MoveSongUp(new Song{Title = "When I'm Gonna Give You Up", Artist =  "Rick Astley"}));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Play You"));
        playlist.Reset();
        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Play You", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveUpCurrentlyPlayingPrevious(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Play You" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Play You"));
        Assert.True(playlist.MoveSongUp(new Song{Title = "When I'm Gonna Give You Up", Artist =  "Rick Astley"}));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Give You Up"));
        playlist.Reset();
        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Play You", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveDownCurrentlyPlaying(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Play You" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("When I'm Gonna Give You Up"));
        Assert.True(playlist.MoveSongDown(new Song{Title = "When I'm Gonna Give You Up", Artist =  "Rick Astley"}));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Give You Up"));
        playlist.Reset();
        VerifyOrder(playlist, ["Never Gonna Give You Up", "Never Gonna Play You", "When I'm Gonna Give You Up", "Always Gonna Give You Up"]);
    }

    [TestCaseSource(nameof(PlaylistInstances))]
    public void TestTeacherMoveDownCurrentlyPlayingPrevious(IPlaylist playlist)
    {
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Never Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Play You" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "When I'm Gonna Give You Up" });
        playlist.AddSong(new Song { Artist = "Rick Astley", Length = 1.2, Title = "Always Gonna Give You Up" });

        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Never Gonna Give You Up"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Play You"));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("When I'm Gonna Give You Up"));
        Assert.True(playlist.MoveSongDown(new Song{Title = "Always Gonna Play You", Artist =  "Rick Astley"}));
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Always Gonna Play You"));
        playlist.Reset();
        VerifyOrder(playlist, ["Never Gonna Give You Up", "When I'm Gonna Give You Up", "Always Gonna Play You", "Always Gonna Give You Up"]);
    }
    
    
    
}