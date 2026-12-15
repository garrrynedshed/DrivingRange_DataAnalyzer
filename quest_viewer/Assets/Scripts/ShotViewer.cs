using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.XR;
using UnityEngine.XR;
using UnityEngine.XR.OpenXR;

// Replays the exported shots. ProjectSetup builds the scene and fills in the fields.
public class ShotViewer : MonoBehaviour
{
    public enum View { Overview, Tee, Side, Landing }

    const int FastForward = 4;  // times as fast while a trigger is held

    // Sizes per metre of distance from the player, so things stay readable 200 m away.
    const float BallScale = 0.012f, TrailScale = 0.009f, ThinScale = 0.0025f;
    const float BoardScale = 0.0145f, FlagScale = 0.02f, TagScale = 0.022f, TeeScale = 0.016f;
    const float BallSize = 0.0427f, TrailSize = 0.03f, ThinSize = 0.008f;  // used up close
    const float TagWidth = 5;

    static readonly int ViewpointId = Shader.PropertyToID("_Viewpoint");

    public Transform rig;
    public TrackedPoseDriver eye;
    public LineRenderer trail, shadow, drop;
    public Windows windows;
    public Material ground, trees, flat, club, dots, tags, near;

    InputActionMap controls;
    InputAction play, step, nextView, nextClub, nextSession;
    List<Transform> boards, flags;
    Transform ball, tee, teeTag, distanceTag;
    TextMeshPro distance;
    GameObject deck;
    ClubSwing swing;
    ShotBrowser browser;  // null without shots
    Vector3[] trailPoints, shadowPoints;
    View view;
    Vector2 flightPlace, restPlace;  // of the distance tag, from the ball
    float time;
    bool headset, stickCentred = true;
    string notice = "";

    public ShotBrowser Browser => browser;
    public View Current => view;

    void Start()
    {
        controls = new InputActionMap("Viewer");
        play = AddButton("Play", "{RightHand}/primaryButton", "space");
        nextView = AddButton("View", "{RightHand}/secondaryButton", "v");
        nextClub = AddButton("Club", "{LeftHand}/primaryButton", "c");
        nextSession = AddButton("Session", "{LeftHand}/secondaryButton", "s");
        step = controls.AddAction("Step", InputActionType.Value, "<XRController>{RightHand}/thumbstick/x");
        step.AddCompositeBinding("1DAxis").With("Negative", "<Keyboard>/leftArrow").With("Positive", "<Keyboard>/rightArrow");

        var inputs = new List<XRInputSubsystem>();
        SubsystemManager.GetSubsystems(inputs);
        headset = inputs.Count > 0;
        eye.enabled = headset;  // without one the mouse turns the camera instead
        windows.AddInput(controls, headset);
        controls.Enable();
        if (headset) StartCoroutine(UseFloorOrigin(inputs));

        Open(LoadShots());
    }

    // Lays out the range and starts with the first shot.
    public void Open(ShotFile file)
    {
        float longest = 0;
        if (file != null)
        {
            browser = new ShotBrowser(file.shots);
            longest = file.shots.Max(shot => Enumerable.Range(0, shot.Points).Max(i => shot.Point(i).z));
        }
        RangeBuilder.AddLand(ground, trees);
        boards = RangeBuilder.AddBoards(longest, flat);
        flags = RangeBuilder.AddFlags(flat);
        deck = RangeBuilder.AddDeck(rig, near);
        ball = RangeBuilder.AddDot("Ball", true, dots);
        tee = RangeBuilder.AddDot("Tee", false, dots);
        teeTag = RangeBuilder.AddSign("TEE", Color.white, RangeBuilder.Dark, 2.6f, 0, tags);
        distanceTag = RangeBuilder.AddSign("", RangeBuilder.Mint, RangeBuilder.Dark, TagWidth, 0, tags);
        distance = distanceTag.GetComponentInChildren<TextMeshPro>();
        swing = new ClubSwing(club);
        foreach (Transform part in new[] { ball, tee, teeTag, distanceTag, swing.place }) part.gameObject.SetActive(browser != null);
        windows.Open(this, file, file != null ? notice
            : "shots.json is missing, empty or damaged. Export the shots again: the steps are in quest_viewer/README.md. " + notice);
        ShowShot();
    }

    void OnDestroy() => controls?.Dispose();

    InputAction AddButton(string name, string controller, string key)
    {
        InputAction button = controls.AddAction(name, InputActionType.Button, "<XRController>" + controller);
        button.AddBinding("<Keyboard>/" + key);
        return button;
    }

