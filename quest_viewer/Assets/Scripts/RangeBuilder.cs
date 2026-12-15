using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.Rendering;

// The driving range of range_studio/course.py at real scale: one unit is one metre, the ball starts at the origin
// and z points down range. The yards in here are the ones in that file.
public static class RangeBuilder
{
    public const float Yard = 0.9144f, FiftyYards = 50 * Yard;
    public const float BoardWidth = 2.4f, SignHeight = 1.4f;  // signs are built for letters of size 1 and then scaled
    public const float RingRadius = 0.98f;  // around a ball of size 1
    const int TreesPerSide = 190;

    public static readonly Color32 Dark = new Color32(16, 47, 45, 255), Mint = new Color32(197, 243, 121, 255);
    static readonly Color32 BoardGreen = new Color32(32, 76, 63, 255), Post = new Color32(248, 251, 230, 255),
        Pole = new Color32(255, 253, 231, 255), FlagRed = new Color32(243, 93, 60, 255),
        Wood = new Color32(150, 118, 80, 255), DarkWood = new Color32(136, 105, 70, 255);

    public static void AddLand(Material ground, Material trees)
    {
        AddMesh("Ground", Disc(), ground);
        AddMesh("Trees", Trees(), trees);
    }

    // Every 50 yards to 300, or further when a shot went further.
    public static List<Transform> AddBoards(float longest, Material flat)
    {
        var boards = new List<Transform>();
        for (int mark = 1; mark <= Mathf.Max(6, Mathf.CeilToInt(longest / FiftyYards)); mark++)
        {
            Transform board = AddSign((mark * 50).ToString(), Color.white, BoardGreen, BoardWidth, 10, flat);
            board.position = new Vector3(-23 * Yard, 0, mark * FiftyYards);
            boards.Add(board);
        }
        return boards;
    }

    public static List<Transform> AddFlags(Material flat)
    {
        var shape = new FlatMesh();
        shape.Polygon(Pole, new Vector3(-0.02f, 0), new Vector3(-0.02f, 1), new Vector3(0.02f, 1), new Vector3(0.02f, 0));
        shape.Polygon(FlagRed, new Vector3(0, 1), new Vector3(0.55f, 0.82f), new Vector3(0, 0.62f));
        Mesh mesh = shape.FillIn(new Mesh());

        // The Ground shader draws the rings around these.
        var flags = new List<Transform>();
        foreach (Vector2 at in new[] { new Vector2(13, 100), new Vector2(-12, 155), new Vector2(14, 205), new Vector2(-2, 258) })
        {
            Transform flag = AddMesh("Flag", mesh, flat);
            flag.position = new Vector3(at.x, 0, at.y) * Yard;
            flags.Add(flag);
        }
        return flags;
    }

    // A rounded sign around its own middle, with a post of this length below that or none. The ground hides what is too long.
    public static Transform AddSign(string text, Color letters, Color32 back, float width, float post, Material flat)
    {
        var shape = new FlatMesh();
        if (post > 0) shape.Box(Post, new Vector3(-0.08f, -post, 0.02f), new Vector3(0.08f, 0, 0.18f));
        shape.RoundedPlate(back, width, SignHeight, 0.35f, 0);
        Transform sign = AddMesh(text, shape.FillIn(new Mesh()), flat);

        var label = new GameObject("Text").AddComponent<TextMeshPro>();
        label.transform.SetParent(sign, false);
        label.transform.localPosition = Vector3.back * 0.05f;
        label.text = text;
        label.color = letters;
        label.fontSize = 10;  // letters of size 1
        label.alignment = TextAlignmentOptions.Center;
        label.rectTransform.sizeDelta = new Vector2(width, SignHeight);
        return sign;
    }

    // A white dot of size 1 with a dark outline, which faces the player. The ball also gets a ring that shows where it is.
    public static Transform AddDot(string name, bool ring, Material material)
    {
        var white = new Color32(255, 255, 255, 255);
        var shape = new FlatMesh();
        shape.Ring(white, 0, 0.5f);
        shape.Ring(Dark, 0.49f, 0.6f);
        if (ring) shape.Ring(white, 0.85f, RingRadius);
        return AddMesh(name, shape.FillIn(new Mesh()), material);
    }

