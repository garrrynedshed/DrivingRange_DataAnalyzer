using UnityEngine;

// Where windows are and where a pointer meets them, all in the player's own space: metres, with the floor at y = 0.
// A window's z axis points away from the player.
public static class WindowMath
{
    const float Nearest = 0.5f, Furthest = 5.5f, AboveFloor = 0.05f, AboveHead = 3;  // to the middle of a window
    public const float Smallest = 0.4f, Largest = 2.5f;  // times its own size

    // Where a ray meets the plane of a window, measured from its middle, and how far along the ray that is.
    public static bool Hit(Ray ray, Vector3 position, Quaternion facing, Vector2 size, out Vector2 at, out float distance)
    {
        at = default;
        Vector3 from = Quaternion.Inverse(facing) * (ray.origin - position);
        Vector3 along = Quaternion.Inverse(facing) * ray.direction;
        distance = Mathf.Abs(along.z) > 1e-5f ? -from.z / along.z : -1;
        if (distance <= 0) return false;
        at = from + along * distance;
        return Mathf.Abs(at.x) <= size.x / 2 && Mathf.Abs(at.y) <= size.y / 2;
    }

    // Towards the player without leaning sideways.
    public static Quaternion Facing(Vector3 position, Vector3 head)
    {
        Vector3 away = position - head;
        return new Vector2(away.x, away.z).sqrMagnitude < 1e-6f ? Quaternion.identity : Quaternion.LookRotation(away);
    }

    // The middle of a window that faces the player and has its point "at" here. It starts from where the window was.
    public static Vector3 Follow(Vector3 point, Vector2 at, Vector3 head, Vector3 position)
    {
        for (int i = 0; i < 8; i++) position = point - Facing(position, head) * at;
        return position;
    }

    // The closest place within reach: above the floor, not in the player's head and not too far away.
    public static Vector3 Limit(Vector3 position, float height, Vector3 head)
    {
        float lowest = height / 2 + AboveFloor;
        position.y = Mathf.Clamp(position.y, lowest, Mathf.Max(lowest, head.y + AboveHead));
        float up = position.y - head.y;
        var flat = new Vector2(position.x - head.x, position.z - head.z);
        float nearest = Mathf.Sqrt(Mathf.Max(0.01f, Nearest * Nearest - up * up));
        float reach = Mathf.Clamp(flat.magnitude, nearest, Mathf.Sqrt(Furthest * Furthest - up * up));
        flat = (flat.sqrMagnitude > 1e-6f ? flat.normalized : Vector2.up) * reach;
        return new Vector3(head.x + flat.x, position.y, head.z + flat.y);
    }

    // This many degrees to the right of straight ahead and this much above the player's eyes.
    public static Vector3 Around(float degrees, float up, float distance) =>
        Quaternion.Euler(0, degrees, 0) * Vector3.forward * distance + Vector3.up * up;
}
