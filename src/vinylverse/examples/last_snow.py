"""Last snow on the record."""

template("snow_diorama")
spin()
ripples(on="downbeats", strength=0.6)
lamp(pulse=0.15)

# Snow drifts down and settles while the song builds.
snowfall(density=0.6)
snow_cover(start=0, full=drop - beats(2))
trees(count=6)

"""The street lamp thinks about it first."""
lamp_post(on=drop - beats(1))

"""No footsteps. He is simply there."""
figure(appear=drop, pose="lying")
flash(at=drop, strength=0.6)

"""The snow remembers him a little longer."""
melt(start=end - bars(2))
