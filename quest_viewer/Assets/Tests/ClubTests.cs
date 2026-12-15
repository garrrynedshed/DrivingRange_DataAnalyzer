using System.Linq;
using NUnit.Framework;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.TestTools.Constraints;
using Is = UnityEngine.TestTools.Constraints.Is;

// The numbers were worked out by Club.swing and Impact.positions of range_studio, for made-up shots.
public class ClubTests
{
    public const string RightDriver = @"{""club"":""Driver"",""step"":0.05,""flightSeconds"":0.1,""stats"":[],""path"":[0,0,0, 0,1,9, 0,0,20],
        ""club3d"":{""wood"":true,""width"":2.72,""height"":1.34,""depth"":4.65,""loft"":0.17453292519943295,""axis"":[-0.90079,-0.43238,-0.04027],
        ""forward"":[0.10453,0.0,0.99452],""toe"":[0.99452,0.0,-0.10453],""normal"":[0.10294,0.17365,0.97941],""up"":[-0.01815,0.98481,-0.1727],
        ""pivot"":[-21.1057,43.93475,-4.76534],""heel"":[-2.6043,-0.17365,-1.0986],""shaft"":[-0.48477,0.87043,0.08577],""grip"":[-27.81228,45.08855,3.36135]},
        ""impact"":{""path"":""-4.0°"",""face"":""+6.0°"",""launch"":""+12.0°"",""launchDir"":""+5.0°"",""clubSpeed"":""100.0 mph"",""ballSpeed"":""145.0 mph"",
        ""velocity"":[0.08525,0.20791,0.97443],""ratio"":0.6896551724137931,""pathDegrees"":-4.0,""hasPath"":true,""faceDegrees"":6.0,""hasFace"":true,""launchDirDegrees"":5.0,""hasLaunchDir"":true}}";
    public const string LeftIron = @"{""club"":""7 Iron"",""step"":0.05,""flightSeconds"":0.1,""stats"":[],""path"":[0,0,0, 0,1,9, 0,0,20],
        ""club3d"":{""wood"":false,""width"":2.17,""height"":1.04,""depth"":1.05,""loft"":0.5410520681182421,""axis"":[-0.88838,0.42642,0.17011],
        ""forward"":[-0.08716,0.0,0.99619],""toe"":[-0.99619,0.0,-0.08716],""normal"":[-0.07471,0.51504,0.85391],""up"":[0.04489,0.85717,-0.51308],
        ""pivot"":[21.52408,43.50967,0.80424],""heel"":[2.07501,-0.51504,-1.06035],""shaft"":[0.48573,0.87068,0.07732],""grip"":[22.96129,36.92436,2.26454]},
        ""impact"":{""path"":""+8.0°"",""face"":""—"",""launch"":""+20.0°"",""launchDir"":""-3.0°"",""clubSpeed"":""80.0 mph"",""ballSpeed"":""70.0 mph"",
        ""velocity"":[-0.04918,0.34202,0.9384],""ratio"":1.0,""pathDegrees"":8.0,""hasPath"":true,""faceDegrees"":0.0,""hasFace"":false,""launchDirDegrees"":-3.0,""hasLaunchDir"":true}}";

    public static Shot Read(string json) => JsonUtility.FromJson<Shot>(json);

    static void AreClose(Vector3 expected, Vector3 found, float within = 0.002f) =>
        Assert.Less(Vector3.Distance(expected, found), within, $"{expected:F4} {found:F4}");

    [TestCase(RightDriver, -0.54f, -25.7437f, 40.7009f, 4.2004f, -1.3365f, 4.7841f, -26.6150f)]
    [TestCase(RightDriver, 0.342f, -28.8588f, 47.4368f, 1.5575f, -2.4641f, 3.2409f, 15.1721f)]
    [TestCase(LeftIron, -0.54f, 22.3456f, 36.8359f, -0.7289f, -0.3602f, 8.3826f, -25.4288f)]
    [TestCase(LeftIron, 0.342f, 23.6600f, 37.7281f, 3.8986f, 3.5915f, 0.3169f, 15.4263f)]
    public void SwingsLikeTheWindowsApp(string json, float radians, float gripX, float gripY, float gripZ, float faceX, float faceY, float faceZ)
    {
        Club3d club = Read(json).club3d;
        Pose swing = club.Swing(radians);
        AreClose(new Vector3(gripX, gripY, gripZ), swing.position + swing.rotation * Club3d.Vector(club.grip));
        AreClose(new Vector3(faceX, faceY, faceZ), swing.position - swing.rotation * Club3d.Vector(club.normal));
    }

    [TestCase(RightDriver, -2f, -0.073469f, 0f, 0f, 0f)]
    [TestCase(RightDriver, -0.5f, -0.036735f, 0f, 0f, 0f)]
    [TestCase(RightDriver, 0f, 0f, 0f, 0f, 0f)]
    [TestCase(RightDriver, 0.5f, 0.024476f, 0.2003f, 0.4886f, 2.2899f)]
    [TestCase(LeftIron, 3f, 0.070980f, -0.2311f, 1.6075f, 4.4105f)]
    public void SlowsTheImpactLikeTheWindowsApp(string json, float phase, float swing, float x, float y, float z)
    {
        (float turned, Vector3 ball) = Read(json).impact.At(phase);
        Assert.AreEqual(swing, turned, 0.00001f);
        AreClose(new Vector3(x, y, z), ball, 0.0005f);
    }

    [TestCase(RightDriver, -1)]
    [TestCase(LeftIron, 1)]
    public void TouchesTheBallFromTheSideTheGolferStandsOn(string json, int side)
    {
        var mesh = new Mesh();
        Club3d club = Read(json).club3d;
        ClubModel.Build(mesh, club, 1);
        Assert.AreEqual(side, Mathf.Sign(mesh.bounds.center.x));
        AreClose(Club3d.Vector(club.grip), mesh.vertices.OrderBy(corner => corner.y).Last(), 0.7f);
        // The face lies against the ball, and nothing is inside it but the grooves, which are drawn just in front of the face.
        Assert.Greater(mesh.vertices.Count(corner => Mathf.Abs(Vector3.Dot(corner, Club3d.Vector(club.normal)) + 1) < 0.001f), 100);
        Assert.GreaterOrEqual(mesh.vertices.Min(corner => corner.magnitude), 0.94f);
    }

    [TestCase(RightDriver, "Driver", true)]
    [TestCase(RightDriver, "4 Hybrid", false)]
    [TestCase(LeftIron, "7 Iron", false)]
    public void OnlyTheDriverHasATeePeg(string json, string name, bool peg)
    {
        Shot shot = Read(json);
        shot.club = name;
        Assert.AreEqual(peg, ClubModel.HasPeg(shot));
        Assert.AreEqual(peg ? 1.77f : 0.96f, ClubModel.BallHeight(shot));
        var stand = new Mesh();
        ClubModel.BuildStand(stand, 1.4f, peg);
        Assert.AreEqual(peg ? 75 : 25, stand.vertexCount);  // the shadow alone is 25
    }

    [Test]
    public void StrikesTheBallExactlyWhenItLeaves()
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.Open(new ShotFile { shots = new[] { Read(RightDriver) } });
        Transform place = GameObject.Find("Club at the tee").transform, club = place.Find("Club"), ball = place.Find("Ball on the tee");

        viewer.Show(ShotViewer.View.Tee, -ClubSwing.Lead);
        Assert.Less(club.TransformPoint(Vector3.back).z, -0.4f);
        Assert.AreEqual(0.0427f, ball.GetComponent<Renderer>().bounds.size.x, 0.001f);
        Assert.IsNull(GameObject.Find("/Ball"));
        viewer.Show(ShotViewer.View.Tee, 0);
        AreClose(place.position, club.TransformPoint(Vector3.zero));
        Assert.IsTrue(ball.gameObject.activeSelf);
        // The window shows the same moment, and slows down what comes after it.
        Transform close = viewer.windows.all.Find(window => window.name == "Impact").transform.Find("Panel/Close-up/Turned");
        Assert.AreEqual(Vector3.zero, close.Find("Ball").localPosition);
        Assert.Less(Quaternion.Angle(Quaternion.identity, close.Find("Club").localRotation), 0.01f);
        viewer.Show(ShotViewer.View.Tee, 0.01f);
        Assert.Greater(close.Find("Ball").localPosition.z, 0);
        Assert.IsTrue(club.gameObject.activeSelf);
        Assert.IsFalse(ball.gameObject.activeSelf);
        Assert.IsNotNull(GameObject.Find("/Ball"));
        viewer.Show(ShotViewer.View.Tee, 0.4f);
        Assert.IsFalse(club.gameObject.activeSelf);

        // Far away the dot marks the ball all the time.
        viewer.Show(ShotViewer.View.Overview, -0.3f);
        Assert.IsTrue(club.gameObject.activeSelf);
        Assert.IsFalse(ball.gameObject.activeSelf);
        Assert.IsNotNull(GameObject.Find("/Ball"));
    }

    [Test]
    public void DrawsTheImpactWithoutGarbage()
    {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        var material = new Material(Shader.Find("ShotViewer/Flat"));
        Window window = Window.Add("Impact", null, ImpactPanel.Size, material);
        var panel = new ImpactPanel(window, material);
        var swing = new ClubSwing(material);
        foreach (string json in new[] { RightDriver, LeftIron })
        {
            Shot shot = Read(json);
            panel.Show(shot);
            swing.Show(shot, true);
            panel.Draw(-1);
            swing.Draw(-0.6f, 0.04f);
            Assert.That(() => { panel.Draw(0.4f); swing.Draw(0.2f, 0.04f); }, Is.Not.AllocatingGCMemory());
            Transform top = window.transform.Find("Panel/Top view");
            Assert.AreEqual(shot.impact.hasFace, top.Find("Club/Face").gameObject.activeSelf);
            Assert.AreEqual(shot.impact.launchDirDegrees > 0, top.Find("Ball").localPosition.x > 0);

            // Nothing sticks out of the window, also not the cut off shaft, and the ray of a pointer ends in front of it.
            Bounds all = new Bounds();
            foreach (Renderer part in window.transform.Find("Panel").GetComponentsInChildren<MeshRenderer>())
                if (part.name != "Text") all.Encapsulate(part.bounds);
            Assert.LessOrEqual(all.extents.x, ImpactPanel.Size.x / 2);
            Assert.GreaterOrEqual(all.min.z, -window.front);
        }
        panel.Show(new Shot());  // from an export without clubs
        swing.Show(new Shot(), true);
        panel.Draw(0);
        swing.Draw(0, 0.04f);
        Assert.IsFalse(window.transform.Find("Panel").gameObject.activeSelf);
    }
}
