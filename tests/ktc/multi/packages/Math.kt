package app.math

fun twice(n: Int) = n * 2
fun chainA(n: Int) = chainB(n) + 1
fun total(n: Int): Long = if (n == 0) 0L else n + total(n - 1)
fun big(x: Long) = chainA(x.toInt()) * x
