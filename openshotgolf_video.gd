extends Node
## DrivingRange_Data video recorder for OpenShotGolf (installed and started by replay_video.py).
##
## Plays a list of shots on the driving range and sends every finished picture to the app over a local socket.
## The range runs inside a SubViewport of the video's exact size, so the picture does not depend on the window, the
## screen or project.godot, and mouse and keyboard never reach the range. Godot must be started with --fixed-fps:
## one drawn frame is then one video frame, however long it takes to draw.
##
## Argument after "--":  --video-job=<JSON file>
##   {port, width, height, fps, tiles: {name: [x, y]}, shots: [payload() + Counter and Who, the two counter lines,
##   and Garmin, the measured distances shown under them once the ball has stopped]}
## Each message to the app is two 32-bit integers, then (for a frame) width x height RGBA pixels:
##   shot number, Stage   a frame of that shot
##   DONE, 0              every frame has been sent
##   FAILED, shot number  the game could not play that shot

enum Stage { TEE, FLIGHT, STOPPED }

const DONE := 0
const FAILED := -1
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
var shot_number := 0
var stage := Stage.TEE
var frame := 0  # frames recorded
var sent := 0   # of which the app has received
var recording := false
var count_label: Label
var who_label: Label
var garmin_line: Label


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--video-job="):
			job = JSON.parse_string(FileAccess.get_file_as_string(arg.trim_prefix("--video-job=")))
	fps = int(job["fps"])
	_quiet_window()
	if not _connect_to_app():
		get_tree().quit(1)
		return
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
	_send_numbers(DONE, 0)
	socket.disconnect_from_host()
	get_tree().quit()  # not a window close, so the game saves neither its layout nor its session


func _fail(why: String) -> void:
	recording = false
	printerr("Video recorder: " + why)
	_send_numbers(FAILED, shot_number)
	get_tree().quit(1)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:  # closed by the user: the range would now save its layout and session
		OS.kill(OS.get_process_id())


func _quiet_window() -> void:
	var window := get_window()
	var size := window.size
	window.borderless = true
	window.size = size  # taking the border away made it larger
	window.unfocusable = true  # keys typed elsewhere can never hit, reset or pause the ball
	window.title = "Exporting video"


func _connect_to_app() -> bool:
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
	var tiles: Dictionary = job["tiles"]  # empty when the player's own saved layout is readable
	for tile: String in tiles:
		(course.get_node("RangeUI/GridCanvas/" + tile) as Control).position = Vector2(tiles[tile][0], tiles[tile][1])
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
	garmin_line = _line(lines, 30)
	garmin_line.modulate = Color(1, 0.8, 0.2)  # apart from the white counter and the game's white tiles
	garmin_line.visible = false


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
	if device.texture_get_data_async(picture, 0, _send_frame.bind(shot_number, stage)) != OK:
		return _fail("the picture could not be read")
	frame += 1


func _send_numbers(a: int, b: int) -> Error:
	var numbers := PackedByteArray()
	numbers.resize(8)
	numbers.encode_s32(0, a)
	numbers.encode_s32(4, b)
	return socket.put_data(numbers)


func _send_frame(rgba: PackedByteArray, number: int, at_stage: int) -> void:  # in frame order, a few frames later
	# put_data blocks until sent, so the encoder sets the pace
	if _send_numbers(number, at_stage) != OK or socket.put_data(rgba) != OK:
		recording = false
		get_tree().quit(1)  # the app has gone or the export was cancelled
		return
	sent += 1


func _seconds(seconds: float) -> void:
	for i in roundi(seconds * fps):
		await _next_frame()


func _ball_on_tee() -> bool:
	var ball: Node3D = player.get("ball")
	return Vector2(ball.position.x, ball.position.z).length() < 0.05


func _at_rest() -> bool:
	return int(player.call("get_ball_state")) == PhysicsEnums.BallState.REST


func _play(shot: Dictionary, number: int, total: int) -> bool:
	shot_number = number
	stage = Stage.TEE
	player.call("reset_ball")  # also removes the last shot's red line
	course.call("_reset_display_data")
	course.get_node("RangeUI").call("set_data", course.get("display_data"))
	for tile: String in ["VLA", "HLA"]:  # the game shows an empty angle as -0.0
		course.get_node("RangeUI/GridCanvas/" + tile).call("set_data", "---")
	count_label.text = shot["Counter"]
	who_label.text = shot["Who"]
	garmin_line.visible = false
	garmin_line.text = shot["Garmin"]
	(course.get_node("RangeUI/HBoxContainer/PlayerName") as Label).text = shot["Player"]
	get_node("/root/DrivingRangeBridge").call("_select_club", str(shot["Club"]))
	await _seconds(TEE_SECONDS)
	if not (_ball_on_tee() and _at_rest()):
		_fail("ball not on the tee before shot %d" % number)
		return false
	var ball_data: Dictionary = (shot["BallData"] as Dictionary).duplicate()
	ball_data.erase("CarryDistance")  # yards, but the game's Carry tile reads it as metres until the ball moves
	LaunchMonitorManager.hit_ball.emit(ball_data)
	stage = Stage.FLIGHT
	await _next_frame()
	var deadline := frame + roundi(MAX_SHOT_SECONDS * fps)
	while not _at_rest():
		if frame > deadline:
			_fail("the ball of shot %d never stopped" % number)
			return false
		await _next_frame()
	stage = Stage.STOPPED
	garmin_line.visible = true
	if number == total:
		await _seconds(RESULT_SECONDS)
		return true
	await _seconds(RESULT_SECONDS + CAMERA_RETURN)
	while not _ball_on_tee():
		if frame > deadline + 10 * fps:
			_fail("the range did not reset after shot %d" % number)
			return false
		await _next_frame()
	return true
