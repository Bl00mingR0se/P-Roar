package app.ops

fun walk(): String {
    var v = Vec(1, 2)
    v += Vec(10, 20)
    return "${v[0]},${v[1]} ${v > Vec(0, 0)}"
}
