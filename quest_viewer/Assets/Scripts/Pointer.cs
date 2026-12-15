using System.Collections.Generic;
using UnityEngine;

// What one hand or the mouse does with the windows. Places are in the player's own space.
public class Pointer
{
    public struct Reading
    {
        public bool tracked, grip, trigger;
        public bool oneButton;  // the mouse: the same button presses buttons and grabs windows
        public Ray ray;
        public Vector2 push;  // of the stick or the wheel, times the seconds it lasted
    }

    const float RowsPerSecond = 10, ClosestGrip = 0.3f, FurthestGrip = 5.5f;

    public Window Held { get; private set; }
    public Window On { get; private set; }  // the window pointed at
    public Window.Button Target { get; private set; }
    public bool Fast { get; private set; }  // the trigger is held, and not for a button
    public bool Busy { get; private set; }  // the trigger was pulled on a window
    public bool Tick { get; private set; }  // came onto a button or grabbed a window just now
    public Window Dropped { get; private set; }  // just now
    public bool UsesStick => Held != null || list != null;

    ScrollList list;
    Vector2 at;  // where it points on the window, at the size that has now
    Vector2 grabbed;  // the same for a window of size 1
    float reach;
    bool gripWas, triggerWas;

    readonly LineRenderer line;
    readonly MeshFilter glow, lit;
    readonly Transform dot;

    public Pointer(string name, Transform player, Material near, Material ray)
    {
        line = new GameObject(name + " ray").AddComponent<LineRenderer>();
        line.transform.SetParent(player, false);
        line.useWorldSpace = false;
        line.sharedMaterial = ray;
        line.startWidth = 0.004f;
        line.endWidth = 0.002f;
        line.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        glow = RangeBuilder.AddMesh(name + " glow", new Mesh(), near, player).GetComponent<MeshFilter>();
        lit = RangeBuilder.AddMesh(name + " lit button", new Mesh(), near, player).GetComponent<MeshFilter>();
        var ring = new FlatMesh();
        ring.Ring(Color.white, 0, 0.5f);
        ring.Ring(RangeBuilder.Dark, 0.49f, 0.75f);
        dot = RangeBuilder.AddMesh(name + " dot", ring.FillIn(new Mesh()), near, player);
        Draw(default);
    }

    public void Step(Reading now, Vector3 head, List<Window> windows)
    {
        Tick = false;
        Dropped = null;
        bool gripDown = now.grip && !gripWas, triggerDown = now.trigger && !triggerWas;
        gripWas = now.grip;
        triggerWas = now.trigger;
        Busy &= now.trigger;
        Fast &= now.trigger;

        if (Held != null && !(now.tracked && now.grip && Held.isActiveAndEnabled)) Release();
        if (Held == null) Aim(now, windows);
        if (triggerDown)
        {
            Busy = On != null;
            if (Target != null)
            {
                Target.press();  // can close the window
                Draw(default);
                return;
            }
            Fast = true;
        }
        if (Held == null && On != null && (Target == null || !now.oneButton))
        {
            if (gripDown) Grab();
            else if (now.oneButton && list == null && now.push != Vector2.zero)
            {
                Grab();  // the wheel moves the window under it
                Tick = false;
                Follow(now, head);
                Release();
            }
        }

        if (Held != null) Follow(now, head);
        else list?.Scroll(now.push.y * RowsPerSecond);
        Draw(now);
    }

    // Leaves the window where it is.
    public void Release()
    {
        Dropped = Held;
        Held = null;
    }

    void Aim(Reading now, List<Window> windows)
    {
        Window.Button before = Target;
        On = null;
        reach = float.MaxValue;
        if (now.tracked)
            foreach (Window window in windows)
            {
                Transform place = window.transform;
                if (window.isActiveAndEnabled && WindowMath.Hit(now.ray, place.localPosition, place.localRotation, window.size * window.Scale,
                    out Vector2 on, out float distance) && distance < reach)
                {
                    On = window;
                    at = on;
                    reach = distance;
                }
            }
        Target = On == null ? null : On.ButtonAt(at / On.Scale);
        list = On == null ? null : On.ListAt(at / On.Scale);
        Tick = Target != null && Target != before;
    }

    void Grab()
    {
        Held = On;
        grabbed = at / Held.Scale;
        Target = null;
        list = null;
        Tick = true;
    }

    // Up or down brings it further away or closer, left or right makes it smaller or larger.
    void Follow(Reading now, Vector3 head)
    {
        if (Mathf.Abs(now.push.y) > Mathf.Abs(now.push.x)) reach = Mathf.Clamp(reach * Mathf.Exp(now.push.y), ClosestGrip, FurthestGrip);
        else Held.Scale = Mathf.Clamp(Held.Scale * Mathf.Exp(now.push.x), WindowMath.Smallest, WindowMath.Largest);

        Transform place = Held.transform;
        at = grabbed * Held.Scale;
        Vector3 middle = WindowMath.Follow(now.ray.GetPoint(reach), at, head, place.localPosition);
        place.localPosition = WindowMath.Limit(middle, Held.size.y * Held.Scale, head);
        place.localRotation = WindowMath.Facing(place.localPosition, head);
    }

    void Draw(Reading now)
    {
        Window window = now.tracked ? Held != null ? Held : On : null;
        Show(glow, window, window == null ? null : window.glow);
        Show(lit, window, Target?.lit);
        bool shown = window != null && !now.oneButton;  // the mouse has its own arrow
        line.enabled = shown;
        dot.gameObject.SetActive(shown);
        if (!shown) return;
        Transform place = window.transform;
        Vector3 end = place.localPosition + place.localRotation * new Vector3(at.x, at.y, -window.front * window.Scale);
        line.SetPosition(0, now.ray.origin);
        line.SetPosition(1, end);
        dot.localPosition = end;
        dot.localRotation = place.localRotation;
        dot.localScale = Vector3.one * Vector3.Distance(now.ray.origin, end) * 0.01f;
    }

    static void Show(MeshFilter shape, Window window, Mesh mesh)
    {
        bool shown = window != null && mesh != null;
        shape.gameObject.SetActive(shown);
        if (!shown) return;
        shape.sharedMesh = mesh;
        shape.transform.localPosition = window.transform.localPosition;
        shape.transform.localRotation = window.transform.localRotation;
        shape.transform.localScale = window.transform.localScale;
    }
}
