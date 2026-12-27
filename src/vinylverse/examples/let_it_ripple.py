"""The record turns to liquid on the drop."""

template("liquid_groove")
spin()
ripples(on="beats", strength=0.8)
lamp(pulse=0.25)

"""A ball falls. The vinyl gives way like water."""
ball(land=drop)
liquid(strength=1.2)
flash(at=drop, strength=0.8)

"""Something bright runs down the groove."""
streak(start=drop + beats(1), color="gold")
