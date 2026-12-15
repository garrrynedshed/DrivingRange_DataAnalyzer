using System;
using System.Collections.Generic;
using System.Linq;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.XR;
using UnityEngine.XR.OpenXR.Input;

// The windows around the player, and what the hands and the mouse do with them. They stand in the player's own space, so
// they stay where they are when the viewpoint or the shot changes.
public class Windows : MonoBehaviour
{
    const string SavedAs = "windows";
    const int MostGraphs = 6;
    const float Distance = 1.6f, Middle = -0.1f;  // of the windows from the player's eyes
    const float StatisticsHeight = 0.78f, ControlsHeight = 0.365f, ColumnWidth = 0.71f, StatisticsTurn = 42.5f;

    // Where graph windows belong: the first beside the shot on the left and then on the right, outside the statistics.
    // The others share what is left around the player. Degrees to the right, and size.
    static readonly Vector2[] GraphSpots =
    {
        new Vector2(-67.5f, 1), new Vector2(80.5f, 1), new Vector2(-112.4f, 0.81f), new Vector2(125.4f, 0.81f), new Vector2(-153.1f, 0.81f), new Vector2(166.1f, 0.81f)
    };

    public Material near, pictures, ray;

    public readonly List<Window> all = new List<Window>();
    readonly List<GraphWindow> graphs = new List<GraphWindow>();
    ShotViewer viewer;
    ShotFile file;
    [NonSerialized] public Layout saved;  // how the player left them the last time
    Transform player, eye;
    Camera sight;
    Vector3 home;  // where the player's head was when the windows were put around it
    bool hidden, headset;
    Window statistics, controls;
    MenuWindow menu;
    ImpactPanel impact;
    TextMeshPro heading, table;
    Window.Button addGraph, showImpact, showControls;

    Hand left, right;
    Pointer mouse;
    InputAction hide, openMenu, fast;

    class Hand
    {
        public Pointer pointer;
        public XRNode node;
        public InputAction position, rotation, tracked, grip, trigger, stick;

        public Pointer.Reading Read(float seconds)
        {
            Vector2 push = stick.ReadValue<Vector2>();
            return new Pointer.Reading
            {
                tracked = tracked.IsPressed(),
                grip = grip.IsPressed(),
                trigger = trigger.IsPressed(),
                push = push.magnitude > 0.25f ? push * seconds : Vector2.zero,
                ray = new Ray(position.ReadValue<Vector3>(), rotation.ReadValue<Quaternion>() * Vector3.forward)
            };
        }
    }

    // The replay runs faster while a trigger is held.
    public bool Fast => left != null && (left.pointer.Fast || right.pointer.Fast || fast.IsPressed());
    public bool UsesRightStick => right != null && right.pointer.UsesStick;
    public bool UsesMouse => mouse != null && (mouse.Busy || mouse.Held != null);

    public void AddInput(InputActionMap map, bool headset)
    {
        this.headset = headset;
        saved = Layout.Parse(PlayerPrefs.GetString(SavedAs));
        hide = AddButton(map, "Hide windows", "<XRController>{LeftHand}/thumbstickClicked", "<Keyboard>/h");
        openMenu = AddButton(map, "Session viewer", "<XRController>{LeftHand}/menu", "<Keyboard>/m");
        fast = map.AddAction("Fast", InputActionType.Button, "<Keyboard>/f");
        left = AddHand(map, "Left", XRNode.LeftHand);
        right = AddHand(map, "Right", XRNode.RightHand);
    }

    static InputAction AddButton(InputActionMap map, string name, string controller, string key)
    {
        InputAction button = map.AddAction(name, InputActionType.Button, controller);
        button.AddBinding(key);
        return button;
    }

    Hand AddHand(InputActionMap map, string name, XRNode node)
    {
        string controller = $"<XRController>{{{name}Hand}}/";
        InputAction tracked = map.AddAction(name + " tracked", InputActionType.Button, controller + "isTracked");
        tracked.wantsInitialStateCheck = true;  // it can be tracked before this listens
        return new Hand
        {
            node = node,
            position = map.AddAction(name + " position", InputActionType.Value, controller + "pointerPosition"),
            rotation = map.AddAction(name + " rotation", InputActionType.Value, controller + "pointerRotation"),
            tracked = tracked,
            grip = map.AddAction(name + " grip", InputActionType.Button, controller + "gripPressed"),
            trigger = map.AddAction(name + " trigger", InputActionType.Button, controller + "triggerPressed"),
            stick = map.AddAction(name + " stick", InputActionType.Value, controller + "thumbstick")
        };
    }