    // Solid ground under the player's feet for the raised viewpoints.
    public static GameObject AddDeck(Transform rig, Material near)
    {
        const float half = 1.3f, plank = 0.2f, rail = 0.4f, thick = 0.03f;
        var shape = new FlatMesh();
        for (int i = 0; i < 13; i++)
            shape.Box(i % 2 == 0 ? Wood : DarkWood, new Vector3(i * plank - half, -0.15f, -half), new Vector3((i + 1) * plank - half, 0, half));
        for (int x = -1; x <= 1; x++)
            for (int z = -1; z <= 1; z++)
                if (x != 0 || z != 0)
                    shape.Box(Dark, new Vector3(x * half - thick, -0.15f, z * half - thick), new Vector3(x * half + thick, rail, z * half + thick));
        for (int side = -1; side <= 1; side += 2)
        {
            shape.Box(Dark, new Vector3(-half - thick, rail, side * half - thick), new Vector3(half + thick, rail + 2 * thick, side * half + thick));
            shape.Box(Dark, new Vector3(side * half - thick, rail, -half - thick), new Vector3(side * half + thick, rail + 2 * thick, half + thick));
        }
        Transform deck = AddMesh("Deck", shape.FillIn(new Mesh()), near);
        deck.SetParent(rig, false);
        return deck.gameObject;
    }

    // Four corners a tree, all at its foot. The Trees shader spreads them out, so that every tree faces the player.
    public static Mesh Trees()
    {
        var random = new System.Random(42);  // the same trees every time
        var feet = new List<Vector3>();
        var corners = new List<Vector2>();
        var sizesAndKinds = new List<Vector2>();
        var triangles = new List<int>();
        for (int i = 0; i < TreesPerSide * 2; i++)
        {
            float lateral = Between(54, 109) * (i < TreesPerSide ? -1 : 1);
            var foot = new Vector3(lateral, 0, Between(-150, 500)) * Yard;
            var sizeAndKind = new Vector2(Between(4, 15) * Yard, random.Next(3));
            int first = feet.Count;
            for (int corner = 0; corner < 4; corner++)
            {
                feet.Add(foot);
                corners.Add(new Vector2(corner >> 1, corner & 1));
                sizesAndKinds.Add(sizeAndKind);
            }
            triangles.AddRange(new[] { first, first + 1, first + 3, first, first + 3, first + 2 });
        }
        var mesh = new Mesh();
        mesh.SetVertices(feet);
        mesh.SetUVs(0, corners);
        mesh.SetUVs(1, sizesAndKinds);
        mesh.SetTriangles(triangles, 0);
        mesh.bounds = new Bounds(Vector3.zero, Vector3.one * 1200);
        return mesh;

        float Between(float low, float high) => Mathf.Lerp(low, high, (float)random.NextDouble());
    }

    // To just inside the camera's far plane. The inner circles keep the positions in between exact near the feet.
    static Mesh Disc()
    {
        const int around = 64;
        float[] circles = { 0, 30, 300, 1900 };
        var corners = new List<Vector3>();
        var triangles = new List<int>();
        for (int circle = 0; circle < circles.Length; circle++)
            for (int i = 0; i < around; i++)
            {
                corners.Add(Quaternion.Euler(0, 360f * i / around, 0) * Vector3.forward * circles[circle]);
                if (circle == 0) continue;
                int at = circle * around + i, next = circle * around + (i + 1) % around;
                triangles.AddRange(new[] { at - around, at, next, at - around, next, next - around });
            }
        var mesh = new Mesh();
        mesh.SetVertices(corners);
        mesh.SetTriangles(triangles, 0);
        mesh.bounds = new Bounds(Vector3.zero, Vector3.one * 5000);  // the shader moves it along with the player
        return mesh;
    }

    public static Transform AddMesh(string name, Mesh mesh, Material material, Transform parent = null)
    {
        mesh.name = name;
        var added = new GameObject(name, typeof(MeshFilter), typeof(MeshRenderer));
        added.transform.SetParent(parent, false);
        added.GetComponent<MeshFilter>().sharedMesh = mesh;
        var renderer = added.GetComponent<MeshRenderer>();
        renderer.sharedMaterial = material;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        return added.transform;
    }
}
