package app.util

val String.shout: String get() = uppercase() + "!"
fun String.tail() = drop(1)
var counter = 100