    // The headset can refuse until its session is running, so ask until it agrees.
    IEnumerator UseFloorOrigin(List<XRInputSubsystem> inputs)
    {
        OpenXRSettings.SetAllowRecentering(true);  // holding the Meta button faces the player down range again
        while (!inputs.All(input => input.TrySetTrackingOriginMode(TrackingOriginModeFlags.Floor)))
            yield return null;
        yield return new WaitForSeconds(0.5f);  // until the head is measured from the floor
        FaceDownRange();
        foreach (XRInputSubsystem input in inputs) input.trackingOriginUpdated += _ => StartCoroutine(FollowRecentering());
    }

    // The windows come along. The head is measured from the new place a moment later.
    IEnumerator FollowRecentering()
    {
        yield return null;
        yield return null;
        FaceDownRange();
    }

    void FaceDownRange()
    {
        windows.Arrange();
        PlacePlayer();
    }

    // The shots built into the app, or the ones copied to the headset since when those are newer.
    ShotFile LoadShots()
    {
        var builtIn = Resources.Load<TextAsset>("shots");
        ShotFile file = builtIn == null ? null : ShotFile.Parse(builtIn.text);

        string path = Path.Combine(Application.persistentDataPath, "shots.json");
        if (!File.Exists(path)) return file;
        ShotFile copied = null;
        try
        {
            copied = ShotFile.Parse(File.ReadAllText(path));
        }
        catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
        {
            Debug.LogWarning(e.Message);
        }
        if (copied == null) notice = "The shots.json copied to this device could not be read. Export the shots and copy it again.";
        return ShotFile.Later(file, copied);
    }

    void Update()
    {
        windows.Step(Time.deltaTime);
        if (!headset && !windows.UsesMouse) LookWithMouse();
        if (browser == null) return;

        int flick = ReadFlick();
        if (nextView.WasPressedThisFrame())
        {
            if (!headset) eye.transform.localRotation = Quaternion.identity;
            ChangeView((View)(((int)view + 1) % 4));
        }
        else if (play.WasPressedThisFrame()) ShowShot();
        else if (nextSession.WasPressedThisFrame()) { browser.NextSession(); ShowShot(); }
        else if (nextClub.WasPressedThisFrame()) { browser.NextClub(); ShowShot(); }
        else if (flick != 0) { browser.Step(flick); ShowShot(); }

        time += Time.deltaTime * (windows.Fast ? FastForward : 1);
        DrawShot();
    }

    // -1 or 1 once for each push of the stick, which has to come back to the middle before the next.
    int ReadFlick()
    {
        if (windows.UsesRightStick)
        {
            stickCentred = false;
            return 0;
        }
        float x = step.ReadValue<float>();
        if (Mathf.Abs(x) < 0.3f) stickCentred = true;
        if (!stickCentred || Mathf.Abs(x) < 0.7f) return 0;
        stickCentred = false;
        return x > 0 ? 1 : -1;
    }

    void LookWithMouse()
    {
        if (Mouse.current == null || !Mouse.current.leftButton.isPressed) return;
        Vector2 drag = Mouse.current.delta.ReadValue() * 0.15f;
        Vector3 angles = eye.transform.localEulerAngles;
        float pitch = Mathf.Clamp(Mathf.DeltaAngle(0, angles.x) - drag.y, -80, 80);
        eye.transform.localRotation = Quaternion.Euler(pitch, angles.y + drag.x, 0);
    }

    // Plays the selected shot from the start.
    public void ShowShot()
    {
        time = -ClubSwing.Lead;
        if (browser != null)
        {
            trailPoints = new Vector3[browser.Current.Points];
            shadowPoints = new Vector3[browser.Current.Points];
        }
        PlacePlayer();
    }

    public void ChangeView(View to) => Show(to, time);

    // The selected shot from this viewpoint, at this many seconds after it left the tee.
    public void Show(View from, float seconds)
    {
        view = from;
        time = seconds;
        PlacePlayer();
        if (browser != null) DrawShot();
    }

    // Where the player stands and faces for a shot that ends here. Only Overview and Side are above the ground.
    public static Pose Viewpoint(View view, Vector3 rest)
    {
        rest.y = 0;
        Vector3 downRange = rest.magnitude > 1 ? rest.normalized : Vector3.forward;
        Vector3 right = Vector3.Cross(Vector3.up, downRange);

        // Behind the ball and to its left, clear of the target line and far enough to see the ball on the tee.
        if (view == View.Tee) return new Pose(new Vector3(-1, 0, -3), Quaternion.identity);
        // Past where it stops, so it rolls towards the player.
        if (view == View.Landing)
            return new Pose(rest + downRange * 6 + right * 4, Quaternion.LookRotation(-downRange) * Quaternion.Euler(0, 8, 0));

        // Far enough to see the flight and the roll, and high enough to look over the trees. 37 degrees is the Windows app's.
        Vector3 ahead = view == View.Side ? -right : Quaternion.Euler(0, -37, 0) * Vector3.forward;
        float reach = Reach(rest);
        Vector3 position = rest / 2 - ahead * reach;
        Vector3 middle = (-position).normalized + (rest - position).normalized;
        // Turned a little to the right, which leaves room for the statistics beside the flight.
        Quaternion facing = Quaternion.LookRotation(middle) * Quaternion.Euler(0, 5, 0);
        return new Pose(position + Vector3.up * reach * (view == View.Side ? 0.27f : 0.22f), facing);
    }

