using System;
using System.Linq;

// The selection menu of the Windows app: lists of golfers, sessions, clubs and shots, with the replay buttons below.
public class MenuWindow
{
    const float Left = 0.38f, Middle = 0.355f, Right = 0.57f, Gap = 0.02f, Top = Window.TitleHeight, Rows = 11 * ScrollList.Row + 0.045f;
    public static readonly UnityEngine.Vector2 Size = new UnityEngine.Vector2(Left + Middle + Right + 2 * Gap + 2 * Window.Margin, Top + Rows + 0.14f);

    public readonly Window window;
    readonly ShotViewer viewer;
    readonly ScrollList golfers, sessions, clubs, shots;
    readonly Window.Button[] views;

    public MenuWindow(Window window, ShotViewer viewer)
    {
        this.window = window;
        this.viewer = viewer;
        ShotBrowser browser = viewer.Browser;
        float left = Window.Margin;
        golfers = new ScrollList(window, "Golfers", left, Top, Left, 3, row => Pick(() => browser.SelectGolfer(browser.Golfers[row])));
        sessions = new ScrollList(window, "Sessions", left, Top + 4 * ScrollList.Row, Left, 7, row => Pick(() => browser.SelectSession(browser.Sessions[row])));
        left += Left + Gap;
        clubs = new ScrollList(window, "Clubs", left, Top, Middle, 11, row => Pick(() => browser.SelectClub(row == 0 ? null : browser.Clubs[row - 1])));
        left += Middle + Gap;
        shots = new ScrollList(window, "Shots", left, Top, Right, 11, row => Pick(() => browser.SelectShot(row)));

        left = Window.Margin;
        Add("Previous", 0.15f, () => Pick(() => browser.Step(-1)));
        Add("Play again", 0.17f, () => Pick(() => { }));
        Add("Next", 0.12f, () => Pick(() => browser.Step(1)));
        left = window.size.x - Window.Margin - 4 * 0.165f - 3 * 0.015f;
        views = new[] { ShotViewer.View.Overview, ShotViewer.View.Tee, ShotViewer.View.Side, ShotViewer.View.Landing }
            .Select(view => Add(view.ToString(), 0.165f, () => viewer.ChangeView(view))).ToArray();

        Window.Button Add(string text, float width, Action press)
        {
            Window.Button button = window.AddButton(window.Inside(left, Top + Rows + 0.04f, width, 0.066f), text, null, press);
            left += width + 0.015f;
            return button;
        }
    }

    void Pick(Action choose)
    {
        choose();
        viewer.ShowShot();
    }

    public void Show()
    {
        ShotBrowser browser = viewer.Browser;
        golfers.Fill(browser.Golfers, browser.Golfers.IndexOf(browser.Current.golfer));
        sessions.Fill(browser.Sessions.Select(session => $"{session[0].session}  ({session.Count} shots)").ToList(), browser.Sessions.IndexOf(browser.Session));
        clubs.Fill(browser.Clubs.Select(club => $"{club}  ({browser.Session.Count(shot => shot.club == club)} shots)")
            .Prepend($"All clubs  ({browser.Session.Count} shots)").ToList(), browser.Club == null ? 0 : browser.Clubs.IndexOf(browser.Club) + 1);
        shots.Fill(browser.Shots.Select(shot => $"{shot.number}<indent=1.8em>{(browser.Club == null ? shot.club + "  " : "")}{shot.label}</indent>").ToList(), browser.Index);
        for (int i = 0; i < views.Length; i++) views[i].chosen = (int)viewer.Current == i;
        window.Redraw();
    }
}
