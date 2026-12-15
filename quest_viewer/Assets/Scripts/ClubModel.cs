using System.Linq;
using UnityEngine;

// Builds the club of range_studio/club.py and its ball as meshes in ball radii around the middle of the ball.
// Their light is in their colours, as in the Windows app.
public static class ClubModel
{
    const int Around = 36;

    static readonly Color32 SteelFace = new Color32(183, 198, 204, 255), WoodFace = new Color32(101, 116, 127, 255),
        Rim = new Color32(228, 239, 242, 255), DarkGroove = new Color32(56, 72, 83, 255), LightGroove = new Color32(198, 212, 215, 255),
        Hosel = new Color32(196, 211, 221, 255), Ferrule = new Color32(16, 27, 35, 255), Steel = new Color32(225, 236, 240, 255),
        Graphite = new Color32(120, 146, 162, 255), Grip = new Color32(30, 50, 61, 255), Green = new Color32(181, 238, 121, 255),
        Dimple = new Color32(170, 186, 190, 255), TeePeg = new Color32(236, 184, 77, 255);

    // As it touches the ball. A shaft cut off at some length has no grip.
    public static void Build(Mesh mesh, Club3d club, float thickness, float cut = float.MaxValue)
    {
        var shape = new FlatMesh();
        AddHead(shape, club);

        Vector3 heel = Club3d.Vector(club.heel), along = Club3d.Vector(club.shaft);
        Vector3 across = Vector3.Cross(along, Vector3.forward).normalized, other = Vector3.Cross(along, across);
        float length = Vector3.Distance(heel, Club3d.Vector(club.grip));
        bool whole = length < cut;
        float start = club.wood ? 0.75f : 0.6f;  // below that it would show on the outside of the head
        shape.Polygon(Ferrule, Circle(start, 0.56f));
        Tube(start, 2.15f, 0.56f, 0.56f, Hosel);
        Tube(2.15f, 2.6f, 0.63f, 0.6f, Ferrule);
        Tube(2.6f, 2.8f, 0.6f, 0.6f, Green);
        Tube(2.8f, whole ? length - 12 : cut, 0.38f, whole ? 0.6f : 0.4f, club.wood ? Graphite : Steel);
        if (whole)
        {
            Tube(length - 12, length - 11, 0.8f, 0.9f, Green);
            Tube(length - 11, length, 0.9f, 1.25f, Grip);
            shape.Polygon(Grip, Circle(length, 1.25f));
        }
        shape.FillIn(mesh);

        void Tube(float from, float to, float wide, float wideEnd, Color color)
        {
            // Three bright stripes, so that it shines from every side.
            Color32[] shades = Enumerable.Range(0, 13).Select(i => (Color32)(color * (0.72f + 0.36f * Mathf.Cos(i * Mathf.PI / 2)))).ToArray();
            shape.Band(Circle(from, wide), Circle(to, wideEnd), shades);
        }

        Vector3[] Circle(float at, float wide) => Enumerable.Range(0, 13).Select(i => heel + along * at
            + (across * Mathf.Cos(i * Mathf.PI / 6) + other * Mathf.Sin(i * Mathf.PI / 6)) * (wide / 2 * thickness)).ToArray();
    }

