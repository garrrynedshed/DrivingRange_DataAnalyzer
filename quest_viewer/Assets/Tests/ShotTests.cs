using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEditor.SceneManagement;
using UnityEngine;

public class ShotTests
{
    const string Json = @"{""exported"":""2026-12-13T14:05:09"",""shots"":[{""golfer"":""Zoé"",""session"":""2026-11-29"",""club"":""Driver"",
        ""number"":3,""count"":34,""mishit"":true,""flightSeconds"":0.1,""step"":0.05,""label"":""151 mph  |  total 260 yd"",
        ""stats"":[{""name"":""Carry"",""shot"":""231 yd"",""average"":""226 yd""},{""name"":""Spin rate"",""shot"":""–"",""average"":""2,700 rpm""}],
        ""path"":[0,0,0, 1,2,10, 2,0,20, 2,0,24]}],
        ""graphs"":[{""golfer"":""Zoé"",""session"":""2026-11-29"",""title"":""Dispersion"",""image"":""graphs/01-dispersion"",""width"":1650,
        ""height"":1275,""marks"":[3,0.25,0.75, 4,0.5,0.5, 3,0.6,0.4]}]}";

    static Shot MakeShot(string golfer, string session, string club, int number, float metres = 100) =>
        new Shot { golfer = golfer, session = session, club = club, number = number, path = new[] { 0, 0, metres } };

    static ShotBrowser MakeBrowser() => new ShotBrowser(new[]
    {
        MakeShot("Ann", "2026-11-29", "Driver", 1),
        MakeShot("Ann", "2026-11-29", "7 Iron", 2),
        MakeShot("Ann", "2026-11-29", "Driver", 3),
        MakeShot("Bob", "2026-11-29", "Wedge", 1)
    });

    [Test]
    public void ReadsAnExportedShot()
    {
        ShotFile file = ShotFile.Parse(Json);
        Shot shot = file.shots.Single();
        Assert.AreEqual("2026-12-13T14:05:09", file.exported);
        Assert.AreEqual("Zoé", shot.golfer);
        Assert.AreEqual("2026-11-29", shot.session);
        Assert.AreEqual("Driver", shot.club);
        Assert.IsTrue(shot.mishit);
        Assert.AreEqual(3, shot.number);
        Assert.AreEqual(34, shot.count);
        Assert.AreEqual("151 mph  |  total 260 yd", shot.label);
        Assert.AreEqual("Carry 231 yd 226 yd, Spin rate – 2,700 rpm", string.Join(", ", shot.stats.Select(stat => $"{stat.name} {stat.shot} {stat.average}")));
        Assert.AreEqual(4, shot.Points);
        Assert.AreEqual(new Vector3(2, 0, 20), shot.Landing);
    }

    [TestCase("")]
    [TestCase("{\"exported\":\"2026-12-13T14:05:09\",\"shots\":[{\"golfer\":")]  // cut off
    [TestCase("{}")]
    [TestCase("{\"exported\":\"2026-12-13T14:05:09\",\"shots\":[]}")]
    [TestCase("{\"shots\":[{\"step\":0.05,\"stats\":[],\"path\":[]}]}")]
    [TestCase("{\"shots\":[{\"step\":0.05,\"stats\":[],\"path\":[0,0]}]}")]
    [TestCase("{\"shots\":[{\"step\":0,\"stats\":[],\"path\":[0,0,0]}]}")]
    [TestCase("{\"shots\":[{\"step\":0.05,\"stats\":[\"Carry  231 yd\"],\"path\":[0,0,0]}]}")]  // from before the averages
    public void RefusesAFileWithoutUsableShots(string json) => Assert.IsNull(ShotFile.Parse(json));

    [Test]
    public void TakesTheLaterExport()
    {
        var older = new ShotFile { exported = "2026-12-09T23:59:59" };
        var newer = new ShotFile { exported = "2026-12-13T14:05:09" };
        Assert.AreSame(newer, ShotFile.Later(older, newer));
        Assert.AreSame(newer, ShotFile.Later(newer, older));
        Assert.AreSame(older, ShotFile.Later(older, null));
        Assert.AreSame(older, ShotFile.Later(null, older));
        Assert.IsNull(ShotFile.Later(null, null));
    }

    [TestCase(-1f, 0, 0, 0)]      // still on the tee
    [TestCase(0f, 0, 0, 0)]
    [TestCase(0.05f, 1, 2, 10)]   // on a point
    [TestCase(0.075f, 1.5f, 1, 15)]  // halfway between two
    [TestCase(0.15f, 2, 0, 24)]
    [TestCase(99f, 2, 0, 24)]     // at rest
    public void FindsTheBallAtAnyTime(float seconds, float x, float y, float z)
    {
        Vector3 at = ShotFile.Parse(Json).shots[0].PositionAt(seconds);
        Assert.Less(Vector3.Distance(new Vector3(x, y, z), at), 0.001f);
    }

    [TestCase(17)]
    [TestCase(51)]
    [TestCase(260)]
    public void ShowsTheWholeFlightFromAbove(float yards)
    {
        Vector3 rest = new Vector3(0.2f, 0, 1).normalized * yards * RangeBuilder.Yard;
        foreach (ShotViewer.View view in new[] { ShotViewer.View.Overview, ShotViewer.View.Side })
        {
            Pose player = ShotViewer.Viewpoint(view, rest);
            Assert.Greater(player.position.y, 3);
            foreach (Vector3 end in new[] { Vector3.zero, rest })
                Assert.Less(Vector3.Angle(player.forward, end - player.position), 50, $"{view} {end}");
        }
    }

    [Test]
    public void PlantsTheSameTreesBesideTheFairway()
    {
        Vector3[] feet = RangeBuilder.Trees().vertices;
        Assert.AreEqual(2 * 190 * 4, feet.Length);
        CollectionAssert.AreEqual(feet, RangeBuilder.Trees().vertices);
        Assert.IsTrue(feet.All(foot => Mathf.Abs(foot.x) >= 54 * RangeBuilder.Yard - 0.01f));
    }

    // The ball drops straight down through the place of the 150 board, as seen from the tee.
    [Test]
    public void LeavesOutABoardThatTheShotWouldCover()
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var path = new List<float> { 0, 0, 0 };
        for (float height = 12; height >= 0; height -= 0.5f) path.AddRange(new[] { -21.03f, height, 137.16f });
        var shot = new Shot { path = path.ToArray(), stats = new Stat[0], step = 0.05f };
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.Open(new ShotFile { shots = new[] { shot } });
        viewer.Show(ShotViewer.View.Tee, 9);
        Assert.IsNull(GameObject.Find("150"));
        foreach (string board in new[] { "50", "100", "200" }) Assert.IsNotNull(GameObject.Find(board), board);
    }

    [Test]
    public void StepsThroughTheSessionAndAround()
    {
        ShotBrowser browser = MakeBrowser();
        Assert.AreEqual(1, browser.Current.number);
        browser.Step(-1);
        Assert.AreEqual(3, browser.Current.number);
        browser.Step(1);
        Assert.AreEqual(1, browser.Current.number);
        browser.Step(1);
        Assert.AreEqual(2, browser.Current.number);
    }

    [Test]
    public void FiltersByEachClubThenAllAgain()
    {
        ShotBrowser browser = MakeBrowser();
        Assert.IsNull(browser.Club);
        browser.NextClub();
        Assert.AreEqual("Driver", browser.Club);
        browser.Step(1);
        Assert.AreEqual(3, browser.Current.number);
        browser.Step(1);
        Assert.AreEqual(1, browser.Current.number);
        browser.NextClub();
        Assert.AreEqual("7 Iron", browser.Club);
        Assert.AreEqual(2, browser.Current.number);
        browser.NextClub();
        Assert.IsNull(browser.Club);
    }

    [Test]
    public void ChoosesFromTheLists()
    {
        ShotBrowser browser = MakeBrowser();
        CollectionAssert.AreEqual(new[] { "Ann", "Bob" }, browser.Golfers);
        Assert.AreEqual(1, browser.Sessions.Count);
        CollectionAssert.AreEqual(new[] { "Driver", "7 Iron" }, browser.Clubs);
        Assert.AreEqual(3, browser.Shots.Count);

        browser.SelectClub("Driver");
        browser.SelectShot(1);
        Assert.AreEqual(3, browser.Current.number);
        Assert.AreEqual(1, browser.Index);

        browser.SelectGolfer("Bob");  // starts the lists after it anew
        Assert.AreEqual("Bob", browser.Current.golfer);
        Assert.IsNull(browser.Club);
        CollectionAssert.AreEqual(new[] { "Wedge" }, browser.Clubs);
        browser.SelectGolfer("Ann");
        browser.SelectClub(null);
        Assert.AreEqual(3, browser.Shots.Count);
    }

    [Test]
    public void ListsTheLongestClubFirst()
    {
        var browser = new ShotBrowser(new[] { MakeShot("Ann", "2026-11-29", "Wedge", 1, 90), MakeShot("Ann", "2026-11-29", "Driver", 2, 100),
            MakeShot("Ann", "2026-11-29", "7 Iron", 3, 140), MakeShot("Ann", "2026-11-29", "Driver", 4, 240) });
        CollectionAssert.AreEqual(new[] { "Driver", "7 Iron", "Wedge" }, browser.Clubs);
        browser.NextClub();
        Assert.AreEqual("Driver", browser.Club);
    }

    [Test]
    public void KeepsTheSessionsOfAGolferApart()
    {
        var browser = new ShotBrowser(new[] { MakeShot("Ann", "2026-12-06", "Driver", 1), MakeShot("Ann", "2026-11-29", "Wedge", 1) });
        Assert.AreEqual(2, browser.Sessions.Count);
        browser.SelectSession(browser.Sessions[1]);
        Assert.AreEqual("2026-11-29", browser.Current.session);
        Assert.AreSame(browser.Sessions[1], browser.Session);
        CollectionAssert.AreEqual(new[] { "Wedge" }, browser.Clubs);
    }

    [Test]
    public void KeepsTwoGolfersOnTheSameDateApart()
    {
        ShotBrowser browser = MakeBrowser();
        browser.NextClub();
        browser.NextSession();
        Assert.AreEqual("Bob", browser.Current.golfer);
        Assert.IsNull(browser.Club);
        browser.Step(1);
        Assert.AreEqual("Bob", browser.Current.golfer);
        browser.NextSession();
        Assert.AreEqual("Ann", browser.Current.golfer);
    }
}
