package app

fun ping(n: Int): Int = if (n <= 0) 0 else 1 + pong(n - 1)
