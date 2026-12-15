using TMPro;
using UnityEngine;

// The impact panel of range_studio/impact.py: the club and the ball close up and from above, with the numbers.
// It is a plate of 1 x 0.625 in front of that of its window. The pictures are real meshes, pressed nearly flat, in between
// the two. Places and sizes are the app's, for a panel 320 wide: x from the left, y from the top.
public class ImpactPanel
{
    const float Front = -0.022f, Flat = 0.03f;
    const float Width = 0.6f, Margin = 0.01f;  // in the window
    public static readonly Vector2 Size = new Vector2(Width + 2 * Margin, Window.TitleHeight + Width * 0.625f + Margin);

    static readonly Color32 FrameEdge = new Color32(218, 240, 222, 255),
        Amber = new Color32(255, 196, 93, 255), Blue = new Color32(112, 217, 255, 255), Outline = new Color32(8, 35, 33, 255),
        Dash = new Color32(150, 180, 176, 255), Pale = new Color32(221, 238, 230, 255), TeePeg = new Color32(236, 184, 77, 255);

    public readonly Window window;
    readonly GameObject root;
    readonly Mesh plate = new Mesh(), closeMesh = new Mesh(), topMesh = new Mesh();
    readonly Transform close, closeTurn, closeClub, closeBall, top, topClub, topBall, edge;
    readonly TextMeshPro note, name, launch, angles, speeds;
    Shot shown;
    float drawn;

    public ImpactPanel(Window window, Material near)
    {
        this.window = window;
        window.front = 0.02f;
        Rect place = window.Inside(Margin, Window.TitleHeight, Width, Width * 0.625f);
        note = window.AddText(place, 0.03f, TextAlignmentOptions.Center);
        root = AddGroup("Panel", window.transform).gameObject;
        root.transform.localPosition = place.center;
        root.transform.localScale = Vector3.one * Width;
        RangeBuilder.AddMesh("Plate", plate, near, root.transform);
        Mesh ball = ClubModel.Ball();

        close = AddGroup("Close-up", root.transform);
        closeTurn = AddGroup("Turned", close);
        closeClub = RangeBuilder.AddMesh("Club", closeMesh, near, closeTurn);
        closeBall = RangeBuilder.AddMesh("Ball", ball, near, closeTurn);

        // Seen from above, with the target at the top.
        top = AddGroup("Top view", root.transform);
        top.localPosition = At(253, 96, Front - 0.002f);
        top.localRotation = Quaternion.Euler(-90, 0, 0);
        top.localScale = new Vector3(7, 7 * Flat, 7) / 320;
        topClub = RangeBuilder.AddMesh("Club", topMesh, near, top);
        topBall = RangeBuilder.AddMesh("Ball", ball, near, top);
        var line = new FlatMesh();
        line.Polygon(Amber, new Vector3(-1, 4, -0.21f), new Vector3(-1, 4, 0.21f), new Vector3(1, 4, 0.21f), new Vector3(1, 4, -0.21f));
        edge = RangeBuilder.AddMesh("Face", line.FillIn(new Mesh()), near, topClub);

        name = AddText(10, 104, 15, 13, TextAlignmentOptions.Left);
        name.overflowMode = TextOverflowModes.Ellipsis;
        name.textWrappingMode = TextWrappingModes.NoWrap;
        launch = AddText(100, 191, 15, 12, TextAlignmentOptions.Right);
        AddText(10, 60, 157, 14, TextAlignmentOptions.Left).text = "<line-height=1.786em><color=#C5F379>Path\n<color=#FFC45D>Face\n<color=#70D9FF>Ball";
        angles = AddText(40, 106, 157, 14, TextAlignmentOptions.Right);
        speeds = AddText(100, 191, 157, 13, TextAlignmentOptions.Right);
        AddText(200, 302, 15, 13, TextAlignmentOptions.Center).text = "TOP VIEW";
        TextMeshPro target = AddText(200, 296, 182, 13, TextAlignmentOptions.Center);
        target.text = "Target";
        target.color = Pale;
    }

