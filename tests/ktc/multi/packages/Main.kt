package app.main

import app.util.shout
import app.math.*

fun main() {
    println(shout("hi") + " " + twice(21) + " " + chainA(3) + " " + local(2))
    println(total(10) + big(3L))
    helper()
}
private fun secret() = 1
fun local(n: Int) = n + secret()
