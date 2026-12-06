extends Node
## DrivingRange_Data bridge for OpenShotGolf (installed and registered as an autoload by openshotgolf_link.py).
##
## Lets the Python app play recorded shots on this driving range and place this window, using GDScript only, so it
## works even when the project's C# launch-monitor code (TcpServer.cs) has not been built.
## Listens on 127.0.0.1 only. Each message is one JSON object on one line; each reply is one JSON line.
##   {"Command": "Shot", "BallData": {...}, "Player": "Name", "Club": "8i"}
##                                                  play a shot (GSPro Open Connect BallData fields); Player and
##                                                  Club, when given, are shown on the range and used by its recorder
##   {"Command": "Window", "x":, "y":, "w":, "h":}  move/resize this window (screen pixels, client area)
##   {"Command": "Speed", "Scale": 2.0}             run the game at the replay's speed (0 = paused); back to
##                                                  normal speed when the app disconnects
##   {"Command": "Ping"}                            is the range open, and is the ball back on the tee ready for
##                                                  the next shot ("Ready")? Also gives the ball reset delay
##
## After a shot, "Ready" turns true only once the ball has stopped and the range has finished its own reset
## (reset delay, then the camera's 1.5 s return when camera follow is on), so the next shot never starts from
## where the last ball stopped and is never pulled back mid-air by a late reset. If the range's settings would
## leave the ball where it stopped, the bridge puts it back on the tee itself after the reset delay.

const RANGE_SCENE := "res://Courses/Range/range2.tscn"

var port := 49170
var server := TCPServer.new()
var peers: Array[StreamPeerTCP] = []
var buffers := {}
var pending: Array[Dictionary] = []  # shot messages that arrived before the range was open
var opening_range := false
var speed_mirrored := false  # the app has changed Engine.time_scale
const CAMERA_RETURN_S := 1.5  # range_2.gd tweens the camera back for 1.5 s before it resets the ball
var shot_live := false   # a shot from the app is flying, rolling or waiting for the range to reset
var ball_moved := false  # that shot's ball has left the tee (the hit is applied a frame later)
var rest_clock := 0.0    # game seconds the ball has been at rest since that shot


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--bridge-port="):
			port = int(arg.get_slice("=", 1))
	var err := server.listen(port, "127.0.0.1")
	if err != OK:
		push_error("DrivingRange bridge could not listen on port %d (%s)" % [port, error_string(err)])
	else:
		print("DrivingRange bridge listening on 127.0.0.1:%d" % port)


func _process(delta: float) -> void:
	while server.is_connection_available():
		var peer := server.take_connection()
		peers.append(peer)
		buffers[peer] = ""
	for peer: StreamPeerTCP in peers.duplicate():
		peer.poll()
		var status: StreamPeerTCP.Status = peer.get_status()
		if status == StreamPeerTCP.STATUS_NONE or status == StreamPeerTCP.STATUS_ERROR:
			peers.erase(peer)
			buffers.erase(peer)
			continue
		if status != StreamPeerTCP.STATUS_CONNECTED:
			continue
		var available: int = peer.get_available_bytes()
		if available > 0:
			buffers[peer] += peer.get_utf8_string(available)
		var newline: int = buffers[peer].find("\n")
		while newline >= 0:
			var line: String = buffers[peer].substr(0, newline).strip_edges()
			buffers[peer] = buffers[peer].substr(newline + 1)
			if line != "":
				_reply(peer, _handle(line))
			newline = buffers[peer].find("\n")
	if peers.is_empty() and speed_mirrored:
		Engine.time_scale = 1.0  # never leave the game paused or sped up once the app has gone
		speed_mirrored = false
	if not pending.is_empty() and range_is_open():
		_play(pending.pop_front())
	_track_reset(delta)


func _player() -> Node:
	var range_scene := _find_with_method(get_tree().root, "_on_launch_monitor_hit_ball")
	return null if range_scene == null else range_scene.get_node_or_null("Player")


func _ball() -> Node3D:
	var player := _player()
	return null if player == null else player.get("ball") as Node3D


func _ball_at_rest() -> bool:
	var ball := _ball()
	return ball != null and int(ball.get("state")) == PhysicsEnums.BallState.REST


func _ball_on_tee() -> bool:
	var ball := _ball()
	return ball != null and Vector2(ball.position.x, ball.position.z).length() < 0.05


func _track_reset(delta: float) -> void:
	if not shot_live:
		return
	if not _ball_at_rest():
		ball_moved = true
		rest_clock = 0.0
		return
	if not ball_moved:
		return
	rest_clock += delta  # game time: follows the replay's speed and stops while paused
	var settings: RangeSettings = GlobalSettings.range_settings
	var reset_done_after: float = settings.ball_reset_timer.value
	if settings.camera_follow_mode.value:
		reset_done_after += CAMERA_RETURN_S
	if rest_clock < reset_done_after + 0.1:
		return
	if not _ball_on_tee():  # this range setup does not reset the ball by itself
		var player := _player()
		if player != null:
			player.call("reset_ball")
		return  # the reset is applied next frame
	shot_live = false


