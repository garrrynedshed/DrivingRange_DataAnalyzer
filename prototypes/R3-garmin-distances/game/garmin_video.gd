extends "res://addons/drivingrange_video/openshotgolf_video.gd"
## R3 prototype: the product's recorder plus one more text under its counter, Garmin's carry and total, which is in
## the picture only while the ball of that shot has stopped. Each shot of the job carries the text as "Garmin".

var garmin_label: Label


func _add_counter() -> void:
	super()
	garmin_label = _line(count_label.get_parent(), 30)
	garmin_label.modulate = Color(1, 0.8, 0.2)  # apart from the white counter and the game's white tiles
	garmin_label.visible = false


func _next_frame() -> void:
	# Every recorded picture passes here just before it is drawn, so the text can never be early or left over.
	garmin_label.visible = stage == Stage.STOPPED
	if garmin_label.visible:
		garmin_label.text = job["shots"][shot_number - 1]["Garmin"]
	await super()