    // How far away the raised viewpoints are.
    static float Reach(Vector3 rest) => Mathf.Max(20, rest.magnitude * 0.85f);

    // Cuts to the viewpoint in one step: moving the camera smoothly makes people sick in a headset.
    void PlacePlayer()
    {
        Vector3 rest = browser == null ? Vector3.forward * 200 : browser.Current.Point(browser.Current.Points - 1);
        Pose at = Viewpoint(view, rest);
        rig.SetPositionAndRotation(at.position, at.rotation);
        bool raised = at.position.y > 0;
        deck.SetActive(raised);

        // The scenery arranges itself around this. Past the shot the lawn turns hazy.
        float plain = Mathf.Max(Reach(rest), 120);
        Shader.SetGlobalVector(ViewpointId, new Vector4(at.position.x, at.position.y, at.position.z, plain));

        foreach (Transform flag in flags) PlaceUpright(flag, SizeAt(flag.position, FlagScale, 3.3f), 0);
        PlaceTag(teeTag, Vector3.zero, TeeScale, new Vector2(0, -2), float.MaxValue);
        shadow.textureScale = new Vector2(1 / (Mathf.Max(3, SizeAt(rest / 2, 0.02f, 0))), 1);

        // From above the distance goes over the ball, and once that has landed under it, clear of the boards behind.
        // From the ground the trail is there, so it goes to the side away from the tee.
        Vector3 head = eye.transform.position;
        float side = Vector3.SignedAngle(Vector3.zero - head, rest - head, Vector3.up) < 0 ? -1 : 1;
        flightPlace = raised ? new Vector2(0, 1.8f) : new Vector2(3.3f * side, -0.9f);
        restPlace = raised ? new Vector2(0, -2) : flightPlace;
        PlaceBoards();
        if (browser != null) swing.Show(browser.Current, view == View.Tee);

        // The deck goes under the player, who may have walked since facing down range.
        Vector3 under = eye.transform.localPosition;
        under.y = 0;
        deck.transform.localPosition = under;
        windows.KeepInReach();
        windows.Show();
    }

    // The nearest first. One that meets another, the shot or its tag gets a longer post, or is left out when that is not enough.
    void PlaceBoards()
    {
        Vector3 from = eye.transform.position;
        var taken = new List<Rect>();  // as the player sees it, in radians
        if (browser != null)
        {
            Shot shot = browser.Current;
            Vector2 seen = Vector2.zero;
            for (int i = 0; i < shot.Points; i++)
            {
                seen = Direction(OnGround(shot.Point(i), SizeAt(shot.Point(i), BallScale, BallSize)));
                taken.Add(Around(seen, Vector2.one * (2 * RangeBuilder.RingRadius * BallScale)));
            }
            taken.Add(Around(seen + restPlace * TagScale, new Vector2(TagWidth, RangeBuilder.SignHeight) * TagScale));
        }
        foreach (Transform board in boards.OrderBy(board => Vector3.Distance(from, board.position)))
        {
            float size = SizeAt(board.position, BoardScale, 0.4f);
            bool free = false;
            for (int step = 0; step < 3 && !free; step++)
            {
                PlaceUpright(board, size, 1.9f + 0.8f * step);  // two steps clear one board
                Rect place = Around(Direction(board.position),
                    new Vector2(RangeBuilder.BoardWidth, RangeBuilder.SignHeight) * (size / Vector3.Distance(from, board.position)));
                free = !taken.Any(place.Overlaps);
                if (free) taken.Add(place);
            }
            board.gameObject.SetActive(free);
        }
    }

    static Rect Around(Vector2 middle, Vector2 size) => new Rect(middle - size / 2, size);

    // How far to the right of straight ahead and above eye level a point is.
    Vector2 Direction(Vector3 point)
    {
        Vector3 to = Quaternion.Inverse(rig.rotation) * (point - eye.transform.position);
        return new Vector2(Mathf.Atan2(to.x, to.z), Mathf.Atan2(to.y, new Vector2(to.x, to.z).magnitude));
    }