    public void Show(Shot shot)
    {
        bool usable = shot.club3d != null && shot.club3d.IsUsable && shot.impact?.velocity?.Length == 3;
        root.SetActive(usable);
        note.text = usable ? "" : "This shot has no club data.";
        if (!usable || shot == shown) return;
        shown = shot;
        drawn = float.NaN;
        Club3d club = shot.club3d;
        Impact hit = shot.impact;
        name.text = shot.club;
        launch.text = "Launch " + hit.launch;
        angles.text = $"<line-height=1.786em><color=#C5F379>{hit.path}\n<color=#FFC45D>{hit.face}\n<color=#70D9FF>{hit.launchDir}";
        speeds.text = $"<line-height=1.923em><color=#C5F379>{hit.clubSpeed}\n \n<color=#70D9FF>{hit.ballSpeed}";

        // The app looks from the side the golfer stands on and turns left and right around, so that the club comes from
        // the left for a right-handed golfer.
        float hand = Mathf.Sign(club.toe[0]);
        float size = club.wood ? 11.7f : 13.4f;
        var ball = new Vector2(hand > 0 ? 114 : 88, 81);
        Vector3 towards = new Vector3(-hand * Mathf.Cos(28 * Mathf.Deg2Rad), 0, Mathf.Sin(28 * Mathf.Deg2Rad));
        Vector3 away = -(towards * Mathf.Cos(10 * Mathf.Deg2Rad) + Vector3.up * Mathf.Sin(10 * Mathf.Deg2Rad));
        close.localPosition = At(ball.x, ball.y, Front + 0.01f);
        close.localScale = new Vector3(-size, size, size * Flat) / 320;
        closeTurn.localRotation = Quaternion.Inverse(Quaternion.LookRotation(away));
        ClubModel.Build(closeMesh, club, 1, 7);  // to just behind the frame
        ClubModel.Build(topMesh, club, 1, 10.5f);
        edge.localPosition = -Club3d.Vector(club.normal);
        edge.localRotation = Quaternion.LookRotation(Club3d.Vector(club.forward));
        edge.localScale = new Vector3(club.width, 1, 1);
        edge.gameObject.SetActive(hit.hasFace);
        DrawPlate(hit, ball, size, ClubModel.BallHeight(shot));
    }

    // From -1, the club on its way, to 0 as it hits the ball and 1 as the ball flies off.
    public void Draw(float phase)
    {
        if (shown == null) return;
        phase = Mathf.Clamp(phase, -1, 1);
        if (phase == drawn) return;
        drawn = phase;
        (float swing, Vector3 ball) = shown.impact.At(phase);
        Pose pose = shown.club3d.Swing(swing);
        closeClub.SetLocalPositionAndRotation(pose.position, pose.rotation);
        topClub.SetLocalPositionAndRotation(pose.position, pose.rotation);
        closeBall.localPosition = ball;
        topBall.localPosition = ball + Vector3.up * 10;  // over the arrow
    }

