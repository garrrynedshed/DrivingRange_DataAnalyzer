using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Shows what the app draws without a headset, to compare with the Windows app.
public static class Pictures
{
    const string Folder = "F:/DrivingRange_Data/build-evidence/quest-trial/renders";

    [MenuItem("Shot Viewer/Save pictures")]
    public static void Save()
    {
        if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        Directory.CreateDirectory(Folder);
        Shot[] shots = LoadAll().shots;
        SaveShot("long", shots.OrderBy(Distance).Last());
        SaveShot("short", shots.OrderBy(shot => Mathf.Abs(Distance(shot) - 51 * RangeBuilder.Yard)).First());
        // Ends behind the trees, as seen from Overview and Side.
        SaveShot("wide", shots.Where(shot => Distance(shot) < 130 * RangeBuilder.Yard).OrderBy(shot => shot.Point(shot.Points - 1).x).Last());
        SaveWindows();
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
    }

    static float Distance(Shot shot)
    {
        Vector3 rest = shot.Point(shot.Points - 1);
        return new Vector2(rest.x, rest.z).magnitude;
    }

    static void SaveShot(string name, Shot shot)
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.Open(new ShotFile { shots = new[] { shot }, graphs = LoadAll().graphs });
        Camera camera = viewer.eye.GetComponent<Camera>();
        camera.fieldOfView = 75;
        foreach (ShotViewer.View view in System.Enum.GetValues(typeof(ShotViewer.View)))
        {
            viewer.Show(view, shot.flightSeconds * 0.65f);
            SavePicture(camera, $"{name}_{view}_flight");
            viewer.Show(view, shot.Points * shot.step);
            SavePicture(camera, $"{name}_{view}_rest");
        }
        viewer.Show(ShotViewer.View.Overview, 0);
        camera.transform.localRotation = Quaternion.Euler(45, 0, 0);
        SavePicture(camera, name + "_Overview_down");
    }

    // The windows as at the first start, then used in several ways.
    static void SaveWindows()
    {
        ShotViewer viewer = OpenAll();
        Camera camera = viewer.eye.GetComponent<Camera>();
        camera.fieldOfView = 80;
        Shot shot = viewer.Browser.Current;
        foreach (ShotViewer.View view in System.Enum.GetValues(typeof(ShotViewer.View)))
            foreach ((string moment, float time) in new[] { ("1_start", -ClubSwing.Lead), ("2_backswing", -ClubSwing.Lead / 2), ("3_contact", 0),
                ("4_flight", shot.flightSeconds / 2), ("5_rest", shot.Points * shot.step) })
            {
                viewer.Show(view, time);
                SavePicture(camera, $"windows_{view}_{moment}", 2400, 1000);
                if (time != -ClubSwing.Lead / 2 && time != 0 || view != ShotViewer.View.Tee && view != ShotViewer.View.Overview) continue;
                // What the player sees when looking at the ball.
                camera.transform.LookAt(view == ShotViewer.View.Tee ? new Vector3(-0.25f, 0.35f, 0) : Vector3.zero);
                camera.fieldOfView = 30;
                SavePicture(camera, $"swing_{view}_{moment}", 1200, 900);
                camera.transform.localRotation = Quaternion.identity;
                camera.fieldOfView = 80;
            }
        // As wide and high as the headset shows: 110 by 96 degrees.
        camera.fieldOfView = 96;
        foreach (ShotViewer.View view in new[] { ShotViewer.View.Overview, ShotViewer.View.Tee })
        {
            viewer.Show(view, shot.flightSeconds / 2);
            SavePicture(camera, $"headset_first_{view}", 1800, 1400);
        }
        viewer.Show(ShotViewer.View.Overview, ClubSwing.Lead / 2);

        // As sharp as in the headset: 25 pixels a degree.
        Window Find(string name) => viewer.windows.all.Find(window => window.name == name);
        foreach (Window window in viewer.windows.all.Where(window => window.isActiveAndEnabled).ToArray())
            LookAt(window, "headset_" + (window.name == "Graph" ? window.GetComponent<GraphWindow>().title : window.name));

        // A hand that points at a button and one that holds a large window, close by.
        Window statistics = Find("Shot statistics"), graph = Find("Graph");
        var right = new Pointer("Right", viewer.rig, viewer.near, viewer.windows.ray);
        var left = new Pointer("Left", viewer.rig, viewer.near, viewer.windows.ray);
        PointAt(right, statistics, statistics.buttons[0].place.center, new Vector3(0.25f, 1.2f, 0.3f), default);
        LookAt(statistics, "headset_pointing");
        PointAt(left, graph, new Vector2(0.2f, 0.5f), new Vector3(-0.25f, 1.2f, 0.3f), new Vector2(0.25f, 0));
        PointAt(left, graph, new Vector2(0.2f, 0.5f), new Vector3(-0.25f, 1.2f, 0.3f), new Vector2(0, -0.15f));
        LookAt(graph, "headset_large");

        viewer = OpenAll();
        camera = viewer.eye.GetComponent<Camera>();
        camera.fieldOfView = 80;
        Window menu = Find("Session viewer");
        menu.closed = false;
        viewer.windows.Arrange();
        viewer.Show(ShotViewer.View.Overview, 2.5f);
        SavePicture(camera, "menu_Overview", 2400, 1000);
        viewer.Show(ShotViewer.View.Tee, 2.5f);
        SavePicture(camera, "menu_Tee", 2400, 1000);
        LookAt(menu, "headset_menu");

        statistics = Find("Shot statistics");
        for (int i = 0; i < 4; i++) statistics.buttons[0].press();
        camera.transform.localRotation = Quaternion.identity;
        camera.fieldOfView = 80;
        SavePicture(camera, "added_Overview", 2400, 1000);
        menu.closed = true;
        statistics.buttons[1].press();
        foreach (int turn in new[] { -90, 0, 90, 180 })
        {
            camera.transform.localRotation = Quaternion.Euler(0, turn, 0);
            SavePicture(camera, $"six_{turn}", 1500, 1000);
        }
        viewer.Show(ShotViewer.View.Tee, 2.5f);
        camera.transform.localRotation = Quaternion.identity;
        SavePicture(camera, "six_Tee", 2400, 1000);

        void LookAt(Window window, string name)
        {
            camera.transform.localRotation = Quaternion.LookRotation(window.transform.localPosition - camera.transform.localPosition);
            camera.fieldOfView = 58.4f;
            SavePicture(camera, name, 1600, 1600);
        }

        void PointAt(Pointer pointer, Window window, Vector2 at, Vector3 from, Vector2 push)
        {
            Vector3 to = window.transform.localPosition + window.transform.localRotation * (at * window.Scale);
            pointer.Step(new Pointer.Reading { tracked = true, grip = window.name == "Graph", push = push, ray = new Ray(from, to - from) },
                camera.transform.localPosition, viewer.windows.all);
        }
    }

    static ShotFile LoadAll() => ShotFile.Parse(File.ReadAllText("Assets/Resources/shots.json"));

    static ShotViewer OpenAll()
    {
        EditorSceneManager.OpenScene("Assets/Scenes/Range.unity");
        var viewer = Object.FindAnyObjectByType<ShotViewer>();
        viewer.Open(LoadAll());
        viewer.Browser.NextSession();
        viewer.Browser.Step(7);
        return viewer;
    }

    static void SavePicture(Camera camera, string name, int width = 1600, int height = 900)
    {
        var target = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = 4 };
        camera.targetTexture = target;
        camera.Render();
        RenderTexture.active = target;
        var picture = new Texture2D(target.width, target.height, TextureFormat.RGB24, false);
        picture.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
        File.WriteAllBytes($"{Folder}/{name}.png", picture.EncodeToPNG());
        RenderTexture.active = camera.targetTexture = null;

        // A batch run has no statistics. This counts everything, also what is outside the picture.
        // The trees are drawn twice, for their shadows, and the sky is one more.
        var drawn = Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None).Where(renderer => renderer.enabled).ToArray();
        long triangles = drawn.Sum(renderer =>
            renderer is LineRenderer line ? 2 * Mathf.Max(0, line.positionCount - 1)
            : !renderer.TryGetComponent(out MeshFilter shape) || shape.sharedMesh == null ? 0
            : shape.sharedMesh.triangles.Length / 3 * (renderer.name == "Trees" ? 2 : 1));
        Debug.Log($"Saved {name}.png: at most {drawn.Length + 2} draw calls, {triangles} triangles");
        Object.DestroyImmediate(picture);
        Object.DestroyImmediate(target);
    }
}
