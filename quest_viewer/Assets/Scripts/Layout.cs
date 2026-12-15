using System;
using System.Collections.Generic;
using UnityEngine;

// How the player left the windows, to find them there the next time.
[Serializable]
public class Layout
{
    [Serializable]
    public class Place
    {
        public string name, graph = "";  // the title of the graph, for a graph window
        public Vector3 from;  // the player's head
        public float size = 1;
        public bool closed;
    }

    public List<Place> windows = new List<Place>();

    public string ToJson() => JsonUtility.ToJson(this);

    // Null when there is none or it is damaged.
    public static Layout Parse(string json)
    {
        try
        {
            var layout = JsonUtility.FromJson<Layout>(json);
            if (layout?.windows == null || layout.windows.Count == 0) return null;
            foreach (Place place in layout.windows)
            {
                if (!float.IsFinite(place.from.sqrMagnitude) || !float.IsFinite(place.size)) return null;
                place.size = Mathf.Clamp(place.size, WindowMath.Smallest, WindowMath.Largest);
            }
            return layout;
        }
        catch (ArgumentException)
        {
            return null;
        }
    }
}