    void DrawPlate(Impact hit, Vector2 ball, float size, float height)
    {
        var shape = new FlatMesh();
        Rect whole = Area(0, 0, 320, 200), frame = Area(8, 24, 186, 97);
        Vector3[] hole = FlatMesh.RoundedOutline(frame, 8f / 320, Front);
        // The last point once more, to close the bands.
        shape.Band(Closed(FlatMesh.RoundedOutline(whole, 10f / 320, Front)), Closed(hole), RangeBuilder.Dark, RangeBuilder.Dark);
        Vector3 middle = frame.center;
        var inside = new Vector3(1 - 2f / 320 / frame.width, 1 - 2f / 320 / frame.height, 1);
        Vector3[] line = Closed(FlatMesh.RoundedOutline(frame, 8f / 320, Front - 0.0005f));
        shape.Band(line, System.Array.ConvertAll(line, point => middle + Vector3.Scale(point - middle, inside)), FrameEdge, FrameEdge);

        // Behind the close-up. The app's turf begins under the ball.
        const float back = -0.001f;
        float turf = ball.y + size * height;
        shape.Band(Row(24, back), Row(turf, back), new Color32(13, 43, 42, 255), new Color32(34, 85, 63, 255));
        shape.Band(Row(turf, back), Row(121, back), new Color32(57, 112, 49, 255), new Color32(57, 58, 49, 255));
        var shadow = new Vector3[24];
        for (int i = 0; i < shadow.Length; i++)
            shadow[i] = At(ball.x + 1.1f * size * Mathf.Cos(i * Mathf.PI / 12), turf + 2.2f * Mathf.Sin(i * Mathf.PI / 12), back - 0.0005f);
        shape.Polygon(new Color32(35, 67, 38, 255), shadow);
        if (height > 1)
        {
            float top = ball.y + 0.85f * size, wide = 0.35f * size, narrow = 0.1f * size, behind = back - 0.001f;  // the club, as in the app
            shape.Polygon(TeePeg, At(ball.x - wide, top, behind), At(ball.x + wide, top, behind), At(ball.x + narrow, turf, behind), At(ball.x - narrow, turf, behind));
        }

        for (int y = -65; y < 80; y += 9) Bar(new Vector2(253, 96 + y), new Vector2(253, 100 + y), 1, Dash, 0.0005f);
        if (hit.hasPath) Arrow(-15, hit.pathDegrees, 42, RangeBuilder.Mint);
        if (hit.hasLaunchDir) Arrow(57, hit.launchDirDegrees, 46, Blue);
        Bar(new Vector2(277, 177), new Vector2(277, 188), 1.4f, Pale, 0.001f);
        shape.Polygon(Pale, At(277, 174, Front - 0.001f), At(281, 180, Front - 0.001f), At(273, 180, Front - 0.001f));
        shape.FillIn(plate);

        // Ends this far from the ball in the direction it points.
        void Arrow(float end, float degrees, float length, Color32 color)
        {
            var along = new Vector2(Mathf.Sin(degrees * Mathf.Deg2Rad), -Mathf.Cos(degrees * Mathf.Deg2Rad));
            Vector2 side = new Vector2(-along.y, along.x) * 5, tip = new Vector2(253, 96) + along * end, neck = tip - along * 11;
            Bar(tip - along * length, neck, 5, Outline, 0.006f);
            Bar(tip - along * length, neck, 3, color, 0.0063f);
            shape.Polygon(color, At(tip.x, tip.y, Front - 0.0063f), At(neck.x + side.x, neck.y + side.y, Front - 0.0063f), At(neck.x - side.x, neck.y - side.y, Front - 0.0063f));
        }

        void Bar(Vector2 from, Vector2 to, float wide, Color32 color, float lift)
        {
            Vector2 side = new Vector2(from.y - to.y, to.x - from.x).normalized * (wide / 2);
            shape.Polygon(color, At(from.x + side.x, from.y + side.y, Front - lift), At(from.x - side.x, from.y - side.y, Front - lift),
                At(to.x - side.x, to.y - side.y, Front - lift), At(to.x + side.x, to.y + side.y, Front - lift));
        }

        static Vector3[] Row(float y, float z) => new[] { At(8, y, z), At(194, y, z) };
    }

    static Vector3[] Closed(Vector3[] outline)
    {
        var closed = new Vector3[outline.Length + 1];
        outline.CopyTo(closed, 0);
        closed[outline.Length] = outline[0];
        return closed;
    }

    static Vector3 At(float x, float y, float z) => new Vector3(x / 320 - 0.5f, 0.3125f - y / 320, z);

    static Rect Area(float left, float top, float width, float height) =>
        new Rect(left / 320 - 0.5f, 0.3125f - (top + height) / 320, width / 320, height / 320);

    static Transform AddGroup(string name, Transform parent)
    {
        Transform group = new GameObject(name).transform;
        group.SetParent(parent, false);
        return group;
    }

    TextMeshPro AddText(float left, float right, float y, float letters, TextAlignmentOptions alignment)
    {
        TextMeshPro text = window.AddText(Area(left, y - 40, right - left, 80), letters / 320, alignment);
        text.transform.SetParent(root.transform, false);
        text.transform.localPosition += Vector3.forward * (Front - 0.001f - text.transform.localPosition.z);
        return text;
    }
}