    // Sections from the grooved face to the back of the head.
    static void AddHead(FlatMesh shape, Club3d club)
    {
        Vector3 forward = Club3d.Vector(club.forward), toe = Club3d.Vector(club.toe), up = Club3d.Vector(club.up);
        Vector3 normal = Club3d.Vector(club.normal), front = -normal;
        var u = new float[Around + 1];
        var v = new float[Around + 1];
        var steel = new Color32[Around + 1];
        var dark = new Color32[Around + 1];
        // Irons stand on the ground, are taller at the toe and have a heavier sole.
        float offset = club.wood ? 0 : 1 - (1 - Mathf.Sin(club.loft)) / (Mathf.Cos(club.loft) * club.height);
        for (int i = 0; i <= Around; i++)
        {
            float angle = 2 * Mathf.PI * i / Around, light = 0.5f + 0.5f * Mathf.Sin(angle + 0.32f);
            u[i] = Rounded(Mathf.Cos(angle));
            v[i] = Rounded(Mathf.Sin(angle));
            if (!club.wood) v[i] = (v[i] + 1) * (0.92f + 0.21f * u[i]) - 1;
            steel[i] = Tone(70 + 130 * light + 38 * Mathf.Pow(light, 8), -10, 1, 6);
            dark[i] = Tone(18 + 36 * light + 62 * Mathf.Pow(light, 18), -7, 4, 12);
        }

        // How far back, how wide, how tall and how high each of them is.
        Vector4[] sections = club.wood
            ? new[] { new Vector4(0, 0.96f, 0.91f, 0), new Vector4(0.05f, 1, 1, 0), new Vector4(0.32f, 1.07f, 1.12f, 0.02f),
                new Vector4(0.66f, 0.94f, 0.95f, 0.05f), new Vector4(0.9f, 0.59f, 0.59f, 0.06f), new Vector4(1, 0.01f, 0.01f, 0.06f) }
            : new[] { new Vector4(0, 0.96f, 0.94f, 0), new Vector4(0.1f, 1, 1, 0), new Vector4(0.35f, 1, 0.98f, 0),
                new Vector4(0.58f, 0.98f, 0.57f, -0.39f), new Vector4(1, 0.89f, 0.19f, -0.68f), new Vector4(1, 0.01f, 0.01f, -0.68f) };
        Vector3[][] rings = sections.Select(section => Ring(section, 1)).ToArray();
        for (int i = 1; i < rings.Length; i++) shape.Band(rings[i - 1], rings[i], club.wood && i > 1 ? dark : steel);

        Vector3[] inside = Ring(sections[0], 0.97f);
        shape.Band(rings[0], inside, Rim, Rim);
        shape.Polygon(club.wood ? WoodFace : SteelFace, inside);
        for (int i = 0; i < 8; i++)
        {
            float y = -0.72f + i * 1.32f / 7;
            Vector3 middle = front + up * (club.height * (y + offset)) + normal * 0.05f;  // clear of the face at any distance
            Vector3 half = toe * (club.width * (0.76f - 0.36f * y * y)), thick = up * 0.026f;
            shape.Polygon(club.wood ? LightGroove : DarkGroove, middle - half - thick, middle - half + thick, middle + half + thick, middle + half - thick);
        }

        float Rounded(float value) => Mathf.Sign(value) * Mathf.Pow(Mathf.Abs(value), club.wood ? 0.78f : 0.45f);

        Vector3[] Ring(Vector4 section, float share) => u.Select((across, i) => front - forward * (section.x * club.depth)
            + toe * (across * club.width * section.y * share)
            + up * (club.height * (section.z * v[i] * share + section.w + offset))).ToArray();
    }

    static Color32 Tone(float tone, int red, int green, int blue) => new Color32((byte)(tone + red), (byte)(tone + green), (byte)(tone + blue), 255);

    // Lit from above and behind, which is right for every side it is seen from.
    public static Mesh Ball()
    {
        var shape = new FlatMesh();
        Quaternion toLight = Quaternion.LookRotation(new Vector3(0, 0.87f, -0.5f));
        const int rings = 12;
        for (int i = 0; i < rings; i++)
            shape.Band(Circle(i), Circle(i + 1), Light(Mathf.Cos(Mathf.PI * i / rings)), Light(Mathf.Cos(Mathf.PI * (i + 1) / rings)));

        const int dimples = 220;
        for (int i = 0; i < dimples; i++)
        {
            float z = 1 - (2 * i + 1f) / dimples, turn = i * 2.39996f;  // the golden angle spreads them evenly
            float wide = Mathf.Sqrt(1 - z * z);
            Quaternion place = toLight * Quaternion.LookRotation(new Vector3(wide * Mathf.Cos(turn), wide * Mathf.Sin(turn), z));
            Vector3[] corners = { new Vector3(-0.035f, 0, 1.01f), new Vector3(0, 0.035f, 1.01f), new Vector3(0.035f, 0, 1.01f), new Vector3(0, -0.035f, 1.01f) };
            shape.Polygon((Color)Dimple * ((Color)Light(z)).g, corners.Select(corner => place * corner).ToArray());
        }
        return shape.FillIn(new Mesh());

        Vector3[] Circle(int ring) => Enumerable.Range(0, 25).Select(i => toLight
            * (Quaternion.Euler(0, 0, 15 * i) * new Vector3(Mathf.Sin(Mathf.PI * ring / rings), 0, Mathf.Cos(Mathf.PI * ring / rings)))).ToArray();

        static Color32 Light(float towards) => Tone(250 - 110 * Mathf.Pow((1 - towards) / 2, 1.5f), -5, 0, 5);
    }

    // What is under a ball at this height: its shadow on the turf and maybe a tee peg.
    public static void BuildStand(Mesh mesh, float height, bool peg)
    {
        var shape = new FlatMesh();
        if (peg)
            shape.Band(Circle(0.35f, -0.85f), Circle(0.1f, -height), TeePeg, (Color)TeePeg * 0.7f);
        shape.Polygon(new Color32(62, 112, 48, 255), Circle(1.1f, 0.1f - height));
        shape.FillIn(mesh);

        static Vector3[] Circle(float radius, float y) =>
            Enumerable.Range(0, 25).Select(i => Quaternion.Euler(0, 15 * i, 0) * new Vector3(radius, y, 0)).ToArray();
    }

    // How high the middle of the ball is in the Windows app, where only the driver has a tee peg.
    public static float BallHeight(Shot shot) => HasPeg(shot) ? 1.77f : 0.96f;

    public static bool HasPeg(Shot shot) => shot.club == "Driver";
}
