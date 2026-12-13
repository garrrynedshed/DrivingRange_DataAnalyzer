extends Node
## R1 prototype: plays a list of shots on the OpenShotGolf range and sends every finished picture to export_video.py.
##
## The range runs inside a SubViewport of the video's exact size, so the picture does not depend on the window, the
## screen or project.godot, and mouse and keyboard never reach the range. Godot must be started with --fixed-fps:
## one drawn frame is then one video frame, however long it takes to draw.
##
## Arguments after "--":  --video-job=<JSON file>  {port, width, height, fps, shots: [payload() + ClubName]}

const RANGE_SCENE := "res://Courses/Range/range2.tscn"
const UI_SIZE := Vector2i(1728, 972)  # the game's own screen size: its tiles keep their places and are scaled up
const WARM_UP := 30          # frames drawn but not recorded while sky, textures and shaders settle
const TEE_SECONDS := 1.5     # the counter shows the new shot this long before the hit
const RESULT_SECONDS := 2.0  # the final numbers stay this long after the ball stops
const CAMERA_RETURN := 1.5   # range_2.gd's own flight back to the tee
const MAX_SHOT_SECONDS := 60.0

var job: Dictionary
var fps := 30
var view: SubViewport
var course: Node
var player: Node
var socket := StreamPeerTCP.new()
var frame := 0  # frames recorded
var sent := 0   # of which export_video.py has received
var recording := false
var count_label: Label
var who_label: Label


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--video-job="):
			job = JSON.parse_string(FileAccess.get_file_as_string(arg.trim_prefix("--video-job=")))
	fps = int(job["fps"])
	_quiet_window()
	if not await _connect_to_exporter():
		return _fail("no connection to export_video.py")
	_open_range()
	for i in WARM_UP:
		await _next_frame()
	recording = true
	var shots: Array = job["shots"]
	for i in shots.size():
		if not await _play(shots[i], i + 1, shots.size()):
			return
	recording = false
	while sent < frame:
		await _next_frame()
	print("VIDEO done %d" % frame)
	socket.disconnect_from_host()
	get_tree().quit()  # not a window close, so the game saves neither its layout nor its session


func _fail(why: String) -> void:
	printerr("VIDEO failed: " + why)
	get_tree().quit(1)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:  # closed by the user: the range would now save its layout and session
		OS.kill(OS.get_process_id())


func _quiet_window() -> void:
	var window := get_window()
	window.borderless = true
	window.unfocusable = true  # keys typed elsewhere can never hit, reset or pause the ball
	window.size = Vector2i(480, 270)
	window.title = "Exporting video"


func _connect_to_exporter() -> bool:
	socket.connect_to_host("127.0.0.1", int(job["port"]))
	for i in 500:
		socket.poll()
		if socket.get_status() == StreamPeerTCP.STATUS_CONNECTED:
			return true
		OS.delay_msec(10)
	return false


func _open_range() -> void:
	var settings: RangeSettings = GlobalSettings.range_settings  # in memory only
	settings.ball_reset_timer.set_value(RESULT_SECONDS)
	settings.camera_follow_mode.set_value(true)
	settings.auto_ball_reset.set_value(false)
	view = SubViewport.new()
	view.size = Vector2i(int(job["width"]), int(job["height"]))
	view.size_2d_override = UI_SIZE
	view.size_2d_override_stretch = true
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(view)
	course = (load(RANGE_SCENE) as PackedScene).instantiate()
	view.add_child(course)
	player = course.get_node("Player")
	for path: String in ["HBoxContainer/RecButton", "HBoxContainer/FPSLabel", "HBoxContainer/PhysicsDebug",
			"HBoxContainer/SettingsButton", "ShotInjector"]:
		(course.get_node("RangeUI/" + path) as CanvasItem).visible = false
	course.get_node("Sky3D").call("pause")  # its day lasts 15 real minutes, so a slow export would end in the dark
	(course.get_node("RangeUI/GridCanvas/ClubSelector") as Control).position.y -= 8  # it covers the tile below by 4 px
	_add_counter()
	var preview := TextureRect.new()
	preview.texture = view.get_texture()
	preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	preview.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(preview)