func ball_ready() -> bool:
	return range_is_open() and pending.is_empty() and not shot_live and _ball_at_rest() and _ball_on_tee()


func range_is_open() -> bool:
	# The range scene connects itself to the launch-monitor signal when it loads.
	return LaunchMonitorManager.hit_ball.get_connections().size() > 0


func _handle(line: String) -> Dictionary:
	var data: Variant = JSON.parse_string(line)
	if typeof(data) != TYPE_DICTIONARY:
		return {"Code": 501, "Message": "Bad JSON data"}
	match str(data.get("Command", "Shot")):
		"Ping":
			# ResetDelay: seconds the range waits after a ball stops before resetting (Range settings > Ball reset)
			return {"Code": 200, "RangeOpen": range_is_open(), "Ready": ball_ready(), "Speed": Engine.time_scale,
				"ResetDelay": GlobalSettings.range_settings.ball_reset_timer.value,
				"AutoReset": GlobalSettings.range_settings.auto_ball_reset.value}
		"Window":
			_place_window(data)
			return {"Code": 200}
		"Speed":
			Engine.time_scale = clampf(float(data.get("Scale", 1.0)), 0.0, 16.0)
			speed_mirrored = true
			return {"Code": 200}
		"Shot":
			var ball: Variant = data.get("BallData")
			if typeof(ball) != TYPE_DICTIONARY or (ball as Dictionary).is_empty():
				return {"Code": 501, "Message": "Missing BallData"}
			if range_is_open():
				_play(data)
				return {"Code": 200}
			pending.append(data)
			_open_range()
			return {"Code": 202, "Message": "Opening the driving range"}
	return {"Code": 501, "Message": "Unknown command"}


func _play(message: Dictionary) -> void:
	if message.has("Player"):
		_show_player(str(message["Player"]))
	if message.has("Club"):
		_select_club(str(message["Club"]))
	shot_live = true
	ball_moved = false
	rest_clock = 0.0
	LaunchMonitorManager.hit_ball.emit(message["BallData"])
	print("DrivingRange bridge: shot %s for %s with %s at %.3f, ball on tee: %s" % [str(message.get("ShotNumber", "?")),
		str(message.get("Player", "?")), str(message.get("Club", "?")), Time.get_unix_time_from_system(),
		str(_ball_on_tee() and _ball_at_rest())])


func _show_player(player_name: String) -> void:
	var range_ui := get_tree().root.find_child("RangeUI", true, false)
	if range_ui != null:
		var label := range_ui.get_node_or_null("HBoxContainer/PlayerName") as Label
		if label != null:
			label.text = player_name
	var recorder := get_tree().root.find_child("SessionRecorder", true, false)
	if recorder != null:
		recorder.set("username", player_name)  # recorded sessions are saved under this golfer


func _select_club(club: String) -> void:
	var selector := _find_with_method(get_tree().root, "_on_club_button_pressed")
	if selector == null:
		return
	var grid := selector.get("grid_container") as GridContainer
	if grid == null:
		return
	for button: Node in grid.get_children():
		if button is Button and (button as Button).text.to_lower() == club.to_lower():
			selector.call("_on_club_button_pressed", button)  # also tells the recorder (EventBus.club_selected)
			if grid.visible:
				selector.call("_toggle_grid_visibility")  # selecting a club opens the club grid; close it again
			return
	var display := selector.get("club_button") as Button  # a club the selector has no button for
	if display != null:
		display.text = club


func _find_with_method(node: Node, method: String) -> Node:
	if node.has_method(method):
		return node
	for child: Node in node.get_children():
		var found := _find_with_method(child, method)
		if found != null:
			return found
	return null


func _open_range() -> void:
	if opening_range:
		return
	opening_range = true
	get_tree().change_scene_to_file(RANGE_SCENE)
	await get_tree().process_frame
	opening_range = false


func _place_window(data: Dictionary) -> void:
	var window := get_window()
	if window.mode != Window.MODE_WINDOWED:
		window.mode = Window.MODE_WINDOWED
	window.size = Vector2i(int(data.get("w", window.size.x)), int(data.get("h", window.size.y)))
	window.position = Vector2i(int(data.get("x", window.position.x)), int(data.get("y", window.position.y)))


func _reply(peer: StreamPeerTCP, message: Dictionary) -> void:
	peer.put_data((JSON.stringify(message) + "\n").to_utf8_buffer())
