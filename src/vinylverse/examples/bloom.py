"""A rose opens on the record."""

template("bloom")
spin(rpm=22)
ripples(on="downbeats", strength=0.5)
lamp(pulse=0.15, breathe=0.35)

"""It grows from the spindle while the song builds."""
rose(bud=0, bloom=drop)
flash(at=drop, strength=0.5)

"""Then it lets go, one petal per beat."""
petals(start=drop + bars(2), count=14)
