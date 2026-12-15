using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// shots.json as quest_export.py writes it.
[Serializable]
public class ShotFile
{
    public string exported;
    public Shot[] shots;
    public Graph[] graphs = { };

    // Null when the file holds no shots or is damaged.
    public static ShotFile Parse(string json)
    {
        try
        {
            var file = JsonUtility.FromJson<ShotFile>(json);
            if (file?.shots != null && file.shots.Length > 0 && Array.TrueForAll(file.shots, shot => shot.IsUsable))
                return file;
        }
        catch (ArgumentException e)
        {
            Debug.LogWarning("shots.json could not be read: " + e.Message);
        }
        return null;
    }

    // The dates are ISO text, so the later one also sorts later.
    public static ShotFile Later(ShotFile a, ShotFile b)
    {
        if (a == null || b == null) return a ?? b;
        return string.CompareOrdinal(b.exported, a.exported) > 0 ? b : a;
    }

    // The graphs that can be opened with this shot: those of its session, of its golfer and of everyone.
    public List<Graph> GraphsFor(Shot shot) => graphs.Where(graph =>
        (graph.golfer == "" || graph.golfer == shot.golfer) && (graph.session == "" || graph.session == shot.session)).ToList();
}

[Serializable]
public class Graph
{
    public string golfer, session, title;  // "" for all of them
    public string image;  // its place in Resources
    public int width, height;
    public float[] marks = { };  // shot number, u and v of each, from the bottom left
    public string[] markSessions = { };  // the session of each mark, when the graph shows more than one

    // Where the shot is drawn. Some graphs show it several times, and those with averages not at all.
    public List<Vector2> Marks(Shot shot)
    {
        var places = new List<Vector2>();
        for (int i = 0; 3 * i + 2 < marks.Length; i++)
            if ((int)marks[3 * i] == shot.number && (i >= markSessions.Length || markSessions[i] == shot.session))
                places.Add(new Vector2(marks[3 * i + 1], marks[3 * i + 2]));
        return places;
    }
}

[Serializable]
public class Stat
{
    public string name, shot, average;  // the average is over the solid strikes with that club in that session
}

[Serializable]
public class Shot
{
    public string golfer, session, club;
    public int number, count;  // "Shot 3 of 34" in its session
    public bool mishit;  // a poor strike, which the averages leave out
    public float flightSeconds, step;
    public string label;  // its line in the lists of the Windows app
    public Stat[] stats;
    public Club3d club3d;
    public Impact impact;
    public float[] path;  // x right, y up, z down range in metres, one point every step seconds

    // Exports from before the averages have stats without a name.
    public bool IsUsable => step > 0 && stats != null && Array.TrueForAll(stats, stat => !string.IsNullOrEmpty(stat?.name)) && path != null && path.Length >= 3 && path.Length % 3 == 0;
    public int Points => path.Length / 3;
    public Vector3 Landing => PositionAt(flightSeconds);

    public Vector3 Point(int i) => new Vector3(path[3 * i], path[3 * i + 1], path[3 * i + 2]);

    // On the tee before the start, at rest after the end.
    public Vector3 PositionAt(float seconds)
    {
        float at = Mathf.Clamp(seconds / step, 0, Points - 1);
        int i = Mathf.FloorToInt(at);
        return Vector3.Lerp(Point(i), Point(Mathf.Min(i + 1, Points - 1)), at - i);
    }
}

// The club of range_studio/club.py as it touches the ball. Its unit is the radius of the ball, whose middle is the origin.
[Serializable]
public class Club3d
{
    public bool wood;
    public float width, height, depth, loft;
    public float[] forward, toe, normal, up, axis, pivot, heel, shaft, grip;  // x right, y up, z down range

    // Exports from before the club have none, which Unity reads as one that is empty.
    public bool IsUsable => Array.TrueForAll(new[] { forward, toe, normal, up, axis, pivot, heel, shaft, grip }, vector => vector?.Length == 3);

    public static Vector3 Vector(float[] parts) => new Vector3(parts[0], parts[1], parts[2]);

    // Where the swing has the club, this many radians past the ball.
    public Pose Swing(float radians)
    {
        Quaternion turn = Quaternion.AngleAxis(radians * Mathf.Rad2Deg, Vector(axis));
        Vector3 hands = Vector(pivot);
        return new Pose(hands - turn * hands, turn);
    }
}

// What range_studio/impact.py shows of the moment the club hits the ball.
[Serializable]
public class Impact
{
    public string path, face, launch, launchDir, clubSpeed, ballSpeed;
    public float pathDegrees, launchDirDegrees, ratio;  // positive is to the right, ratio is club speed over ball speed
    public bool hasPath, hasFace, hasLaunchDir;
    public float[] velocity;

    // How far the club has turned and where the ball is, from -1 before the hit to 1 after it.
    public (float swing, Vector3 ball) At(float phase)
    {
        phase = Mathf.Clamp(phase, -1, 1);
        if (phase <= 0) return (3.6f * phase / 49, Vector3.zero);
        float travel = 4.7f * phase;
        return (travel * ratio * 0.74f / 49, Club3d.Vector(velocity) * travel);
    }
}
