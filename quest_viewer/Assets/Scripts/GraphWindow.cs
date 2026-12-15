using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using TMPro;
using UnityEngine;

// A window with one of the graphs, for the session of the selected shot, and a ring around that shot.
public class GraphWindow : MonoBehaviour
{
    // At 1.6 metres 8 point letters are then half a degree high, about 12 pixels in the headset, and the numbers on the
    // axes 15.
    const float Width = 1.36f, Height = 1.051f, ButtonSize = 0.066f;
    public static readonly Vector2 Size = new Vector2(Width + 2 * Window.Margin, Window.TitleHeight + Height + Window.Margin);

    public Window window;
    public string title;  // remembered, as the pictures get other names with each export

    List<Graph> graphs = new List<Graph>();  // to choose from with this shot
    Graph graph;  // the one wanted, null when this session has none with the title
    Shot shot;
    string shown;  // the name of the picture on the window
    MeshRenderer picture;
    Material material;
    Mesh rings;
    GameObject ringsShown;
    TextMeshPro note;
    Windows owner;

    public static GraphWindow Add(Window window, string title, Windows owner)
    {
        var added = window.gameObject.AddComponent<GraphWindow>();
        added.window = window;
        added.title = title;
        added.owner = owner;
        float left = window.size.x - Window.Margin - 3 * ButtonSize - 2 * 0.02f, top = (Window.TitleHeight - ButtonSize) / 2;
        Action[] actions = { () => added.Turn(-1), () => added.Turn(1), () => owner.Close(window) };
        for (int i = 0; i < 3; i++)
            window.AddButton(window.Inside(left + i * (ButtonSize + 0.02f), top, ButtonSize, ButtonSize), null, new[] { "<", ">", "x" }[i], actions[i]);
        window.Redraw();

        Rect place = window.Inside(Window.Margin, Window.TitleHeight, Width, Height);
        added.note = window.AddText(place, 0.04f, TextAlignmentOptions.Center);
        added.material = new Material(owner.pictures);
        var square = new Mesh
        {
            vertices = new[] { new Vector3(-0.5f, -0.5f), new Vector3(-0.5f, 0.5f), new Vector3(0.5f, 0.5f), new Vector3(0.5f, -0.5f) },
            uv = new[] { Vector2.zero, Vector2.up, Vector2.one, Vector2.right },
            triangles = new[] { 0, 1, 2, 0, 2, 3 }
        };
        Transform shape = RangeBuilder.AddMesh("Picture", square, added.material, window.transform);
        shape.localPosition = new Vector3(place.center.x, place.center.y, -0.001f);
        added.picture = shape.GetComponent<MeshRenderer>();
        added.picture.enabled = false;
        added.rings = new Mesh();
        added.ringsShown = RangeBuilder.AddMesh("Rings", added.rings, owner.near, window.transform).gameObject;
        return added;
    }

    public bool Wants(string image) => graph != null && graph.image == image;

    public void Show(ShotFile file, Shot shot)
    {
        this.shot = shot;
        graphs = file.GraphsFor(shot);
        Open(graphs.Find(graph => graph.title == title));
    }

    // To the next graph, or the one before, and around.
    void Turn(int by)
    {
        if (graphs.Count == 0) return;
        int at = graphs.IndexOf(graph);
        Open(graphs[at < 0 ? 0 : (at + by + graphs.Count) % graphs.Count]);
        owner.Save();
    }

    void Open(Graph wanted)
    {
        graph = wanted;
        title = graph?.title ?? title;
        window.Title = title + (graph == null ? "" : $"<size=75%><color=#FFFFFF>   {(graph.session != "" ? graph.session : graph.golfer != "" ? "All sessions" : "All golfers")}");
        if (graph != null && graph.image != shown)
        {
            if (Application.isPlaying && isActiveAndEnabled) StartCoroutine(Load(graph.image));
            else Place(graph.image, Resources.Load<Texture2D>(graph.image));
        }
        DrawOver();
    }

    IEnumerator Load(string image)
    {
        ResourceRequest request = Resources.LoadAsync<Texture2D>(image);
        yield return request;
        Place(image, (Texture2D)request.asset);
    }

    // The player can have moved on to another graph while this one was loading.
    void Place(string image, Texture2D texture)
    {
        if (!Wants(image))
        {
            Unload(image, texture);
            return;
        }
        var before = (Texture2D)material.mainTexture;
        string was = shown;
        material.mainTexture = texture;
        shown = image;
        if (was != null) Unload(was, before);
        if (texture != null)
        {
            float scale = Mathf.Min(Width / graph.width, Height / graph.height);
            picture.transform.localScale = new Vector3(graph.width * scale, graph.height * scale, 1);
        }
        DrawOver();
    }

    void Unload(string image, Texture2D texture)
    {
        if (Application.isPlaying && texture != null && !owner.Wants(image)) Resources.UnloadAsset(texture);
    }

    // The rings around the shot, on the picture that belongs to it, or why there is no picture.
    void DrawOver()
    {
        note.text = graph == null ? "There is no such graph for this session."
            : graph.image == shown && material.mainTexture == null ? "This graph is not in the app yet.\nBuild and install it again." : "";
        bool ready = graph != null && graph.image == shown && material.mainTexture != null;
        picture.enabled = graph != null && material.mainTexture != null;
        ringsShown.SetActive(ready);
        if (!ready) return;
        var shape = new FlatMesh();
        foreach (Vector2 mark in graph.Marks(shot))
        {
            Vector3 middle = picture.transform.localPosition + Vector3.Scale(mark - Vector2.one / 2, picture.transform.localScale) + Vector3.back * 0.001f;
            shape.Ring(RangeBuilder.Dark, 0.012f, 0.0225f, middle);
            shape.Ring(new Color32(255, 189, 50, 255), 0.0145f, 0.02f, middle + Vector3.back * 0.001f);  // as the trail
        }
        shape.FillIn(rings);
    }

    // Closing the window gives back what it held.
    void OnDestroy()
    {
        graph = null;
        if (shown != null) Unload(shown, (Texture2D)material.mainTexture);
        Destroy(material);
        Destroy(rings);
        Destroy(picture.GetComponent<MeshFilter>().sharedMesh);
    }
}
