using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;

// A rounded plate with a title, buttons and lists. Anything else can be placed under its transform: its middle is the
// origin, x points right, y up and a negative z towards the player, in metres at the size it starts with.
public class Window : MonoBehaviour
{
    public const float TitleHeight = 0.09f, Margin = 0.03f;

    static readonly Color32 Edge = new Color32(143, 184, 168, 255), ButtonGreen = new Color32(32, 76, 63, 255),
        Pointed = new Color32(62, 128, 104, 255), Chosen = new Color32(79, 122, 48, 255);

    public Vector2 size;
    public bool closed, startsClosed;
    public float front = 0.008f;  // how far it comes towards the player, where the ray of a pointer ends
    public Vector3 spot;  // where it belongs, measured from the player's head
    public float startSize = 1;  // the scale it has there
    public Vector3 fromHead;  // where the player left it
    public Mesh glow;  // its edge while a pointer is on it
    public readonly List<Button> buttons = new List<Button>();
    public readonly List<ScrollList> lists = new List<ScrollList>();

    TextMeshPro title;
    Mesh plate;

    public class Button
    {
        public Rect place;
        public string icon;
        public Action press;
        public bool plain, chosen, off;  // plain has no plate of its own, for the rows of a list
        public Mesh lit;
        public TextMeshPro text;
    }

    public string Title { set => title.text = value; }
    public float Scale { get => transform.localScale.x; set => transform.localScale = Vector3.one * value; }

    public static Window Add(string name, Transform player, Vector2 size, Material near)
    {
        var window = new GameObject(name).AddComponent<Window>();
        window.transform.SetParent(player, false);
        window.size = size;
        window.plate = RangeBuilder.AddMesh("Plate", new Mesh(), near, window.transform).GetComponent<MeshFilter>().sharedMesh;
        window.title = window.AddText(window.Inside(Margin, 0, size.x - 2 * Margin, TitleHeight), 0.036f, TextAlignmentOptions.Left);
        window.title.fontStyle = FontStyles.Bold;
        window.title.color = RangeBuilder.Mint;
        window.Title = name;

        var edge = new FlatMesh();
        edge.RoundedPlate(RangeBuilder.Mint, size.x + 0.024f, size.y + 0.024f, 0.046f, 0.003f);
        window.glow = edge.FillIn(new Mesh());
        window.Redraw();
        return window;
    }

    // A place in the window, from its top left corner.
    public Rect Inside(float left, float top, float width, float height) =>
        new Rect(left - size.x / 2, size.y / 2 - top - height, width, height);

    public TextMeshPro AddText(Rect place, float letters, TextAlignmentOptions alignment)
    {
        var text = new GameObject("Text").AddComponent<TextMeshPro>();
        text.transform.SetParent(transform, false);
        text.transform.localPosition = new Vector3(place.center.x, place.center.y, -0.005f);
        text.rectTransform.sizeDelta = place.size;
        text.fontSize = letters * 10;
        text.alignment = alignment;
        return text;
    }

    // With a text or with one of the icons <, > and x.
    public Button AddButton(Rect place, string text, string icon, Action press)
    {
        var button = new Button { place = place, icon = icon, press = press, plain = text == null && icon == null };
        if (text != null)
        {
            button.text = AddText(place, 0.027f, TextAlignmentOptions.Center);
            button.text.text = text;
        }
        var shape = new FlatMesh();
        Draw(button, shape, Pointed, -0.002f);
        button.lit = shape.FillIn(new Mesh());
        buttons.Add(button);
        return button;
    }

    // After its buttons or lists changed.
    public void Redraw()
    {
        var shape = new FlatMesh();
        shape.RoundedPlate(Edge, size.x + 0.008f, size.y + 0.008f, 0.038f, 0.0015f);
        shape.RoundedPlate(RangeBuilder.Dark, size.x, size.y, 0.034f, 0);
        foreach (Button button in buttons)
            if (!button.off && (!button.plain || button.chosen)) Draw(button, shape, button.chosen ? Chosen : ButtonGreen, -0.001f);
        foreach (ScrollList list in lists) list.DrawBar(shape, Edge);
        shape.FillIn(plate);
    }

    public Button ButtonAt(Vector2 at)
    {
        foreach (Button button in buttons)
            if (!button.off && button.place.Contains(at)) return button;
        return null;
    }

