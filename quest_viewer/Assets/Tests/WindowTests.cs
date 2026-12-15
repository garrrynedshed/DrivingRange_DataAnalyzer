using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.TestTools.Constraints;
using Is = UnityEngine.TestTools.Constraints.Is;

public class WindowTests
{
    static readonly Vector3 Head = new Vector3(0.2f, 1.6f, -0.1f);

    static Shot MakeShot(string golfer, string session, int number, Vector3 rest)
    {
        var path = new List<float>();
        for (int i = 0; i <= 40; i++)
        {
            float part = i / 40f;
            path.AddRange(new[] { rest.x * part, rest.z * 0.5f * part * (1 - part), rest.z * part });
        }
        return new Shot
        {
            golfer = golfer, session = session, club = "Driver", number = number, count = 2, step = 0.1f, flightSeconds = 4, path = path.ToArray(),
            label = "146 mph  |  total 220 yd", stats = new[] { new Stat { name = "Carry", shot = "200 yd", average = "190 yd" } }
        };
    }

    static Graph MakeGraph(string golfer, string session, string title, params float[] marks) =>
        new Graph { golfer = golfer, session = session, title = title, image = "graphs/none", width = 1650, height = 1275, marks = marks };

    static ShotViewer OpenRange(Layout saved, params Shot[] shots)
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.windows.saved = saved;
        viewer.Open(new ShotFile
        {
            shots = shots,
            graphs = new[] { MakeGraph("Ann", "2026-11-29", "Carry vs total"), MakeGraph("Ann", "2026-11-29", "Dispersion", 1, 0.25f, 0.75f),
                MakeGraph("Ann", "", "Progress"), MakeGraph("Bob", "", "Progress"), MakeGraph("", "", "Comparison") }
        });
        return viewer;
    }

    static Window Find(ShotViewer viewer, string name) => viewer.windows.all.Find(window => window.name == name);

    static void Press(Window window, string button) => window.buttons.Find(found => found.icon == button || found.text != null && found.text.text == button).press();

    static Vector3 Direction(float degrees) => Quaternion.Euler(0, degrees, 0) * Vector3.forward;

    [Test]
    public void ARayMeetsAWindowWhereItPoints()
    {
        Quaternion facing = Quaternion.LookRotation(Vector3.right);  // the window is to the right, its own right points back
        var ray = new Ray(new Vector3(0, 1, 0), new Vector3(2, 0.2f, -0.4f));
        Assert.IsTrue(WindowMath.Hit(ray, new Vector3(2, 1, 0), facing, new Vector2(1, 0.5f), out Vector2 at, out float distance));
        Assert.Less(Vector2.Distance(new Vector2(0.4f, 0.2f), at), 1e-4f);
        Assert.Less(Vector3.Distance(new Vector3(2, 1.2f, -0.4f), ray.GetPoint(distance)), 1e-4f);

        Assert.IsFalse(WindowMath.Hit(ray, new Vector3(2, 1, 0), facing, new Vector2(0.7f, 0.5f), out _, out _), "beside it");
        Assert.IsFalse(WindowMath.Hit(ray, new Vector3(-2, 1, 0), facing, Vector2.one * 9, out _, out _), "behind the hand");
        Assert.IsFalse(WindowMath.Hit(new Ray(Vector3.zero, Vector3.forward), new Vector3(2, 0, 0), facing, Vector2.one * 9, out _, out _), "along it");
    }

    [Test]
    public void AGrabbedWindowKeepsItsPointOnTheRayAndFacesThePlayer()
    {
        var at = new Vector2(0.6f, 0.5f);
        Vector3 middle = new Vector3(-1, 1.5f, 1.2f);
        for (int degrees = -180; degrees <= 180; degrees += 5)
        {
            Vector3 point = Head + Direction(degrees) * 1.8f + Vector3.up * 0.3f;
            middle = WindowMath.Follow(point, at, Head, middle);
            Quaternion facing = WindowMath.Facing(middle, Head);
            Assert.Less(Vector3.Distance(point, middle + facing * at), 0.01f);
            Assert.Less(Mathf.Abs((facing * Vector3.right).y), 1e-4f, "leans sideways");
            Assert.Less(Vector3.Angle(facing * Vector3.forward, middle - Head), 0.1f);
        }
    }

    [Test]
    public void NoWindowGetsOutOfReach()
    {
        var random = new System.Random(1);
        float Any(float most) => (float)(random.NextDouble() * 2 - 1) * most;
        for (int i = 0; i < 2000; i++)
        {
            var head = new Vector3(Any(1), 1.4f + Any(0.5f), Any(1));
            Vector3 at = i == 0 ? head : new Vector3(Any(12), Any(12), Any(12));
            float height = 1.5f + Any(1.4f);
            Vector3 limited = WindowMath.Limit(at, height, head);
            Assert.GreaterOrEqual(limited.y - height / 2, 0.049f);
            Assert.LessOrEqual(Vector3.Distance(head, limited), 5.51f);
            Assert.GreaterOrEqual(Vector3.Distance(head, limited), 0.49f);
            Assert.Less(Vector3.Distance(limited, WindowMath.Limit(limited, height, head)), 1e-3f);
        }
        var fine = new Vector3(1, 1.5f, 1);
        Assert.Less(Vector3.Distance(fine, WindowMath.Limit(fine, 1, Head)), 1e-4f);
    }

    [Test]
    public void ReadsOnlyALayoutThatMakesSense()
    {
        var layout = new Layout();
        layout.windows.Add(new Layout.Place { name = "Graph", graph = "Dispersion", from = new Vector3(1, 0.5f, -2), size = 1.5f });
        layout.windows.Add(new Layout.Place { name = "Controls", size = 99, closed = true });
        Layout read = Layout.Parse(layout.ToJson());
        Assert.AreEqual("Dispersion", read.windows[0].graph);
        Assert.AreEqual(new Vector3(1, 0.5f, -2), read.windows[0].from);
        Assert.AreEqual(1.5f, read.windows[0].size);
        Assert.AreEqual(WindowMath.Largest, read.windows[1].size);
        Assert.IsTrue(read.windows[1].closed);
        foreach (string damaged in new[] { "", "{}", "{\"windows\":[{\"name\":", "[]" }) Assert.IsNull(Layout.Parse(damaged));
    }

    // From every viewpoint, standing and sitting, as degrees around the player's head.
    [Test]
    public void TheFirstWindowsHideNeitherTheShotNorEachOther()
    {
        foreach (float side in new[] { -0.2f, 0, 0.2f })
            foreach (float far in new[] { 45f, 130, 235 })
                foreach (float eyes in new[] { 1.2f, 1.7f })
                {
                    Shot shot = MakeShot("Ann", "2026-11-29", 1, new Vector3(side, 0, 1) * far);
                    shot.club3d = ClubTests.Read(side < 0 ? ClubTests.LeftIron : ClubTests.RightDriver).club3d;
                    ShotViewer viewer = OpenRange(null, shot);
                    viewer.eye.transform.localPosition = Vector3.up * eyes;
                    viewer.windows.Arrange();
                    Window[] open = viewer.windows.all.Where(window => window.isActiveAndEnabled).ToArray();
                    CollectionAssert.AreEquivalent(new[] { "Shot statistics", "Controls", "Impact", "Graph", "Graph" }, open.Select(window => window.name));
                    foreach (ShotViewer.View view in System.Enum.GetValues(typeof(ShotViewer.View)))
                    {
                        viewer.Show(view, -ClubSwing.Lead);
                        Vector3 head = viewer.eye.transform.position;
                        Transform club = GameObject.Find("Club at the tee").transform.Find("Club");
                        if (view != ShotViewer.View.Landing)  // too far away to see
                            foreach (Vector3 corner in club.GetComponent<MeshFilter>().sharedMesh.vertices)
                                foreach (Window window in open)
                                    Assert.IsFalse(Covers(window, club.TransformPoint(corner) - head), $"{window.name} hides the club from {view}");
                        viewer.Show(view, 2);
                        foreach (Window window in open)
                        {
                            Assert.GreaterOrEqual(window.transform.localPosition.y - window.size.y / 2, 0.45f, window.name + " is behind the rail");
                            foreach (float end in new[] { -1.3f, 1.3f })
                                Assert.IsFalse(Covers(window, GameObject.Find("TEE").transform.TransformPoint(Vector3.right * end) - head), $"{window.name} hides the tee from {view}");
                            for (int i = 0; i < shot.Points; i++)
                                Assert.IsFalse(Covers(window, shot.Point(i) - head), $"{window.name} hides the shot from {view}, {side} {far} {eyes}");
                        }
                    }
                    Window menu = Find(viewer, "Session viewer");
                    menu.closed = false;
                    viewer.windows.Arrange();
                    foreach (ShotViewer.View view in System.Enum.GetValues(typeof(ShotViewer.View)))
                    {
                        viewer.Show(view, 2);
                        int hidden = Enumerable.Range(0, shot.Points).Count(i => Covers(menu, shot.Point(i) - viewer.eye.transform.position));
                        // From the ground a high shot passes behind it at the top.
                        bool raised = view == ShotViewer.View.Overview || view == ShotViewer.View.Side;
                        Assert.LessOrEqual(hidden, raised ? 0 : shot.Points / 3, $"The menu hides the shot from {view}, {side} {far} {eyes}");
                    }
                    HideNotEachOther(viewer, open.Append(menu).ToArray());
                }
    }

    static void HideNotEachOther(ShotViewer viewer, Window[] open)
    {
        foreach (Window window in open)
            foreach (Window other in open)
                if (other != window)
                    for (int x = -4; x <= 4; x++)
                        for (int y = -4; y <= 4; y++)
                        {
                            Vector3 point = other.transform.TransformPoint(new Vector3(other.size.x * x, other.size.y * y) / 8);
                            Assert.IsFalse(Covers(window, point - viewer.eye.transform.position), $"{window.name} hides {other.name}");
                        }
    }

    static bool Covers(Window window, Vector3 to)
    {
        Transform player = window.transform.parent;
        var ray = new Ray(player.InverseTransformPoint(player.GetComponentInChildren<Camera>().transform.position), player.InverseTransformDirection(to));
        return WindowMath.Hit(ray, window.transform.localPosition, window.transform.localRotation, window.size * window.Scale, out _, out _);
    }

    // The smallest print on a graph has letters of 7 points, and a page is 8.5 inches high. The headset shows 25 pixels a degree.
    [Test]
    public void SixGraphsFitAroundThePlayerAndCanBeRead()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Window statistics = Find(viewer, "Shot statistics");
        for (int i = 0; i < 4; i++) Press(statistics, "Add graph");
        Press(statistics, "Reset windows");
        Window[] open = viewer.windows.all.Where(window => window.isActiveAndEnabled).ToArray();
        Assert.AreEqual(6, open.Count(window => window.name == "Graph"));
        HideNotEachOther(viewer, open);
        foreach (Window graph in open.Where(window => window.name == "Graph"))
        {
            float letter = 7 / 72f / 8.5f * (graph.size.y - Window.TitleHeight - Window.Margin) * graph.Scale;
            float distance = Vector3.Distance(viewer.eye.transform.position, graph.transform.position);
            Assert.Greater(letter / distance * Mathf.Rad2Deg * 25, 8.6f);
        }
    }

    // One hand with a ray towards a point of a window, through everything a player does with it.
    [Test]
    public void AHandGrabsWithTheGripAndPressesWithTheTrigger()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        List<Window> all = viewer.windows.all;
        Window window = Find(viewer, "Shot statistics");
        var hand = new Pointer("Test", viewer.rig, viewer.near, viewer.near);
        var now = new Pointer.Reading { tracked = true };
        Vector3 from = new Vector3(0.2f, 1.1f, 0.3f), head = viewer.eye.transform.localPosition;

        Aim(Vector3.zero);
        Assert.AreSame(window, hand.On);
        Assert.IsNull(hand.Target);

        // The trigger on the plate runs the replay faster, and goes on when the hand moves over a button.
        now.trigger = true;
        Step();
        Assert.IsTrue(hand.Fast);
        Aim(window.buttons[1].place.center);
        Assert.IsTrue(hand.Fast);
        now.trigger = false;
        Step();
        Assert.IsFalse(hand.Fast);

        // On a button it only presses that, once.
        int presses = 0;
        window.buttons[1].press = () => presses++;
        now.trigger = true;
        Step();
        Step();
        Aim(Vector3.zero);
        Assert.AreEqual(1, presses);
        Assert.IsFalse(hand.Fast);
        now.trigger = false;

        // The grip takes the window along at the point that was grabbed.
        var point = new Vector3(0.2f, -0.1f);
        Aim(point);
        now.grip = true;
        Step();
        Assert.AreSame(window, hand.Held);
        Assert.IsTrue(hand.Tick && hand.UsesStick);
        float reach = Vector3.Distance(from, window.transform.localPosition + window.transform.localRotation * point);
        now.ray = new Ray(from, Direction(-20));
        Step();
        Assert.Less(Vector3.Distance(now.ray.GetPoint(reach), window.transform.localPosition + window.transform.localRotation * point), 0.01f);

        // The trigger still speeds up, and the stick moves the window away and makes it larger.
        now.trigger = true;
        now.push = new Vector2(0, 0.1f);
        Step();
        Assert.IsTrue(hand.Fast);
        Assert.Greater(Vector3.Distance(from, window.transform.localPosition), reach);
        now.push = new Vector2(0.1f, 0);
        Step();
        Assert.Greater(window.Scale, 1.05f);
        Assert.That(() => hand.Step(now, head, all), Is.Not.AllocatingGCMemory());

        // Without tracking it stays where it is.
        now.push = Vector2.zero;
        now.tracked = false;
        Vector3 left = window.transform.localPosition;
        now.ray = default;
        Step();
        Assert.IsNull(hand.Held);
        Assert.AreSame(window, hand.Dropped);
        Assert.AreEqual(left, window.transform.localPosition);

        void Aim(Vector3 at)
        {
            now.ray = new Ray(from, window.transform.localPosition + window.transform.localRotation * (at * window.Scale) - from);
            Step();
        }
        void Step() => hand.Step(now, head, all);
    }

    [Test]
    public void TheMouseDragsAWindowButNotByItsButtons()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Window window = Find(viewer, "Shot statistics");
        window.buttons[0].press = () => { };
        var mouse = new Pointer("Test", viewer.rig, viewer.near, viewer.near);
        Vector3 head = viewer.eye.transform.localPosition;

        Assert.IsNull(Press(window.buttons[0].place.center).Held);
        Assert.IsTrue(mouse.Busy);  // so it does not turn the camera either
        Assert.AreSame(window, Press(Vector2.zero).Held);

        float before = Vector3.Distance(head, window.transform.localPosition);
        var wheel = new Pointer.Reading { tracked = true, oneButton = true, push = new Vector2(0, 0.15f), ray = Towards(Vector2.zero) };
        mouse.Step(default, head, viewer.windows.all);
        mouse.Step(wheel, head, viewer.windows.all);
        Assert.Greater(Vector3.Distance(head, window.transform.localPosition), before * 1.1f);
        Assert.AreSame(window, mouse.Dropped);

        Pointer Press(Vector2 at)
        {
            mouse.Step(default, head, viewer.windows.all);
            mouse.Step(new Pointer.Reading { tracked = true, oneButton = true, grip = true, trigger = true, ray = Towards(at) }, head, viewer.windows.all);
            return mouse;
        }
        Ray Towards(Vector2 at) => new Ray(head, window.transform.localPosition + window.transform.localRotation * at - head);
    }

    [Test]
    public void FindsTheGraphsOfAShotAndWhereItIsOnThem()
    {
        Shot shot = MakeShot("Ann", "2026-11-29", 3, Vector3.forward);
        var file = new ShotFile
        {
            graphs = new[] { MakeGraph("Ann", "2026-11-29", "a"), MakeGraph("Ann", "2026-12-06", "b"), MakeGraph("Bob", "2026-11-29", "c"),
                MakeGraph("Ann", "", "d"), MakeGraph("", "", "e") }
        };
        Assert.AreEqual("ade", string.Concat(file.GraphsFor(shot).Select(graph => graph.title)));

        Graph one = MakeGraph("Ann", "2026-11-29", "a", 3, 0.1f, 0.2f, 4, 0.3f, 0.4f, 3, 0.5f, 0.6f);
        CollectionAssert.AreEqual(new[] { new Vector2(0.1f, 0.2f), new Vector2(0.5f, 0.6f) }, one.Marks(shot));
        one.markSessions = new[] { "2026-12-06", "2026-11-29", "2026-11-29" };  // shot 3 of another session comes first
        CollectionAssert.AreEqual(new[] { new Vector2(0.5f, 0.6f) }, one.Marks(shot));
    }

    [Test]
    public void OpensClosesAndRemembersGraphWindows()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Window statistics = Find(viewer, "Shot statistics");
        for (int i = 0; i < 9; i++) Press(statistics, "Add graph");
        Window[] graphs = viewer.windows.all.Where(window => window.name == "Graph").ToArray();
        Assert.AreEqual(6, graphs.Length);
        for (int i = 3; i < 6; i++)  // each in front of the one before, not through it
            foreach (int x in new[] { -1, 1 })
                foreach (int y in new[] { -1, 1 })
                    Assert.Less(graphs[i - 1].transform.InverseTransformPoint(graphs[i].transform.TransformPoint(new Vector3(x, y) * graphs[i].size / 2)).z, 0);
        CollectionAssert.AreEquivalent(new[] { "Dispersion", "Carry vs total", "Progress", "Comparison" },
            graphs.Select(window => window.GetComponent<GraphWindow>().title).Distinct());

        Press(graphs[0], ">");  // the order of the export: after Dispersion comes Progress
        Assert.AreEqual("Progress", graphs[0].GetComponent<GraphWindow>().title);
        statistics.fromHead = new Vector3(1, 0.5f, -2);
        statistics.Scale = 1.5f;
        Find(viewer, "Controls").closed = true;
        Press(Find(viewer, "Impact"), "x");

        Layout saved = Layout.Parse(viewer.windows.Remember().ToJson());
        viewer = OpenRange(saved, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Assert.AreEqual(6, viewer.windows.all.Count(window => window.name == "Graph"));
        Assert.AreEqual("Progress", viewer.windows.all.First(window => window.name == "Graph").GetComponent<GraphWindow>().title);
        statistics = Find(viewer, "Shot statistics");
        Assert.AreEqual(1.5f, statistics.Scale);
        Assert.Less(Vector3.Distance(viewer.eye.transform.localPosition + new Vector3(1, 0.5f, -2), statistics.transform.localPosition), 0.01f);
        Assert.IsFalse(Find(viewer, "Controls").isActiveAndEnabled);
        Assert.IsFalse(Find(viewer, "Impact").isActiveAndEnabled);

        Press(statistics, "Reset windows");
        Assert.AreEqual(1, statistics.Scale);
        Assert.IsTrue(Find(viewer, "Controls").isActiveAndEnabled);
        Assert.IsTrue(Find(viewer, "Impact").isActiveAndEnabled);
        Assert.IsFalse(Find(viewer, "Session viewer").isActiveAndEnabled);
    }

    [Test]
    public void OpensAClosedWindowWhereItWasAndLeavesTheOthers()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Window statistics = Find(viewer, "Shot statistics");
        foreach (string name in new[] { "Impact", "Controls" })
        {
            Window window = Find(viewer, name);
            Window.Button button = statistics.buttons.Find(found => found.text.text == name);
            Assert.IsTrue(button.chosen);
            window.fromHead = new Vector3(1, 0.5f, -2);
            window.Scale = 1.5f;
            viewer.windows.Arrange();
            Vector3[] places = viewer.windows.all.Select(one => one.transform.localPosition).ToArray();

            Press(window, "x");
            Assert.IsFalse(window.isActiveAndEnabled || button.chosen);
            button.press();
            Assert.IsTrue(window.isActiveAndEnabled && button.chosen);
            Assert.AreEqual(1.5f, window.Scale);
            CollectionAssert.AreEqual(places, viewer.windows.all.Select(one => one.transform.localPosition));
            button.press();
            Assert.IsFalse(window.isActiveAndEnabled || button.chosen);
        }
    }

    [Test]
    public void SaysWhyThereIsNoPictureForAsLongAsItIsMissing()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));  // there is no picture graphs/none
        Window graph = Find(viewer, "Graph");
        viewer.ShowShot();
        viewer.ShowShot();
        Assert.IsTrue(graph.GetComponentsInChildren<TMPro.TextMeshPro>().Any(text => text.text?.StartsWith("This graph is not in the app yet.") == true));
    }

    // Someone who walked to where the windows are while these were hidden.
    [Test]
    public void NoWindowOpensInTheHeadOfThePlayer()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        Window menu = Find(viewer, "Session viewer");
        viewer.windows.Hide(true);
        menu.closed = false;
        viewer.eye.transform.localPosition = menu.transform.localPosition;
        viewer.windows.Hide(false);
        Assert.IsTrue(menu.isActiveAndEnabled);
        Assert.GreaterOrEqual(Vector3.Distance(viewer.eye.transform.localPosition, menu.transform.localPosition), 0.49f);
    }

    [Test]
    public void ResetLeavesAMessageClosedThatWasClosed()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-11-29", 1, Vector3.forward * 200));
        viewer.windows.Open(viewer, new ShotFile { shots = new[] { viewer.Browser.Current } }, "The shots.json copied to this device could not be read.");
        Window message = Find(viewer, "Message");
        Assert.IsTrue(message.isActiveAndEnabled);
        Press(message, "x");
        Press(viewer.windows.all.Last(window => window.name == "Shot statistics"), "Reset windows");
        Assert.IsFalse(message.isActiveAndEnabled);
    }

    // An export leaves out no pictures, and none of them fills the memory or is made smaller.
    [Test]
    public void ImportsTheGraphsSharpAndSmall()
    {
        string[] pictures = AssetDatabase.FindAssets("t:Texture2D", new[] { "Assets/Resources/graphs" }).Select(AssetDatabase.GUIDToAssetPath).ToArray();
        if (pictures.Length == 0 || EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android) Assert.Ignore("Needs an export and Android.");
        foreach (string path in pictures)
        {
            var picture = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            Assert.AreEqual((1650, 1275, TextureFormat.ASTC_6x6), (picture.width, picture.height, picture.format), path);
            Assert.Greater(picture.mipmapCount, 1);
        }
    }

    [Test]
    public void SaysSoWhenThereAreNoShots()
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.Open(null);
        Assert.AreEqual("Message", viewer.windows.all.Single().name);
        Assert.IsTrue(viewer.windows.all[0].isActiveAndEnabled);
    }

    [Test]
    public void PicksAShotInTheSessionViewer()
    {
        ShotViewer viewer = OpenRange(null, MakeShot("Ann", "2026-12-06", 1, Vector3.forward * 200), MakeShot("Ann", "2026-12-06", 2, Vector3.forward * 150),
            MakeShot("Bob", "2026-11-29", 1, Vector3.forward * 100));
        Window menu = Find(viewer, "Session viewer");
        Window.Button[] rows = menu.buttons.Where(button => button.plain).ToArray();  // 3 golfers, 7 sessions, 11 clubs and 11 shots
        menu.closed = false;
        viewer.ShowShot();
        Assert.IsTrue(menu.GetComponentsInChildren<TMPro.TextMeshPro>(true).Any(text => text.text?.Contains("Driver  146 mph") == true), "the club of each shot");
        rows[22].press();
        Assert.AreEqual(2, viewer.Browser.Current.number);
        rows[1].press();
        Assert.AreEqual("Bob", viewer.Browser.Current.golfer);
        Press(menu, "Side");
        Assert.AreEqual(ShotViewer.View.Side, viewer.Current);
    }

    [TestCase(0, 5, 11, 60, 0)]    // in sight already
    [TestCase(0, 20, 11, 60, 10)]  // further down
    [TestCase(30, 20, 11, 60, 20)]
    [TestCase(49, 1, 11, 4, 0)]    // a shorter list came in
    public void AListScrollsToTheChosenRow(int first, int chosen, int rows, int count, int expected) =>
        Assert.AreEqual(expected, ScrollList.FirstRow(first, chosen, rows, count));
}
