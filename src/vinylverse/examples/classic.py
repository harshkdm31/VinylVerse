"""The classic: a record that ripples on every beat."""

template("turntable_room")

# The record turns; every kick sends a ring from the label to the rim.
spin()
ripples(on="beats", strength=1.0)

# The lamp breathes with the song and kicks on each beat.
lamp(pulse=0.2, breathe=0.25)

# Light floods the room when the drop hits.
flash(at=drop)
