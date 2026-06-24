using System.Reflection;
using NUnit.Framework;

public class TeacherTests
{
    public static IEnumerable<Type> PlaylistTypes =>
        InterfaceLoader.LoadAllImplementationTypes<IPlaylist>([
            Assembly.LoadFile($"{Environment.CurrentDirectory}/Playlist1.dll"),
            Assembly.LoadFile($"{Environment.CurrentDirectory}/Playlist2.dll"),
            Assembly.LoadFile($"{Environment.CurrentDirectory}/Playlist3.dll")
        ]);

    [TestCaseSource(nameof(PlaylistTypes))]
    public void TestFunctionalityByTeacherAddSong(Type type)
    {
        var playlist = (IPlaylist)Activator.CreateInstance(type)!;
        playlist.AddSong(BuildSong("Title1"));
        playlist.AddSong(BuildSong("Title2"));
        playlist.AddSong(BuildSong("Title3"));
        playlist.AddSong(BuildSong("Title4"));
        Assert.That(playlist.Length(), Is.EqualTo(4), playlist.GetType().Name);
        var song = playlist.PlayNext();
        Assert.That(song.Artist, Is.EqualTo("Art"), playlist.GetType().Name);
        Assert.That(song.Length, Is.EqualTo(3.3), playlist.GetType().Name);
        Assert.That(song.Title, Is.EqualTo("Title1"), playlist.GetType().Name);
    }

    [TestCaseSource(nameof(PlaylistTypes))]
    public void TestFunctionalityByTeacherRemoveSong(Type type)
    {
        var playlist = (IPlaylist)Activator.CreateInstance(type)!;
        playlist.AddSong(BuildSong("Title1"));
        playlist.AddSong(BuildSong("Title2"));
        playlist.AddSong(BuildSong("Title3"));
        playlist.AddSong(BuildSong("Title4"));
        Assert.That(playlist.RemoveSong(BuildSong("Title2")), Is.True, playlist.GetType().Name);
        Assert.That(playlist.RemoveSong(BuildSong("NotFound")), Is.False, playlist.GetType().Name);
        Assert.That(playlist.Length(), Is.EqualTo(3), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title1"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title3"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title4"), playlist.GetType().Name);

    }

    [TestCaseSource(nameof(PlaylistTypes))]
    public void TestFunctionalityByTeacherMoveUp(Type type)
    {
        var playlist = (IPlaylist)Activator.CreateInstance(type)!;
        playlist.AddSong(BuildSong("Title1"));
        playlist.AddSong(BuildSong("Title2"));
        playlist.AddSong(BuildSong("Title3"));
        playlist.AddSong(BuildSong("Title4"));
        Assert.That(playlist.MoveSongUp(BuildSong("Title3")), Is.True, playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title1"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title3"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title2"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title4"), playlist.GetType().Name);
    }

    [TestCaseSource(nameof(PlaylistTypes))]
    public void TestFunctionalityByTeacherMoveDown(Type type)
    {
        var playlist = (IPlaylist)Activator.CreateInstance(type)!;
        playlist.AddSong(BuildSong("Title1"));
        playlist.AddSong(BuildSong("Title2"));
        playlist.AddSong(BuildSong("Title3"));
        playlist.AddSong(BuildSong("Title4"));
        Assert.That(playlist.MoveSongDown(BuildSong("Title2")), Is.True, playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title1"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title3"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title2"), playlist.GetType().Name);
        Assert.That(playlist.PlayNext().Title, Is.EqualTo("Title4"), playlist.GetType().Name);
    }

    private static Song BuildSong(string title)
    {
        return new Song { Artist = "Art", Length = 3.3, Title = title };
    }
}