func _add_counter() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 10
	view.add_child(layer)
	var panel := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0, 0, 0, 0.6)
	style.set_corner_radius_all(12)
	style.content_margin_left = 28
	style.content_margin_right = 28
	style.content_margin_top = 10
	style.content_margin_bottom = 14
	panel.add_theme_stylebox_override("panel", style)
	layer.add_child(panel)
	panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT, Control.PRESET_MODE_MINSIZE, 24)
	panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN  # long names widen it to the left, never off the picture
	var lines := VBoxContainer.new()
	lines.add_theme_constant_override("separation", 0)
	panel.add_child(lines)
	count_label = _line(lines, 60)
	who_label = _line(lines, 30)


func _line(parent: Node, font_size: int) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", font_size)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	parent.add_child(label)
	return label


func _next_frame() -> void:
	await RenderingServer.frame_post_draw
	if not recording:
		return
	# Reading the picture back without waiting for it makes the export about 1.7 times faster than get_image().
	var device := RenderingServer.get_rendering_device()
	var picture := RenderingServer.texture_get_rd_texture(view.get_texture().get_rid())
	if device.texture_get_data_async(picture, 0, _send) != OK:
		recording = false
		return _fail("the picture could not be read")
	frame += 1


func _send(rgba: PackedByteArray) -> void:  # called in frame order, a few frames later
	if socket.put_data(rgba) != OK:  # blocks until sent: the encoder sets the pace
		recording = false
		return _fail("export_video.py stopped reading")
	sent += 1


func _seconds(seconds: float) -> void:
	for i in roundi(seconds * fps):
		await _next_frame()


func _ball_on_tee() -> bool:
	var ball: Node3D = player.get("ball")
	return Vector2(ball.position.x, ball.position.z).length() < 0.05


func _at_rest() -> bool:
	return int(player.call("get_ball_state")) == PhysicsEnums.BallState.REST


func _event(what: String, number: int) -> void:
	print("VIDEO %s %d %d" % [what, number, frame])


func _play(shot: Dictionary, number: int, total: int) -> bool:
	player.call("reset_ball")  # also removes the last shot's red line
	course.call("_reset_display_data")
	course.get_node("RangeUI").call("set_data", course.get("display_data"))
	for tile: String in ["VLA", "HLA"]:  # the game shows an empty angle as -0.0
		course.get_node("RangeUI/GridCanvas/" + tile).call("set_data", "---")
	count_label.text = "Shot %d of %d" % [number, total]
	who_label.text = "%s  |  %s" % [shot["Player"], shot["ClubName"]]
	(course.get_node("RangeUI/HBoxContainer/PlayerName") as Label).text = shot["Player"]
	get_node("/root/DrivingRangeBridge").call("_select_club", str(shot["Club"]))
	_event("tee", number)
	await _seconds(TEE_SECONDS)
	if not (_ball_on_tee() and _at_rest()):
		_fail("ball not on the tee before shot %d" % number)
		return false
	var ball_data: Dictionary = (shot["BallData"] as Dictionary).duplicate()
	ball_data.erase("CarryDistance")  # yards, but the game's Carry tile reads it as metres until the ball moves
	LaunchMonitorManager.hit_ball.emit(ball_data)
	_event("hit", number)
	await _next_frame()
	var deadline := frame + roundi(MAX_SHOT_SECONDS * fps)
	while not _at_rest():
		if frame > deadline:
			_fail("the ball of shot %d never stopped" % number)
			return false
		await _next_frame()
	_event("rest", number)
	if number == total:
		await _seconds(RESULT_SECONDS)
		return true
	await _seconds(RESULT_SECONDS + CAMERA_RETURN)
	while not _ball_on_tee():
		if frame > deadline + 10 * fps:
			_fail("the range did not reset after shot %d" % number)
			return false
		await _next_frame()
	_event("reset", number)
	return true
