package app.ops

operator fun Vec.plus(o: Vec) = Vec(x + o.x, y + o.y)
operator fun Vec.get(i: Int) = if (i == 0) x else y
operator fun Vec.compareTo(o: Vec) = (x + y) - (o.x + o.y)