    public void Open(ShotViewer viewer, ShotFile file, string message)
    {
        this.viewer = viewer;
        this.file = file;
        player = viewer.rig;
        eye = viewer.eye.transform;
        sight = eye.GetComponent<Camera>();
        home = eye.localPosition;

        if (message != "")
        {
            Window window = Add("Message", new Vector2(1, 0.36f), new Vector2(0, 0.3f), true);
            window.closed = false;
            window.AddText(window.Inside(Window.Margin, Window.TitleHeight, 0.94f, 0.24f), 0.034f, TextAlignmentOptions.TopLeft).text = message;
            AddClose(window);
        }
        if (file != null)
        {
            AddStatistics();
            AddControls();
            // Above the flight from every viewpoint, between the first graph and the menu. From the ground the top of a high
            // shot can pass behind the menu.
            impact = new ImpactPanel(Add("Impact", ImpactPanel.Size, new Vector2(-30.5f, 0.51f), false), near);
            AddClose(impact.window);
            menu = new MenuWindow(Add("Session viewer", MenuWindow.Size, new Vector2(5.5f, 0.8f), true, 0.75f), viewer);
            AddClose(menu.window);
            if (saved == null) foreach (string title in new[] { "Dispersion", "Carry vs total" }) AddGraph(title);
            else
                foreach (Layout.Place place in saved.windows.Where(place => place.graph != "").Take(MostGraphs))
                {
                    Window window = AddGraph(place.graph);
                    window.fromHead = place.from;
                    window.Scale = place.size;
                }
        }
        if (left != null)
        {
            left.pointer = new Pointer("Left", player, near, ray);
            right.pointer = new Pointer("Right", player, near, ray);
            mouse = new Pointer("Mouse", player, near, ray);
        }
        Arrange();
    }

    // A window that belongs this many degrees to the right and this much above the player's eyes. It opens where the player
    // left it, and closed if it was.
    public Window Add(string name, Vector2 size, Vector2 spot, bool startsClosed, float startSize = 1)
    {
        Window window = Window.Add(name, player, size, near);
        window.spot = window.fromHead = WindowMath.Around(spot.x, spot.y, Distance);
        window.closed = window.startsClosed = startsClosed;
        window.Scale = window.startSize = startSize;
        Layout.Place place = saved?.windows.Find(place => place.name == name);
        if (place != null)
        {
            window.fromHead = place.from;
            window.Scale = place.size;
            window.closed = place.closed;
        }
        all.Add(window);
        return window;
    }

    void AddClose(Window window)
    {
        window.AddButton(window.Inside(window.size.x - Window.Margin - 0.066f, 0.012f, 0.066f, 0.066f), null, "x", () => Close(window));
        window.Redraw();
    }

    void AddStatistics()
    {
        // Above the controls, together as high as a graph window.
        float up = Middle + (GraphWindow.Size.y - StatisticsHeight) / 2;
        statistics = Add("Shot statistics", new Vector2(ColumnWidth, StatisticsHeight), new Vector2(StatisticsTurn, up), false);
        float width = ColumnWidth - 2 * Window.Margin;
        heading = statistics.AddText(statistics.Inside(Window.Margin, Window.TitleHeight, width, 0.13f), 0.029f, TextAlignmentOptions.TopLeft);
        table = statistics.AddText(statistics.Inside(Window.Margin, 0.215f, width, 0.47f), 0.029f, TextAlignmentOptions.TopLeft);
        float top = StatisticsHeight - Window.Margin - 0.062f;
        addGraph = statistics.AddButton(statistics.Inside(Window.Margin, top, 0.2f, 0.062f), "Add graph", null, OpenAnotherGraph);
        statistics.AddButton(statistics.Inside(Window.Margin + 0.22f, top, 0.25f, 0.062f), "Reset windows", null, PutBack);
        showImpact = statistics.AddButton(statistics.Inside(ColumnWidth - Window.Margin - 0.295f, 0.014f, 0.13f, 0.062f), "Impact", null, () => Toggle(impact.window));
        showControls = statistics.AddButton(statistics.Inside(ColumnWidth - Window.Margin - 0.15f, 0.014f, 0.15f, 0.062f), "Controls", null, () => Toggle(controls));
    }

