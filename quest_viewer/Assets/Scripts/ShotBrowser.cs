using System.Collections.Generic;
using System.Linq;

// Which shot is selected: a session, a club filter and a place in the list that leaves. The Session viewer window shows
// the lists, and each choice there starts the lists after it anew.
public class ShotBrowser
{
    readonly List<List<Shot>> sessions;
    List<Shot> visible;
    int session, index;

    public string Club { get; private set; }  // null shows every club
    public Shot Current => visible[index];
    public int Index => index;
    public IReadOnlyList<Shot> Shots => visible;
    public List<string> Golfers => sessions.Select(shots => shots[0].golfer).Distinct().ToList();
    public List<List<Shot>> Sessions => sessions.Where(shots => shots[0].golfer == Current.golfer).ToList();  // of this golfer
    public List<Shot> Session => sessions[session];

    // Of this session, the longest on average first, as in the Windows app.
    public List<string> Clubs => Session.GroupBy(shot => shot.club)
        .OrderByDescending(club => club.Average(shot => shot.Point(shot.Points - 1).magnitude)).Select(club => club.Key).ToList();

    public ShotBrowser(IEnumerable<Shot> shots)
    {
        // Two golfers can have a session on the same date.
        sessions = shots.GroupBy(shot => (shot.golfer, shot.session)).Select(group => group.ToList()).ToList();
        Filter(null);
    }

    public void SelectGolfer(string golfer) => SelectSession(sessions.First(shots => shots[0].golfer == golfer));

    public void SelectSession(List<Shot> shots)
    {
        session = sessions.IndexOf(shots);
        Filter(null);
    }

    public void SelectClub(string club) => Filter(club);  // null for all

    public void SelectShot(int at) => index = at;

    public void Step(int by) => index = (index + by + visible.Count) % visible.Count;

    public void NextSession()
    {
        session = (session + 1) % sessions.Count;
        Filter(null);
    }

    // All clubs, then each club of the session, then all again.
    public void NextClub()
    {
        List<string> clubs = Clubs;
        int next = Club == null ? 0 : clubs.IndexOf(Club) + 1;
        Filter(next < clubs.Count ? clubs[next] : null);
    }

    void Filter(string club)
    {
        Club = club;
        visible = Session.Where(shot => club == null || shot.club == club).ToList();
        index = 0;
    }
}
