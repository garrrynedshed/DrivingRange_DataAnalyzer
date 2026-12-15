using UnityEngine;

// The club at the tee, which swings through the ball as it leaves. Timing and path are those of range_studio/render.py.
public class ClubSwing
{
    public const float Lead = 0.6f;  // seconds the club takes to reach the ball
    const float Gone = 0.38f, Arc = 0.54f;  // seconds after that, and the radians it turns before
    const float BallRadius = 0.02135f;
    const float Share = 0.65f;  // of the dot that marks the ball, where the club is enlarged with it

    public readonly Transform place;  // the middle of the ball on the tee
    readonly Transform club, ball, stand;
    readonly Mesh clubMesh = new Mesh(), standMesh = new Mesh();
    Club3d shown;  // null when the shot has no club
    float height;
    bool lifeSize;

    public ClubSwing(Material material)
    {
        place = new GameObject("Club at the tee").transform;
        club = RangeBuilder.AddMesh("Club", clubMesh, material, place);
        ball = RangeBuilder.AddMesh("Ball on the tee", ClubModel.Ball(), material, place);
        stand = RangeBuilder.AddMesh("Tee peg", standMesh, material, place);
    }

    // Life size, or as large as the dot that marks the ball from far away.
    public void Show(Shot shot, bool lifeSize)
    {
        Club3d next = shot.club3d != null && shot.club3d.IsUsable ? shot.club3d : null;
        if (next == shown && lifeSize == this.lifeSize) return;
        shown = next;
        this.lifeSize = lifeSize;
        if (shown == null) return;
        ClubModel.Build(clubMesh, shown, lifeSize ? 1 : 2);  // twice as thick to be seen from far away
        // A little higher than in the Windows app, so that the club passes over the turf.
        height = ClubModel.HasPeg(shot) ? ClubModel.BallHeight(shot) : shown.wood ? 1.4f : 1;
        ClubModel.BuildStand(standMesh, height, ClubModel.HasPeg(shot));
    }

    // Until it is hit the ball is here instead of at the dot that marks it.
    public bool HoldsBall(float time) => shown != null && lifeSize && time <= 0;

    // This many seconds after the hit, beside a ball that is drawn this large.
    public void Draw(float time, float ballSize)
    {
        bool visible = shown != null && time <= Gone;
        club.gameObject.SetActive(visible);
        stand.gameObject.SetActive(visible && lifeSize);
        ball.gameObject.SetActive(HoldsBall(time));
        if (!visible) return;
        place.position = Vector3.up * (lifeSize ? height * BallRadius : ballSize / 2);
        place.localScale = Vector3.one * (lifeSize ? BallRadius : ballSize / 2 * Share);
        Pose swing = shown.Swing(Arc * time / Lead);
        club.SetLocalPositionAndRotation(swing.position, swing.rotation);
    }
}