    void AddControls()
    {
        float up = Middle - (GraphWindow.Size.y - ControlsHeight) / 2;
        controls = Add("Controls", new Vector2(ColumnWidth, ControlsHeight), new Vector2(StatisticsTurn, up), false);
        string[] rows = headset
            ? new[]
            {
                "Side grip|move the window you point at. The stick", "|then sets how far away and how large it is",
                "Trigger|press a button. Elsewhere: 4x speed",
                "A    B|play again    change the view", "X    Y|next club    next session", "Right stick|previous / next shot",
                "Left stick|press it to hide or show the windows", "Menu button|session viewer: choose another shot",
                "Turn around|graphs on your left and right"
            }
            : new[]
            {
                "Drag a window|move it. The wheel sets how far away it", "|is, and with Shift how large",
                "Drag elsewhere|look around. Hold F: 4x speed",
                "Space    V|play again    change the view", "C    S|next club    next session", "Left / Right|previous / next shot",
                "H|hide or show the windows", "M|session viewer: choose another shot",
                "Look around|graphs on your left and right"
            };
        controls.AddText(controls.Inside(Window.Margin, Window.TitleHeight - 0.01f, ColumnWidth - Window.Margin, 0.28f), 0.0255f, TextAlignmentOptions.TopLeft).text =
            string.Join("\n", rows.Select(row => "<color=#C5F379>" + row.Replace("|", "</color><pos=29%>")));
        AddClose(controls);
    }

    Window AddGraph(string title)
    {
        Vector2 spot = GraphSpots[graphs.Count];
        Window window = Window.Add("Graph", player, GraphWindow.Size, near);
        window.spot = window.fromHead = WindowMath.Around(spot.x, Middle, Distance);
        window.Scale = window.startSize = spot.y;
        graphs.Add(GraphWindow.Add(window, title, this));
        all.Add(window);
        return window;
    }

    // In front of the player and closer than the others, to be moved from there. It starts with a graph that is not open yet.
    void OpenAnotherGraph()
    {
        if (graphs.Count == MostGraphs) return;
        List<Graph> choice = file.GraphsFor(viewer.Browser.Current);
        Graph graph = choice.Find(graph => graphs.All(open => open.title != graph.title)) ?? choice.FirstOrDefault();
        if (graph == null) return;
        Window window = AddGraph(graph.title);
        window.Scale = 0.75f;
        Vector3 place = eye.localPosition + WindowMath.Around(0, Middle, 1.2f);
        // Enough closer than the one before not to cut through it.
        while (all.Any(other => other != window && Vector3.Distance(other.transform.localPosition, place) < 0.1f)) place += new Vector3(-0.07f, 0.05f, -0.1f);
        window.fromHead = place - home;
        Put(window);
        Show();
        Save();
    }

    public bool Wants(string picture) => graphs.Any(graph => graph.Wants(picture));

    public void Close(Window window)
    {
        GraphWindow graph = graphs.Find(graph => graph.window == window);
        window.closed = true;
        window.gameObject.SetActive(false);
        if (graph != null)
        {
            graphs.Remove(graph);
            all.Remove(window);
            Destroy(window.gameObject);
        }
        ShowButtons();
        Save();
    }

    // Opens or closes a window where the player left it.
    void Toggle(Window window)
    {
        window.closed = !window.closed;
        Put(window);
        ShowButtons();
        Save();
    }

    // Back around the player, as at the first start. Graph windows stay open.
    void PutBack()
    {
        for (int i = 0; i < graphs.Count; i++)
        {
            graphs[i].window.spot = WindowMath.Around(GraphSpots[i].x, Middle, Distance);
            graphs[i].window.startSize = GraphSpots[i].y;
        }
        foreach (Window window in all)
        {
            window.Scale = window.startSize;
            window.fromHead = window.spot;
            window.closed &= window.startsClosed;
        }
        Arrange();
        ShowButtons();
        Save();
    }

    // Puts the windows around the player's head, where it is now.
    public void Arrange()
    {
        home = eye.localPosition;
        foreach (Window window in all) Put(window);
    }

    void Put(Window window)
    {
        window.gameObject.SetActive(!hidden && !window.closed);
        window.transform.localPosition = WindowMath.Limit(home + window.fromHead, window.size.y * window.Scale, eye.localPosition);
        window.transform.localRotation = WindowMath.Facing(window.transform.localPosition, eye.localPosition);
    }

    // For someone who walked into a window, or far away from it.
    public void KeepInReach()
    {
        foreach (Window window in all)
        {
            Vector3 at = window.transform.localPosition, reachable = WindowMath.Limit(at, window.size.y * window.Scale, eye.localPosition);
            if ((at - reachable).sqrMagnitude < 1e-6f) continue;
            window.transform.localPosition = reachable;
            window.transform.localRotation = WindowMath.Facing(reachable, eye.localPosition);
        }
    }

