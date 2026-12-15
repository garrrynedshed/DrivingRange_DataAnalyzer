using System.Collections.Generic;
using UnityEngine;

// Puts plain coloured shapes together into one mesh, for the Flat shader.
public class FlatMesh
{
    readonly List<Vector3> corners = new List<Vector3>();
    readonly List<Color32> colors = new List<Color32>();
    readonly List<int> triangles = new List<int>();

    // Any shape without dents, its corners in order.
    public void Polygon(Color32 color, params Vector3[] points)
    {
        int first = corners.Count;
        for (int i = 0; i < points.Length; i++)
        {
            corners.Add(points[i]);
            colors.Add(color);
            if (i > 1) triangles.AddRange(new[] { first, first + i - 1, first + i });
        }
    }

    // Upright around the origin. A negative z is closer to the player.
    public void RoundedPlate(Color32 color, float width, float height, float radius, float z) =>
        RoundedPlate(color, new Rect(-width / 2, -height / 2, width, height), radius, z);

    public void RoundedPlate(Color32 color, Rect place, float radius, float z) => Polygon(color, RoundedOutline(place, radius, z));

    public static Vector3[] RoundedOutline(Rect place, float radius, float z)
    {
        const int steps = 6;
        var points = new List<Vector3>();
        for (int corner = 0; corner < 4; corner++)
            for (int i = 0; i <= steps; i++)
            {
                float angle = (corner + (float)i / steps) * Mathf.PI / 2;
                float x = corner == 0 || corner == 3 ? place.xMax - radius : place.xMin + radius;
                float y = corner < 2 ? place.yMax - radius : place.yMin + radius;
                points.Add(new Vector3(x + radius * Mathf.Cos(angle), y + radius * Mathf.Sin(angle), z));
            }
        return points.ToArray();
    }

    // The band between two lines of as many points, with a colour for each pair of points.
    public void Band(Vector3[] from, Vector3[] to, Color32[] shades)
    {
        for (int i = 0; i < from.Length; i++) AddPair(i, from[i], to[i], shades[i], shades[i]);
    }

    // Or with a colour for each line.
    public void Band(Vector3[] from, Vector3[] to, Color32 fromColor, Color32 toColor)
    {
        for (int i = 0; i < from.Length; i++) AddPair(i, from[i], to[i], fromColor, toColor);
    }

    void AddPair(int i, Vector3 from, Vector3 to, Color32 fromColor, Color32 toColor)
    {
        int at = corners.Count;
        corners.Add(from);
        corners.Add(to);
        colors.Add(fromColor);
        colors.Add(toColor);
        if (i == 0) return;
        triangles.Add(at - 2); triangles.Add(at - 1); triangles.Add(at + 1);
        triangles.Add(at - 2); triangles.Add(at + 1); triangles.Add(at);
    }

    public void Ring(Color32 color, float inner, float outer, Vector3 middle = default)
    {
        const int steps = 40;
        for (int i = 0; i < steps; i++)
        {
            Vector3 from = Direction(i), to = Direction(i + 1);
            Polygon(color, middle + from * inner, middle + from * outer, middle + to * outer, middle + to * inner);
        }

        static Vector3 Direction(int i) => Quaternion.Euler(0, 0, 360f * i / steps) * Vector3.right;
    }

    // Each side has its own shade, as nothing here is lit.
    public void Box(Color color, Vector3 low, Vector3 high)
    {
        Side(1, new Vector3(low.x, high.y, low.z), Vector3.right, Vector3.forward);
        Side(0.5f, low, Vector3.right, Vector3.forward);
        Side(0.8f, low, Vector3.right, Vector3.up);
        Side(0.8f, new Vector3(low.x, low.y, high.z), Vector3.right, Vector3.up);
        Side(0.65f, low, Vector3.forward, Vector3.up);
        Side(0.65f, new Vector3(high.x, low.y, low.z), Vector3.forward, Vector3.up);

        void Side(float shade, Vector3 corner, Vector3 across, Vector3 along)
        {
            across = Vector3.Scale(across, high - low);
            along = Vector3.Scale(along, high - low);
            Polygon(color * shade, corner, corner + across, corner + across + along, corner + along);
        }
    }

    public Mesh FillIn(Mesh mesh)
    {
        mesh.Clear();
        mesh.SetVertices(corners);
        mesh.SetColors(colors);
        mesh.SetTriangles(triangles, 0);
        return mesh;
    }
}