    public ScrollList ListAt(Vector2 at)
    {
        foreach (ScrollList list in lists)
            if (list.place.Contains(at)) return list;
        return null;
    }

    void OnDestroy()
    {
        Destroy(plate);
        Destroy(glow);
        foreach (Button button in buttons) Destroy(button.lit);
    }

    static void Draw(Button button, FlatMesh shape, Color32 color, float z)
    {
        shape.RoundedPlate(color, button.place, 0.012f, z);
        if (button.icon == null) return;
        Vector3 middle = (Vector3)button.place.center + Vector3.forward * (z - 0.001f);
        float arm = button.place.height * 0.2f;
        foreach (int up in new[] { -1, 1 })
        {
            // The corner of an arrow is at one side, that of a cross in the middle.
            float side = button.icon == "<" ? -1 : 1;
            Vector3 from = button.icon == "x" ? new Vector3(-arm, -arm * up) : new Vector3(side * arm * 0.6f, 0);
            Vector3 to = button.icon == "x" ? -from : new Vector3(-side * arm * 0.6f, arm * up);
            Vector3 thick = Vector3.Cross(to - from, Vector3.forward).normalized * 0.0035f;
            shape.Polygon(Color.white, middle + from - thick, middle + from + thick, middle + to + thick, middle + to - thick);
        }
    }
}

// Rows of text in a window, of which one is chosen. It scrolls when there are more than fit.
public class ScrollList
{
    public const float Row = 0.052f;
    const float Letters = 0.027f;

    public readonly Rect place;
    readonly Window window;
    readonly int rows;
    readonly TextMeshPro text;
    readonly Window.Button[] buttons;
    IReadOnlyList<string> items = new string[0];
    int first, chosen;
    float drift;

    // Pick gets the number of the row that was pressed.
    public ScrollList(Window window, string title, float left, float top, float width, int rows, Action<int> pick)
    {
        this.window = window;
        this.rows = rows;
        window.AddText(window.Inside(left + 0.01f, top, width, 0.045f), Letters, TextAlignmentOptions.Left).text = $"<color=#C5F379>{title}</color>";
        top += 0.045f;
        place = window.Inside(left, top, width, rows * Row);
        // The first line ends up in the middle of the first row.
        text = window.AddText(window.Inside(left + 0.01f, top + Row / 2 - 0.545f * Letters, width, rows * Row), Letters, TextAlignmentOptions.TopLeft);
        text.textWrappingMode = TextWrappingModes.NoWrap;
        buttons = new Window.Button[rows];
        for (int i = 0; i < rows; i++)
        {
            int row = i;
            buttons[i] = window.AddButton(window.Inside(left, top + i * Row, width - 0.02f, Row), null, null, () => pick(first + row));
        }
        window.lists.Add(this);
    }

    // The window has to be redrawn after this.
    public void Fill(IReadOnlyList<string> items, int chosen)
    {
        this.items = items;
        this.chosen = chosen;
        first = FirstRow(first, chosen, rows, items.Count);
        Show();
    }

    // By this many rows, also a part of one. Up is positive.
    public void Scroll(float by)
    {
        drift += by;
        int whole = (int)drift;
        drift -= whole;
        int next = Mathf.Clamp(first - whole, 0, Mathf.Max(0, items.Count - rows));
        if (next == first) return;
        first = next;
        Show();
        window.Redraw();
    }

    // Moves no further than needed to show the chosen row.
    public static int FirstRow(int first, int chosen, int rows, int count) =>
        Mathf.Clamp(Mathf.Clamp(first, chosen - rows + 1, chosen), 0, Mathf.Max(0, count - rows));

    void Show()
    {
        var lines = new List<string>();
        for (int i = 0; i < rows; i++)
        {
            buttons[i].off = first + i >= items.Count;
            buttons[i].chosen = first + i == chosen;
            if (!buttons[i].off) lines.Add(items[first + i]);
        }
        text.text = FormattableString.Invariant($"<line-height={Row / Letters:0.####}em>") + string.Join("\n", lines);
    }

    public void DrawBar(FlatMesh shape, Color32 color)
    {
        if (items.Count <= rows) return;
        float share = place.height / items.Count;
        shape.RoundedPlate(color, new Rect(place.xMax - 0.012f, place.yMax - (first + rows) * share, 0.007f, rows * share), 0.0035f, -0.001f);
    }
}