    // Fills the windows for the selected shot.
    public void Show()
    {
        if (file == null || hidden) return;
        Shot shot = viewer.Browser.Current;
        heading.text = $"<size=130%><b><color=#C5F379>{shot.golfer}</color></b></size>\n<color=#C5F379>{shot.club}</color>, {shot.session}"
            + (shot.mishit ? "  |  <color=#FFC45D>poor strike</color>\n" : "\n")
            + $"Shot {shot.number} of {shot.count}<size=80%><color=#C5F379>    View: {viewer.Current}    Clubs: {viewer.Browser.Club ?? "All"}";
        table.text = "<color=#C5F379>Statistic<pos=45%>This shot<pos=71%>Club average*</color>\n"
            + string.Join("\n", shot.stats.Select(stat => $"{stat.name}<pos=45%>{stat.shot}<pos=71%>{stat.average}"))
            + "\n<size=80%><color=#C5F379>* solid strikes with this club in this session";
        impact.Show(shot);
        foreach (GraphWindow graph in graphs) graph.Show(file, shot);
        ShowButtons();
        if (!menu.window.closed) menu.Show();
    }

    // Moves what moves in a window along with the replay, this many seconds after the hit.
    public void Draw(float time) => impact.Draw(time / ClubSwing.Lead);

    void ShowButtons()
    {
        if (file == null) return;
        addGraph.text.alpha = graphs.Count < MostGraphs ? 1 : 0.35f;
        showImpact.chosen = !impact.window.closed;
        showControls.chosen = !controls.closed;
        statistics.Redraw();
    }

    // Reads the controllers or the mouse. Called before the viewer reads its own controls.
    public void Step(float seconds)
    {
        if (hide.WasPressedThisFrame() && !left.pointer.UsesStick) Hide(!hidden);
        if (openMenu.WasPressedThisFrame() && menu != null)
        {
            menu.window.closed = !menu.window.closed && !hidden;
            Hide(false);
            Save();
        }
        if (headset)
        {
            Step(left, seconds);
            Step(right, seconds);
        }
        else if (Mouse.current != null) Step(mouse, ReadMouse());
    }

    public void Hide(bool hide)
    {
        hidden = hide;
        foreach (Window window in all) window.gameObject.SetActive(!hidden && !window.closed);
        if (!hidden) KeepInReach();  // the player can have walked to where they are
        Show();
    }

    void Step(Hand hand, float seconds)
    {
        Step(hand.pointer, hand.Read(seconds));
        if (hand.pointer.Tick) OpenXRInput.SendHapticImpulse(InputDevices.GetDeviceAtXRNode(hand.node), 0.35f, 0, 0.02f);
    }

    void Step(Pointer pointer, Pointer.Reading now)
    {
        pointer.Step(now, eye.localPosition, all);
        // Grabbed from the other hand.
        if (pointer.Held != null && pointer.Tick)
            foreach (Pointer other in new[] { left.pointer, right.pointer })
                if (other != pointer && other.Held == pointer.Held) other.Release();
        if (pointer.Dropped == null) return;
        pointer.Dropped.fromHead = pointer.Dropped.transform.localPosition - home;
        Save();
    }

    Pointer.Reading ReadMouse()
    {
        Ray ray = sight.ScreenPointToRay(Mouse.current.position.ReadValue());
        float wheel = Mathf.Clamp(Mouse.current.scroll.ReadValue().y, -1, 1) * 0.15f;
        bool sideways = Keyboard.current != null && Keyboard.current.shiftKey.isPressed;
        bool pressed = Mouse.current.leftButton.isPressed;
        return new Pointer.Reading
        {
            tracked = true, oneButton = true, grip = pressed, trigger = pressed,
            ray = new Ray(player.InverseTransformPoint(ray.origin), player.InverseTransformDirection(ray.direction)),
            push = sideways ? new Vector2(wheel, 0) : new Vector2(0, wheel)
        };
    }

    // How the windows stand now.
    public Layout Remember() => new Layout
    {
        windows = all.Where(window => window.name != "Message").Select(window => new Layout.Place
        {
            name = window.name,
            graph = graphs.Find(graph => graph.window == window)?.title ?? "",
            from = window.fromHead,
            size = window.Scale,
            closed = window.closed
        }).ToList()
    };

    public void Save()
    {
        if (!Application.isPlaying || file == null) return;  // without shots only the message is open
        PlayerPrefs.SetString(SavedAs, Remember().ToJson());
        PlayerPrefs.Save();
    }
}
