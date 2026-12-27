package app

import app.core.*
import app.jv.Loud
import app.ops.walk as stroll
import app.util.PREFIX
import app.util.counter
import app.util.fmt
import app.util.shout
import app.util.tail
import app.util.twice

fun main() {
    val shapes = listOf(Circle(2), Square(3), Dot)
    println(shapes.joinToString { "${it.name}:${area(it)}" })
    println(stroll())
    println("$greeting ${PREFIX}${"abc".shout} ${"abc".tail()}")
    println(fmt(1) + " " + fmt("s"))
    println(twice { counter++ })
    println(ping(7))
    println(app.ops.Vec(3, 4))
    println(Loud().greet("you") + Loud.seven())
}