    // Turned to the player, with its middle this many times its size above the ground.
    void PlaceUpright(Transform sign, float size, float lift)
    {
        Vector3 at = sign.position;
        Vector3 away = at - eye.transform.position;
        away.y = 0;
        sign.SetPositionAndRotation(new Vector3(at.x, size * lift, at.z), Quaternion.LookRotation(away));
        sign.localScale = Vector3.one * size;
    }

    // Beside a point as the player sees it, measured in letters, but not further away than this.
    void PlaceTag(Transform tag, Vector3 point, float scale, Vector2 place, float within)
    {
        Vector3 from = eye.transform.position, away = point - from;
        float size = away.magnitude * scale;
        away.y = 0;
        Quaternion facing = Quaternion.LookRotation(away);
        Vector3 to = point + facing * place * size - from;

        // Where that is below the ground or too far, closer by and smaller along the same line of sight.
        float closer = Mathf.Min(1, (from.y - 0.02f) / Mathf.Max(0.02f, size * RangeBuilder.SignHeight / 2 - to.y));
        closer = Mathf.Min(closer, within / to.magnitude);
        tag.SetPositionAndRotation(from + to * closer, facing);
        tag.localScale = Vector3.one * (size * closer);
    }

    void DrawShot()
    {
        Shot shot = browser.Current;

        Vector3 at = shot.PositionAt(time);
        PlaceDot(ball, at, 1);
        ball.gameObject.SetActive(!swing.HoldsBall(time));
        swing.Draw(time, SizeAt(Vector3.zero, BallScale, BallSize));
        windows.Draw(time);
        PlaceDot(tee, Vector3.zero, 0.8f);
        tee.gameObject.SetActive(time > 0.5f);
        teeTag.gameObject.SetActive(time > 0.5f);
        distanceTag.gameObject.SetActive(time > 0);

        // Every point already passed, then the ball itself.
        int passed = Mathf.Clamp(Mathf.CeilToInt(time / shot.step), 0, shot.Points - 1);
        for (int i = 0; i < passed; i++)
        {
            trailPoints[i] = OnGround(shot.Point(i), SizeAt(shot.Point(i), TrailScale, TrailSize));
            shadowPoints[i] = Below(shot.Point(i));
        }
        trailPoints[passed] = OnGround(at, SizeAt(at, TrailScale, TrailSize));
        shadowPoints[passed] = Below(at);
        DrawLine(trail, trailPoints, passed + 1, TrailScale, TrailSize);
        DrawLine(shadow, shadowPoints, passed + 1, ThinScale, ThinSize);

        drop.enabled = at.y > 0.5f;
        drop.SetPosition(0, ball.position);
        drop.SetPosition(1, shadowPoints[passed]);
        drop.startWidth = drop.endWidth = SizeAt(at, ThinScale, ThinSize);
        drop.textureScale = new Vector2(1 / SizeAt(at, 0.012f, 0), 1);

        // Closer than the boards, whose numbers would show through it.
        PlaceTag(distanceTag, ball.position, TagScale, time < shot.flightSeconds ? flightPlace : restPlace, 25);
        distance.SetText(windows.Fast ? "{0:1} yd <size=60%>4x" : "{0:1} yd", new Vector2(at.x, at.z).magnitude / RangeBuilder.Yard);
    }

    // Facing the player, this many times the size of the ball.
    void PlaceDot(Transform dot, Vector3 at, float share)
    {
        float size = SizeAt(at, BallScale, BallSize) * share;
        at = OnGround(at, size);
        dot.SetPositionAndRotation(at, Quaternion.LookRotation(at - eye.transform.position));
        dot.localScale = Vector3.one * size;
    }

    void DrawLine(LineRenderer line, Vector3[] points, int count, float scale, float smallest)
    {
        line.positionCount = count;
        line.SetPositions(points);
        line.startWidth = SizeAt(points[0], scale, smallest);
        line.endWidth = SizeAt(points[count - 1], scale, smallest);
    }

    // On the ground under a point of the flight.
    Vector3 Below(Vector3 point)
    {
        point.y = 0;
        return OnGround(point, SizeAt(point, ThinScale, ThinSize));
    }

    float SizeAt(Vector3 point, float scale, float smallest) =>
        Mathf.Max(smallest, Vector3.Distance(eye.transform.position, point) * scale);

    // Lifts something of this size so it lies on the ground instead of half in it.
    static Vector3 OnGround(Vector3 point, float size) => new Vector3(point.x, Mathf.Max(point.y, size / 2), point.z);
}
